from __future__ import annotations

import asyncio
import re
import unicodedata
from dataclasses import dataclass
from typing import Protocol, Sequence

import google.auth
import httpx
from google.auth.exceptions import (
    DefaultCredentialsError,
    RefreshError,
    TransportError,
)
from google.auth.transport.requests import Request as GoogleAuthRequest
from rapidfuzz import fuzz

from app.schemas import HotelRecord
from app.schemas.dashboard import PlaceDetails, PlaceReview, ReviewAuthor


class PlaceSearchError(RuntimeError):
    """Raised when a configured place-search provider cannot return results."""


@dataclass(frozen=True, slots=True)
class PlacePhotoAttribution:
    display_name: str
    uri: str | None = None


@dataclass(frozen=True, slots=True)
class PlacePhoto:
    name: str
    author_attributions: tuple[PlacePhotoAttribution, ...] = ()


@dataclass(frozen=True, slots=True)
class ResolvedPlacePhoto:
    photo_uri: str
    author_attributions: tuple[PlacePhotoAttribution, ...] = ()


@dataclass(frozen=True, slots=True)
class PlaceCandidate:
    place_id: str
    name: str
    formatted_address: str
    rating: float | None = None
    types: tuple[str, ...] = ()
    query_relevance: float = 1.0
    photo: PlacePhoto | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True, slots=True)
class PlaceSearchContext:
    region_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    radius_meters: float = 10_000


class PlaceSearchAdapter(Protocol):
    source_name: str

    async def get_details(self, place_id: str) -> PlaceDetails | None: ...

    async def get_identity(self, place_id: str) -> PlaceDetails | None: ...

    async def get_photo(self, place_id: str) -> PlacePhoto | None: ...

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]: ...

    async def resolve_photo(
        self,
        photo: PlacePhoto,
        *,
        max_width: int,
    ) -> ResolvedPlacePhoto | None: ...


class AccessTokenProvider(Protocol):
    async def get_headers(self) -> dict[str, str]: ...


class GoogleApplicationCredentialsTokenProvider:
    """Supplies a server-side OAuth token from Application Default Credentials."""

    scopes = ("https://www.googleapis.com/auth/cloud-platform",)

    async def get_headers(self) -> dict[str, str]:
        try:
            return await asyncio.to_thread(self._get_headers_sync)
        except (DefaultCredentialsError, RefreshError, TransportError) as error:
            raise PlaceSearchError(
                "Google Places requires an API key or valid Application "
                "Default Credentials on the backend."
            ) from error

    def _get_headers_sync(self) -> dict[str, str]:
        credentials, project_id = google.auth.default(scopes=self.scopes)
        if not credentials.valid or credentials.expired:
            credentials.refresh(GoogleAuthRequest())
        if not credentials.token:
            raise RefreshError("Application Default Credentials returned no token.")
        headers = {"Authorization": f"Bearer {credentials.token}"}
        quota_project_id = getattr(credentials, "quota_project_id", None)
        user_project = quota_project_id or project_id
        if user_project:
            headers["X-Goog-User-Project"] = str(user_project)
        return headers


class MockPlaceSearchAdapter:
    """Deterministic Google Places substitute for development and evaluation."""

    source_name = "mock_places"

    async def get_details(self, place_id: str) -> PlaceDetails | None:
        return None

    async def get_identity(self, place_id: str) -> PlaceDetails | None:
        return None

    async def get_photo(self, place_id: str) -> PlacePhoto | None:
        return None

    def __init__(self, hotels: Sequence[HotelRecord]) -> None:
        self._places = tuple(
            PlaceCandidate(
                place_id=f"mock-{hotel.id}",
                name=hotel.name,
                formatted_address=hotel.address,
                rating=hotel.rating,
                types=("hotel", "lodging"),
            )
            for hotel in hotels
        )

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        normalized_query = _normalize(query)
        ranked: list[PlaceCandidate] = []

        for place in self._places:
            searchable_texts = (
                _normalize(place.name),
                _normalize(place.formatted_address),
                _normalize(f"{place.name} {place.formatted_address}"),
            )
            score = max(
                max(
                    fuzz.WRatio(normalized_query, candidate),
                    fuzz.token_set_ratio(normalized_query, candidate),
                    fuzz.partial_ratio(normalized_query, candidate),
                )
                for candidate in searchable_texts
            )
            ranked.append(
                PlaceCandidate(
                    place_id=place.place_id,
                    name=place.name,
                    formatted_address=place.formatted_address,
                    rating=place.rating,
                    types=place.types,
                    query_relevance=round(score / 100, 4),
                )
            )

        ranked.sort(
            key=lambda place: (place.query_relevance, place.rating or 0),
            reverse=True,
        )
        return ranked[: max(1, min(limit, 20))]

    async def resolve_photo(
        self,
        photo: PlacePhoto,
        *,
        max_width: int,
    ) -> ResolvedPlacePhoto | None:
        return None


