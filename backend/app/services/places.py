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


class PlaceSearchError(RuntimeError):
    """Raised when a configured place-search provider cannot return results."""


@dataclass(frozen=True, slots=True)
class PlaceCandidate:
    place_id: str
    name: str
    formatted_address: str
    rating: float | None = None
    types: tuple[str, ...] = ()
    query_relevance: float = 1.0


class PlaceSearchAdapter(Protocol):
    source_name: str

    async def search_text(self, query: str, limit: int) -> list[PlaceCandidate]: ...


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

    async def search_text(self, query: str, limit: int) -> list[PlaceCandidate]:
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


class GooglePlacesAdapter:
    """Server-side adapter for Google Places Text Search (New)."""

    source_name = "google_places"
    field_mask = (
        "places.id,places.displayName,places.formattedAddress,"
        "places.rating,places.types"
    )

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

    async def search_text(self, query: str, limit: int) -> list[PlaceCandidate]:
        page_size = max(1, min(limit, 20))
        payload = {
            "textQuery": query,
            "pageSize": page_size,
            "includedType": "hotel",
            "strictTypeFiltering": False,
            "languageCode": self._language_code,
            "regionCode": self._region_code,
        }
        headers = {
            "Content-Type": "application/json",
            "X-Goog-FieldMask": self.field_mask,
        }

        try:
            if self._api_key:
                headers["X-Goog-Api-Key"] = self._api_key
            else:
                headers.update(await self._token_provider.get_headers())
            if self._client is not None:
                response = await self._client.post(
                    self._endpoint,
                    json=payload,
                    headers=headers,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._timeout_seconds
                ) as client:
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
            rating = (
                float(raw_rating)
                if isinstance(raw_rating, (int, float))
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
                )
            )

        return candidates


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()