class GooglePlacesAdapter:
    """Server-side adapter for Google Places Text Search (New)."""

    source_name = "google_places"
    field_mask = (
        "places.id,places.displayName,places.formattedAddress,"
        "places.rating,places.types,places.photos,places.location"
    )
    photo_media_base_url = "https://places.googleapis.com/v1"
    details_field_mask = (
        "id,displayName,formattedAddress,location,rating,userRatingCount,"
        "googleMapsUri,businessStatus,reviews,attributions"
    )

    async def get_photo(self, place_id: str) -> PlacePhoto | None:
        """Fetch fresh photo metadata for the exact property, without a name search."""
        photos = await self.get_photos(place_id, limit=1)
        return photos[0] if photos else None

    async def get_photos(self, place_id: str, *, limit: int = 4) -> list[PlacePhoto]:
        """Fetch up to `limit` verified photo references from a single Place Details call."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
            raise PlaceSearchError("Invalid Google place ID.")
        try:
            headers = await self._authorization_headers()
            headers["X-Goog-FieldMask"] = "id,photos"
            url = f"{self.photo_media_base_url}/places/{place_id}"
            if self._client is not None:
                response = await self._client.get(
                    url, headers=headers, timeout=self._timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.get(url, headers=headers)
            if response.status_code == 404:
                return []
            payload = response.raise_for_status().json()
            if payload.get("id") != place_id:
                raise ValueError("Place identity mismatch")
            photos = _read_photos(payload.get("photos"), limit=limit)
            for photo in photos:
                if not photo.name.startswith(f"places/{place_id}/photos/"):
                    raise ValueError("Photo identity mismatch")
            return photos
        except (httpx.HTTPError, ValueError, AttributeError) as error:
            raise PlaceSearchError(
                "Google Places could not load this hotel's photo metadata."
            ) from error

    async def get_details(self, place_id: str) -> PlaceDetails | None:
        return await self._get_details(place_id, self.details_field_mask)

    async def get_identity(self, place_id: str) -> PlaceDetails | None:
        return await self._get_details(
            place_id, "id,displayName,formattedAddress,location,businessStatus"
        )

    async def _get_details(self, place_id: str, field_mask: str) -> PlaceDetails | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
            raise PlaceSearchError("Invalid Google place ID.")
        try:
            headers = await self._authorization_headers()
            headers["X-Goog-FieldMask"] = field_mask
            url = f"{self.photo_media_base_url}/places/{place_id}"
            params = {"languageCode": self._language_code}
            if self._client is not None:
                response = await self._client.get(
                    url, headers=headers, params=params, timeout=self._timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.get(url, headers=headers, params=params)
            if response.status_code == 404:
                return None
            raw = response.raise_for_status().json()
            if raw["id"] != place_id:
                raise ValueError("Place identity mismatch")
            reviews = []
            for row in raw.get("reviews", [])[:5]:
                # Do not display a quote when its author attribution is missing.
                author = row.get("authorAttribution", {})
                if not author.get("displayName"):
                    continue
                text = row.get("text", {})
                original = row.get("originalText", {})
                reviews.append(
                    PlaceReview(
                        id=row["name"],
                        text=text.get("text", ""),
                        language_code=text.get("languageCode"),
                        original_text=original.get("text"),
                        original_language_code=original.get("languageCode"),
                        rating=row.get("rating"),
                        published_at=row.get("publishTime"),
                        author=ReviewAuthor(
                            display_name=author["displayName"],
                            uri=author.get("uri"),
                            photo_uri=author.get("photoUri"),
                        ),
                        google_maps_uri=row.get("googleMapsUri"),
                    )
                )
            location = raw.get("location", {})
            return PlaceDetails(
                place_id=raw["id"],
                name=raw["displayName"]["text"],
                address=raw["formattedAddress"],
                latitude=location.get("latitude"),
                longitude=location.get("longitude"),
                rating=raw.get("rating"),
                user_rating_count=raw.get("userRatingCount"),
                google_maps_uri=raw.get("googleMapsUri"),
                business_status=raw.get("businessStatus"),
                reviews=reviews,
                attributions=raw.get("attributions", []),
            )
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as error:
            raise PlaceSearchError(
                "Google Places details are temporarily unavailable."
            ) from error

    def __init__(
        self,
        *,
        api_key: str | None,
        endpoint: str,
        region_code: str,
        language_code: str,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
        token_provider: AccessTokenProvider | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self._endpoint = endpoint
        self._region_code = region_code
        self._language_code = language_code
        self._timeout_seconds = timeout_seconds
        self._client = client
        self._token_provider = token_provider or (
            GoogleApplicationCredentialsTokenProvider()
        )

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        page_size = max(1, min(limit, 20))
        payload = {
            "textQuery": query,
            "pageSize": page_size,
            "includedType": "hotel",
            "strictTypeFiltering": False,
            "languageCode": self._language_code,
        }
        effective_region_code = (
            context.region_code if context is not None else self._region_code
        )
        if effective_region_code:
            payload["regionCode"] = effective_region_code.upper()
        if (
            context is not None
            and context.latitude is not None
            and context.longitude is not None
        ):
            payload["locationBias"] = {
                "circle": {
                    "center": {
                        "latitude": context.latitude,
                        "longitude": context.longitude,
                    },
                    "radius": min(max(context.radius_meters, 0), 50_000),
                }
            }
        headers = {
            "Content-Type": "application/json",
            "X-Goog-FieldMask": self.field_mask,
        }

        try:
            headers.update(await self._authorization_headers())
            if self._client is not None:
                response = await self._client.post(
                    self._endpoint,
                    json=payload,
                    headers=headers,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.post(
                        self._endpoint,
                        json=payload,
                        headers=headers,
                    )
            response.raise_for_status()
            response_payload = response.json()
        except PlaceSearchError:
            raise
        except (httpx.HTTPError, ValueError) as error:
            raise PlaceSearchError(
                "The configured place-search provider could not return results."
            ) from error

        raw_places = response_payload.get("places", [])
        if not isinstance(raw_places, list):
            raise PlaceSearchError("The place-search provider returned invalid data.")

        candidates: list[PlaceCandidate] = []
        for index, raw_place in enumerate(raw_places[:page_size]):
            if not isinstance(raw_place, dict):
                continue
            display_name = raw_place.get("displayName", {})
            name = (
                display_name.get("text", "")
                if isinstance(display_name, dict)
                else str(display_name)
            )
            address = str(raw_place.get("formattedAddress", ""))
            place_id = str(raw_place.get("id", ""))
            if not name or not place_id:
                continue

            raw_types = raw_place.get("types", [])
            types = (
                tuple(str(place_type) for place_type in raw_types)
                if isinstance(raw_types, list)
                else ()
            )
            raw_rating = raw_place.get("rating")
            rating = float(raw_rating) if isinstance(raw_rating, (int, float)) else None
            photo = _read_first_photo(raw_place.get("photos"))
            raw_location = raw_place.get("location", {})
            latitude = (
                float(raw_location["latitude"])
                if isinstance(raw_location, dict)
                and isinstance(raw_location.get("latitude"), (int, float))
                else None
            )
            longitude = (
                float(raw_location["longitude"])
                if isinstance(raw_location, dict)
                and isinstance(raw_location.get("longitude"), (int, float))
                else None
            )
            candidates.append(
                PlaceCandidate(
                    place_id=place_id,
                    name=name,
                    formatted_address=address,
                    rating=rating,
                    types=types,
                    query_relevance=max(0.7, 1 - (index * 0.08)),
                    photo=photo,
                    latitude=latitude,
                    longitude=longitude,
                )
            )

        return candidates

    async def resolve_photo(
        self,
        photo: PlacePhoto,
        *,
        max_width: int,
    ) -> ResolvedPlacePhoto | None:
        if not re.fullmatch(r"places/[^/]+/photos/[^/]+", photo.name):
            raise PlaceSearchError("Google Places returned an invalid photo name.")

        headers: dict[str, str] = {}
        try:
            headers.update(await self._authorization_headers())
            url = f"{self.photo_media_base_url}/{photo.name}/media"
            params = {
                "maxWidthPx": max(64, min(max_width, 4800)),
                "skipHttpRedirect": "true",
            }
            if self._client is not None:
                response = await self._client.get(
                    url,
                    params=params,
                    headers=headers,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.get(
                        url,
                        params=params,
                        headers=headers,
                    )
            response.raise_for_status()
            response_payload = response.json()
        except PlaceSearchError:
            raise
        except (httpx.HTTPError, ValueError) as error:
            raise PlaceSearchError(
                "Google Places could not return the hotel photo."
            ) from error

        photo_uri = response_payload.get("photoUri")
        if not isinstance(photo_uri, str) or not photo_uri.startswith("https://"):
            return None
        return ResolvedPlacePhoto(
            photo_uri=photo_uri,
            author_attributions=photo.author_attributions,
        )

    async def _authorization_headers(self) -> dict[str, str]:
        if self._api_key:
            return {"X-Goog-Api-Key": self._api_key}
        return await self._token_provider.get_headers()


def _read_first_photo(raw_photos: object) -> PlacePhoto | None:
    photos = _read_photos(raw_photos, limit=1)
    return photos[0] if photos else None


def _read_photos(raw_photos: object, *, limit: int = 4) -> list[PlacePhoto]:
    if not isinstance(raw_photos, list):
        return []

    results: list[PlacePhoto] = []
    for raw_photo in raw_photos:
        if not isinstance(raw_photo, dict):
            continue
        photo_name = raw_photo.get("name")
        if not isinstance(photo_name, str) or not photo_name:
            continue

        attributions: list[PlacePhotoAttribution] = []
        raw_attributions = raw_photo.get("authorAttributions", [])
        if isinstance(raw_attributions, list):
            for raw_attribution in raw_attributions:
                if not isinstance(raw_attribution, dict):
                    continue
                display_name = raw_attribution.get("displayName")
                if not isinstance(display_name, str) or not display_name:
                    continue
                uri = raw_attribution.get("uri")
                attributions.append(
                    PlacePhotoAttribution(
                        display_name=display_name,
                        uri=uri if isinstance(uri, str) else None,
                    )
                )
        results.append(
            PlacePhoto(
                name=photo_name,
                author_attributions=tuple(attributions),
            )
        )
        if len(results) >= max(1, limit):
            break
    return results


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()
