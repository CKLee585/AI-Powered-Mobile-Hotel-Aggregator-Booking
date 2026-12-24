import asyncio
import base64
import binascii
import hashlib
from dataclasses import replace
import math
import re
import time
from functools import lru_cache
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from rapidfuzz import fuzz

from app.core.config import Settings, get_settings
from app.schemas import (
    AuthSessionResponse,
    CandidateRequest,
    CandidateSearchResponse,
    GuestSessionRequest,
    HotelCandidate,
    HotelPhotoResponse,
    HotelRecord,
    ImageSearchRequest,
    LibraryHotelPayload,
    LoginRequest,
    PhotoAttribution,
    ProviderOffer,
    ScanRecordPayload,
    SearchQuery,
    SignUpRequest,
    UserLibraryResponse,
    UserProfileResponse,
)
from app.services.catalog import HotelCatalog
from app.services.user_accounts import (
    AccountExistsError,
    AuthenticatedUser,
    InvalidCredentialsError,
    InvalidSessionError,
    UserAccountStore,
)
from app.schemas.dashboard import HotelDashboard
from app.services.booking_links import resolve_stay_dates
from app.services.dashboard import build_dashboard
from app.services.review_insights import analyse as analyse_reviews
from app.services.offer_identity import current_offer_identity
from app.services.provider_property_links import (
    PropertyLinkRequest,
    PropertyLinkResult,
    resolve_property_link,
)
from app.services.provider_offers import (
    DirectOfferResults,
    DirectOfferSearch,
    OfferSearch,
    ProviderResult,
    compare_offers,
    unresolved_offers,
)
from app.services.image_location import (
    ImageLocationContext,
    address_region,
    coordinates_region,
    detect_image_location,
)
from app.services.places import (
    GooglePlacesAdapter,
    MockPlaceSearchAdapter,
    PlaceCandidate,
    PlaceSearchAdapter,
    PlaceSearchContext,
    PlaceSearchError,
)
from app.services.ranking import RankingService
from app.services.vision import (
    CloudVisionAdapter,
    GoogleCloudVisionAdapter,
    VisionAnalysisError,
    VisionConfigurationError,
    VisionEvidence,
)

router = APIRouter()

VISUAL_PLACE_CANDIDATE_POOL_SIZE = 12
VISUAL_MIN_PLACE_RELEVANCE = 0.58
VISUAL_CACHE_VERSION = "v7"
_PHOTO_URL_CACHE_TTL_SECONDS = 900.0
_photo_url_cache: dict[str, tuple[float, HotelPhotoResponse]] = {}


@lru_cache
def _catalog_for_path(database_path: str) -> HotelCatalog:
    return HotelCatalog(Path(database_path))


@lru_cache
def _accounts_for_path(database_path: str) -> UserAccountStore:
    return UserAccountStore(Path(database_path))


def get_account_store(
    settings: Settings = Depends(get_settings),
) -> UserAccountStore:
    return _accounts_for_path(str(settings.accounts_database_path.resolve()))


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header.",
        )
    return parts[1].strip()


def get_current_user(
    authorization: str | None = Header(default=None),
    store: UserAccountStore = Depends(get_account_store),
) -> AuthenticatedUser:
    token = _extract_bearer_token(authorization)
    try:
        return store.resolve_session(token)
    except InvalidSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


@router.post(
    "/auth/signup",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup_account(
    request: SignUpRequest,
    response: Response,
    store: UserAccountStore = Depends(get_account_store),
) -> AuthSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        user, token = store.create_user(
            name=request.name,
            email=request.email,
            password=request.password,
        )
    except AccountExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id, name=user.name, email=user.email, is_guest=user.is_guest
        ),
        token=token,
    )


@router.post("/auth/login", response_model=AuthSessionResponse)
def login_account(
    request: LoginRequest,
    response: Response,
    store: UserAccountStore = Depends(get_account_store),
) -> AuthSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        user, token = store.authenticate(
            email=request.email,
            password=request.password,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id, name=user.name, email=user.email, is_guest=user.is_guest
        ),
        token=token,
    )


@router.post("/auth/guest", response_model=AuthSessionResponse)
def guest_account(
    response: Response,
    request: GuestSessionRequest | None = None,
    store: UserAccountStore = Depends(get_account_store),
) -> AuthSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    user, token, resolved_guest_key = store.create_or_resume_guest(
        guest_key=request.guest_key if request else None
    )
    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id, name=user.name, email=user.email, is_guest=True
        ),
        token=token,
        guest_key=resolved_guest_key,
    )


@router.post("/auth/logout")
def logout_account(
    response: Response,
    authorization: str | None = Header(default=None),
    store: UserAccountStore = Depends(get_account_store),
) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    if authorization:
        parts = authorization.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            store.revoke_session(parts[1].strip())
    return {"status": "ok"}


@router.get("/library", response_model=UserLibraryResponse)
def get_user_library(
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserLibraryResponse(**store.get_library(user.id))


@router.put("/library/saved/{hotel_id}", response_model=UserLibraryResponse)
def save_user_hotel(
    hotel_id: str,
    payload: LibraryHotelPayload,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    if payload.id != hotel_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Hotel ID in path and body must match.",
        )
    store.save_hotel(
        user.id,
        hotel_id=payload.id,
        name=payload.name,
        address=payload.address,
        rating=payload.rating,
    )
    return UserLibraryResponse(**store.get_library(user.id))


@router.delete("/library/saved/{hotel_id}", response_model=UserLibraryResponse)
def delete_user_saved_hotel(
    hotel_id: str,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    store.remove_saved_hotel(user.id, hotel_id)
    return UserLibraryResponse(**store.get_library(user.id))


@router.post("/library/recent", response_model=UserLibraryResponse)
def add_user_recent_hotel(
    payload: LibraryHotelPayload,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    store.add_recent_hotel(
        user.id,
        hotel_id=payload.id,
        name=payload.name,
        address=payload.address,
        rating=payload.rating,
    )
    return UserLibraryResponse(**store.get_library(user.id))


@router.post("/library/scans", response_model=UserLibraryResponse)
def add_user_scan_record(
    payload: ScanRecordPayload,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    store.add_scan(
        user.id,
        hotel_id=payload.id,
        label=payload.label,
        scanned_at=payload.scannedAt,
        matches=payload.matches,
        source=payload.source,
    )
    return UserLibraryResponse(**store.get_library(user.id))


@router.delete("/library/history", response_model=UserLibraryResponse)
def clear_user_history(
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    store: UserAccountStore = Depends(get_account_store),
) -> UserLibraryResponse:
    response.headers["Cache-Control"] = "no-store"
    store.clear_history(user.id)
    return UserLibraryResponse(**store.get_library(user.id))


def get_catalog(
    settings: Settings = Depends(get_settings),
) -> HotelCatalog:
    return _catalog_for_path(str(settings.database_path.resolve()))


def get_ranking_service(
    catalog: HotelCatalog = Depends(get_catalog),
) -> RankingService:
    return RankingService(catalog)


def get_place_search_adapter(
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
) -> PlaceSearchAdapter:
    if settings.places_mode == "mock":
        return MockPlaceSearchAdapter(catalog.hotels)

    secret = settings.google_places_api_key
    api_key = secret.get_secret_value().strip() if secret is not None else ""
    return GooglePlacesAdapter(
        api_key=api_key or None,
        endpoint=settings.google_places_endpoint,
        region_code=settings.google_places_region_code,
        language_code=settings.google_places_language_code,
        timeout_seconds=settings.google_places_timeout_seconds,
    )


def get_cloud_vision_adapter(
    settings: Settings = Depends(get_settings),
) -> CloudVisionAdapter:
    return GoogleCloudVisionAdapter(
        timeout_seconds=settings.google_cloud_vision_timeout_seconds,
    )


@router.post(
    "/search/text",
    response_model=CandidateSearchResponse,
    summary="Rank hotels from a text query",
)
async def search_text(
    request: SearchQuery,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
    ranking: RankingService = Depends(get_ranking_service),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
) -> CandidateSearchResponse:
    required_tags = set(request.required_tags)
    cached_matches = catalog.cached_search(request.query, request.limit)
    if cached_matches:
        cached_candidates = ranking.rank_cached_text(
            request.query,
            required_tags,
            cached_matches,
            request.limit,
        )
        if cached_candidates:
            return CandidateSearchResponse(
                mode=settings.data_mode,
                request_type="text",
                ranking_version=ranking.ranking_version,
                result_source="place_cache",
                candidates=cached_candidates,
            )

    local_candidates = ranking.search_text(
        request.query,
        required_tags,
        request.limit,
    )
    if local_candidates and ranking.is_reliable_text_match(
        request.query,
        local_candidates[0],
        settings.local_search_confidence_threshold,
    ):
        return CandidateSearchResponse(
            mode=settings.data_mode,
            request_type="text",
            ranking_version=ranking.ranking_version,
            result_source="local_catalog",
            candidates=local_candidates,
        )

    if places.source_name != "google_places":
        return CandidateSearchResponse(
            mode=settings.data_mode,
            request_type="text",
            ranking_version=ranking.ranking_version,
            result_source="not_found",
            candidates=[],
        )

    try:
        place_candidates = await places.search_text(request.query, request.limit)
    except PlaceSearchError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error

    persisted_count = catalog.save_place_search(
        request.query,
        place_candidates,
        source_name=places.source_name,
    )
    cached_matches = catalog.cached_search(request.query, request.limit)
    candidates = ranking.rank_cached_text(
        request.query,
        required_tags,
        cached_matches,
        request.limit,
    )
    return CandidateSearchResponse(
        mode=settings.data_mode,
        request_type="text",
        ranking_version=ranking.ranking_version,
        result_source="google_places_saved" if candidates else "not_found",
        place_source=places.source_name,
        place_candidates_considered=len(place_candidates),
        persisted_place_candidates=persisted_count,
        candidates=candidates,
    )


@router.post(
    "/search/image",
    response_model=CandidateSearchResponse,
    summary="Identify hotel candidates with Google Cloud Vision",
)
async def search_image(
    request: ImageSearchRequest,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
    ranking: RankingService = Depends(get_ranking_service),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
    vision: CloudVisionAdapter = Depends(get_cloud_vision_adapter),
) -> CandidateSearchResponse:
    image_bytes = _decode_image(request, settings)
    try:
        evidence = await vision.analyze(image_bytes)
    except VisionConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except VisionAnalysisError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Google Cloud Vision could not analyze the image.",
        ) from error

    clues = evidence.all_clues
    if not clues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Google Cloud Vision found no usable hotel text, landmark, or "
                "logo evidence. Capture a clearer image or use text search."
            ),
        )

    location = detect_image_location(evidence)
    place_queries = _build_place_queries(evidence, location)
    place_query = place_queries[0] if place_queries else ""
    evidence_key = hashlib.sha256(repr(evidence).encode("utf-8")).hexdigest()[:24]
    cache_query = location.cache_key(
        f"visual {ranking.ranking_version} {VISUAL_CACHE_VERSION} {place_query} {evidence_key}"
    )
    cached_matches = catalog.cached_search(cache_query, request.limit)
    local_candidates = ranking.rank_visual_candidates(clues, len(catalog.hotels))
    candidates = [
        candidate
        for candidate in local_candidates
        if _is_reliable_visual_result([candidate], evidence)
        and _visual_location_matches(
            candidate.address,
            location,
            coordinates=catalog.coordinates_for(candidate.id),
        )
    ]
    if len(candidates) > 1:
        # Prefer the specific hotel matching the strongest primary OCR / best-guess Web clue
        # (e.g., Genting SkyWorlds Hotel over parent complex Resorts World Genting, or
        # Kowloon Shangri-La over Island Shangri-La).
        candidates.sort(
            key=lambda c: (
                c.match_confidence >= 0.95,
                _primary_visual_affinity(c.name, evidence),
                c.match_confidence,
                c.rating,
            ),
            reverse=True,
        )
    candidates = candidates[: request.limit]
    if candidates and not cached_matches:
        return CandidateSearchResponse(
            mode=settings.data_mode,
            request_type=request.source,
            ranking_version=ranking.ranking_version,
            result_source="local_catalog",
            recognition_source=vision.source_name,
            detected_clues=clues[:12],
            detected_location=location.label,
            detected_region_code=location.region_code,
            location_evidence_source=location.source,
            candidates=candidates,
        )

    if cached_matches:
        candidates = ranking.rank_cached_visual(cached_matches, request.limit)
        if candidates:
            return CandidateSearchResponse(
                mode=settings.data_mode,
                request_type=request.source,
                ranking_version=ranking.ranking_version,
                result_source="place_cache",
                recognition_source=vision.source_name,
                detected_clues=clues[:12],
                detected_location=location.label,
                detected_region_code=location.region_code,
                location_evidence_source=location.source,
                candidates=candidates,
            )

    place_candidates = []
    persisted_count = 0
    candidates = []
    if place_queries and places.source_name == "google_places":
        search_context = PlaceSearchContext(
            region_code=location.region_code,
            latitude=location.latitude,
            longitude=location.longitude,
        )
        for query_variant in place_queries:
            try:
                raw_places = await places.search_text(
                    query_variant,
                    max(request.limit, VISUAL_PLACE_CANDIDATE_POOL_SIZE),
                    context=search_context,
                )
            except PlaceSearchError as error:
                if place_candidates:
                    break
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Hotel lookup is temporarily unavailable. Please retry; no unrelated local hotels were substituted.",
                ) from error
            ranked_places = _rank_visual_place_candidates(
                raw_places,
                evidence,
                location,
            )
            accepted_places = [
                candidate
                for candidate in ranked_places
                if candidate.query_relevance >= VISUAL_MIN_PLACE_RELEVANCE
            ]
            if accepted_places:
                place_candidates = accepted_places
                break
        if place_candidates:
            persisted_count = catalog.save_place_search(
                cache_query,
                place_candidates,
                source_name=places.source_name,
            )
            cached_matches = catalog.cached_search(cache_query, request.limit)
            candidates = ranking.rank_cached_visual(cached_matches, request.limit)

    if not candidates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "The detected signboard text does not clearly identify one hotel "
                f"{f'near {location.label} ' if location.label else ''}from the "
                "available evidence. Capture a clearer hotel signboard or building "
                "photo, include nearby location details, or use text search."
            ),
        )
    return CandidateSearchResponse(
        mode=settings.data_mode,
        request_type=request.source,
        ranking_version=ranking.ranking_version,
        result_source="google_places_saved",
        place_source=(
            places.source_name if places.source_name == "google_places" else "not_used"
        ),
        place_candidates_considered=len(place_candidates),
        persisted_place_candidates=persisted_count,
        recognition_source=vision.source_name,
        detected_clues=clues[:12],
        detected_location=location.label,
        detected_region_code=location.region_code,
        location_evidence_source=location.source,
        candidates=candidates,
    )


@router.get(
    "/hotel-photos/{hotel_id}",
    response_model=HotelPhotoResponse,
    summary="Resolve a current Google Places photo for a hotel",
)
async def hotel_photo(
    hotel_id: str,
    catalog: HotelCatalog = Depends(get_catalog),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
) -> HotelPhotoResponse:
    hotel = catalog.find(hotel_id)
    if hotel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel was not found.",
        )
    if places.source_name != "google_places":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A Google Places photo is not available in mock mode.",
        )

    use_cache = isinstance(places, GooglePlacesAdapter)
    if use_cache:
        cached_entry = _photo_url_cache.get(hotel_id)
        if cached_entry is not None and cached_entry[0] > time.monotonic():
            return cached_entry[1]

    photo_location = detect_image_location(
        VisionEvidence(web_clues=(hotel.name, hotel.address))
    )
    try:
        place_id = catalog.place_id_for(hotel_id)
        photos_to_try = []
        if place_id:
            get_photos_fn = getattr(places, "get_photos", None)
            if callable(get_photos_fn):
                photos_to_try = await get_photos_fn(place_id, limit=4)
            else:
                single = await places.get_photo(place_id)
                if single is not None:
                    photos_to_try = [single]
        else:
            coordinates = catalog.coordinates_for(hotel_id)
            place_candidates = await places.search_text(
                f"{hotel.name}, {hotel.address}",
                3,
                context=PlaceSearchContext(
                    region_code=photo_location.region_code,
                    latitude=coordinates[0] if coordinates else None,
                    longitude=coordinates[1] if coordinates else None,
                ),
            )
            photo_candidate = _best_photo_candidate(
                hotel, place_candidates, coordinates=coordinates
            )
            if photo_candidate:
                catalog.remember_place_id(hotel_id, photo_candidate.place_id)
                if photo_candidate.photo is not None:
                    photos_to_try.append(photo_candidate.photo)
                else:
                    get_photos_fn = getattr(places, "get_photos", None)
                    if callable(get_photos_fn):
                        photos_to_try = await get_photos_fn(
                            photo_candidate.place_id, limit=4
                        )
                    else:
                        single = await places.get_photo(photo_candidate.place_id)
                        if single is not None:
                            photos_to_try = [single]
        if not photos_to_try:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Google Places has no verified photo for this hotel.",
            )
        resolved_photo = None
        last_error: PlaceSearchError | None = None
        for photo in photos_to_try:
            try:
                resolved_photo = await places.resolve_photo(
                    photo,
                    max_width=720,
                )
            except PlaceSearchError as error:
                last_error = error
                continue
            if resolved_photo is not None:
                break
        if resolved_photo is None and last_error is not None:
            raise last_error
    except HTTPException:
        raise
    except PlaceSearchError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error

    if resolved_photo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Google Places has no usable photo for this hotel.",
        )
    photo_response = HotelPhotoResponse(
        image_url=resolved_photo.photo_uri,
        attributions=[
            PhotoAttribution(
                display_name=attribution.display_name,
                uri=(
                    attribution.uri
                    if attribution.uri and attribution.uri.startswith("http")
                    else None
                ),
            )
            for attribution in resolved_photo.author_attributions
        ],
    )
    if use_cache:
        _photo_url_cache[hotel_id] = (
            time.monotonic() + _PHOTO_URL_CACHE_TTL_SECONDS,
            photo_response,
        )
    return photo_response


def _best_photo_candidate(
    hotel: HotelRecord,
    candidates: list[PlaceCandidate],
    *,
    coordinates: tuple[float, float] | None = None,
) -> PlaceCandidate | None:
    if not candidates:
        return None

    def identity_score(candidate: PlaceCandidate) -> float:
        name_score = fuzz.WRatio(hotel.name.casefold(), candidate.name.casefold())
        address_score = fuzz.token_set_ratio(
            hotel.address.casefold(),
            candidate.formatted_address.casefold(),
        )
        local_region = address_region(hotel.address)
        candidate_region = address_region(candidate.formatted_address)
        if local_region and candidate_region and local_region != candidate_region:
            return 0
        if (
            coordinates
            and candidate.latitude is not None
            and candidate.longitude is not None
        ):
            if _haversine_km(*coordinates, candidate.latitude, candidate.longitude) > 2:
                return 0
            address_score = max(address_score, 90)
        if address_score >= 75:

            def property_name(value: str) -> str:
                tokens = re.findall(r"[^\W_]+", value.casefold())
                return " ".join(
                    token
                    for token in tokens
                    if token not in {"hotel", "hotels", "resort", "resorts"}
                )

            name_score = max(
                name_score,
                fuzz.WRatio(property_name(hotel.name), property_name(candidate.name)),
            )
        if name_score < 80 or address_score < 55:
            return 0
        return (0.82 * name_score) + (0.18 * address_score)

    # Select identity before checking photo availability. Never use another
    # branch's photo because the correct hotel has no photo.
    best_candidate = max(candidates, key=identity_score)
    return best_candidate if identity_score(best_candidate) >= 80 else None


def _primary_visual_affinity(candidate_name: str, evidence: VisionEvidence) -> float:
    """Break near-ties among verified local candidates using primary signboard & best-guess clues."""
    name_norm = candidate_name.casefold()
    score = 0.0
    if evidence.web_clues:
        score += 1.2 * fuzz.token_set_ratio(evidence.web_clues[0].casefold(), name_norm)
    if evidence.text_clues:
        joined_ocr = " ".join(evidence.text_clues[:4]).casefold()
        score += 1.0 * fuzz.token_set_ratio(joined_ocr, name_norm)
    if evidence.matching_page_titles:
        score += 0.6 * fuzz.token_set_ratio(
            evidence.matching_page_titles[0].casefold(), name_norm
        )
    return round(score, 2)


def _is_reliable_visual_result(
    candidates: list[HotelCandidate],
    evidence: VisionEvidence,
) -> bool:
    if not candidates or candidates[0].match_confidence < 0.82:
        return False

    candidate_tokens = _identity_tokens(candidates[0].name)
    evidence_tokens = [
        token
        for clue in (
            *evidence.logo_clues,
            *evidence.web_clues,
            *evidence.matching_page_titles,
            *evidence.text_clues,
        )
        for token in _identity_tokens(clue)
    ]
    if not candidate_tokens or not evidence_tokens:
        return False
    matched_tokens = sum(
        any(
            fuzz.ratio(candidate_token, clue_token) >= 86
            for clue_token in evidence_tokens
        )
        for candidate_token in candidate_tokens
    )
    return matched_tokens / len(candidate_tokens) >= 0.75


_GENERIC_VISUAL_TOKENS = {
    "accommodation",
    "agoda",
    "amusement",
    "apartment",
    "architecture",
    "bedroom",
    "booking",
    "boutique",
    "building",
    "buildings",
    "city",
    "commerce",
    "commercial",
    "condominium",
    "construction",
    "country",
    "create",
    "design",
    "estate",
    "expedia",
    "exterior",
    "facade",
    "facebook",
    "five",
    "guest",
    "high",
    "house",
    "instagram",
    "interior",
    "investing",
    "klook",
    "landmark",
    "lobby",
    "lodging",
    "luxury",
    "messaging",
    "meter",
    "mixed",
    "night",
    "office",
    "park",
    "photo",
    "photos",
    "picture",
    "pinterest",
    "pool",
    "price",
    "prices",
    "property",
    "real",
    "retail",
    "reviews",
    "rise",
    "room",
    "rooms",
    "sales",
    "screenshot",
    "sky",
    "skyline",
    "skyscraper",
    "star",
    "stars",
    "swimming",
    "tea",
    "text",
    "theme",
    "tourism",
    "travel",
    "trip",
    "tripadvisor",
    "urban",
    "use",
    "vacation",
    "website",
    "youtube",
}

_LISTICLE_TITLE_PATTERN = re.compile(
    r"(?:\b(?:top|best)\s+\d+\b|\b\d+\s+best\b|\bthe\s+best\s+hotels?\b|"
    r"\bhow\s+to\b|\bideas\s*[-|]\s*pinterest\b|\bwill\s+leave\s+you\b|"
    r"\bshocked\s+by\b|\bwhat\s+\$\d+\s+gets\b|\b5[\s-]?star\b|"
    r"\bfive[\s-]?star\b|\btypes,\s*classifications\b|\bpre-engineered\b)",
    re.IGNORECASE,
)

_LODGING_TOKENS = {
    "hostel",
    "hotel",
    "hotels",
    "inn",
    "lakehouse",
    "lodge",
    "motel",
    "resort",
    "resorts",
    "suite",
    "suites",
    "villa",
    "villas",
}


def _distinctive_name_tokens(value: str, location_tokens: set[str] | None = None) -> list[str]:
    extra_ignored = location_tokens or set()
    return [
        token
        for token in _identity_tokens(value)
        if token not in _GENERIC_VISUAL_TOKENS
        and token not in extra_ignored
        and not token.isdigit()
    ]


def _build_place_queries(
    evidence: VisionEvidence,
    location: ImageLocationContext,
) -> list[str]:
    """Select ranked, hotel-specific search queries without generic category noise."""
    generic_ui_tokens = {
        "app",
        "button",
        "camera",
        "candidate",
        "candidates",
        "catalogue",
        "click",
        "cloud",
        "confirm",
        "detected",
        "evidence",
        "gallery",
        "image",
        "match",
        "prototype",
        "ranked",
        "review",
        "scan",
        "screen",
        "selected",
        "tap",
        "vision",
    }
    location_label = re.sub(
        r"[^a-z0-9]+",
        " ",
        (location.label or "").casefold(),
    ).strip()
    location_tokens = set(location_label.split())
    anchor_tokens = {
        token
        for clue in (*evidence.logo_clues, *evidence.text_clues)
        for token in _distinctive_name_tokens(clue, location_tokens)
    }

    scored_clues: list[tuple[int, int, str, str]] = []
    sources = (
        (evidence.web_clues, 180, "web"),
        (evidence.matching_page_titles, 145, "web_page"),
        (evidence.logo_clues, 140, "logo"),
        (evidence.text_clues, 130, "ocr"),
        (evidence.landmark_clues, 45, "landmark"),
    )
    sequence = 0
    for values, source_score, source_name in sources:
        for value in values:
            clue = re.sub(r"\s+", " ", value).strip(" .,-|")
            normalized = re.sub(r"[^a-z0-9]+", " ", clue.casefold()).strip()
            tokens = normalized.split()
            if not tokens or not any(character.isalpha() for character in clue):
                continue
            if generic_ui_tokens.intersection(tokens):
                continue
            if source_name == "landmark" and "conflict" in location.source:
                continue

            distinctive = _distinctive_name_tokens(clue, location_tokens)
            # Never pick bare category words like "Hotel", "Resort", or "commercial building".
            if not distinctive:
                continue
            if _LISTICLE_TITLE_PATTERN.search(clue):
                continue

            clue_region = address_region(clue)
            if (
                location.region_code
                and clue_region
                and clue_region != location.region_code
            ):
                # Skip unrelated regional web entities (e.g. MGM Macau when photo is Shanghai).
                continue

            score = source_score
            if _LODGING_TOKENS.intersection(tokens):
                score += 22
            if 1 <= len(tokens) <= 6:
                score += 20
            if len(distinctive) >= 2:
                score += 18
            if source_name in ("web", "web_page") and anchor_tokens:
                if anchor_tokens.intersection(distinctive):
                    score += 45
            if location_label and location_label in normalized and normalized != location_label:
                score += 35
            if any(
                phrase in normalized
                for phrase in (
                    "hotels and resorts",
                    "resorts international",
                    "hotel group",
                    "official website",
                )
            ):
                score -= 45
            if any(character.isalpha() for character in clue) and clue.upper() == clue:
                score += 12
            if len(clue) > 85:
                score -= 28
            if "youtube" in normalized or "tripadvisor" in normalized:
                score -= 22
            if tokens[0].isdigit():
                score -= 10
            # Slightly favour clean entity names without long title separators (" | ", " - ").
            if source_name == "web_page" and (" - " in clue or " | " in clue):
                score -= 12
            scored_clues.append((score, -sequence, source_name, clue))
            sequence += 1

    ordered = sorted(scored_clues, reverse=True)
    if not ordered:
        return []

    def _finalize(parts: list[str]) -> str:
        query = " ".join(parts).strip()
        if location.label and location.label.casefold() not in query.casefold():
            query = f"{query} {location.label}".strip()
        if query and not _LODGING_TOKENS.intersection(
            re.sub(r"[^a-z0-9]+", " ", query.casefold()).split()
        ):
            query = f"{query} hotel"
        return query[:240]

    selected: list[str] = []
    seen: set[str] = set()
    best_score = ordered[0][0]
    selected_source = ""
    for score, _, source_name, clue in ordered:
        normalized = clue.casefold()
        if normalized in seen or any(
            normalized in existing.casefold() or existing.casefold() in normalized
            for existing in selected
        ):
            continue
        if selected:
            shares_identity = _clues_share_identity(selected[0], clue)
            combines_split_ocr = (
                selected_source == source_name == "ocr" and score >= best_score - 30
            )
            if not shares_identity and not combines_split_ocr:
                continue
            if score < best_score - 45:
                continue
        selected.append(clue)
        seen.add(normalized)
        selected_source = source_name
        if len(selected) == 2:
            break

    queries: list[str] = []
    primary = _finalize(selected)
    if primary:
        queries.append(primary)

    # Secondary fallback query: cleanest OCR signboard or distinct runner-up web hotel entity.
    primary_tokens = set(_distinctive_name_tokens(primary, location_tokens))
    for _, _, source_name, clue in ordered:
        if source_name not in ("ocr", "web", "logo"):
            continue
        clue_tokens = set(_distinctive_name_tokens(clue, location_tokens))
        if not clue_tokens or clue_tokens == primary_tokens:
            continue
        secondary = _finalize([clue])
        if secondary.casefold() not in {q.casefold() for q in queries}:
            queries.append(secondary)
            break

    return queries


def _build_place_query(
    evidence: VisionEvidence,
    location: ImageLocationContext,
) -> str:
    """Return primary Places query selected from hotel-specific Vision clues."""
    queries = _build_place_queries(evidence, location)
    return queries[0] if queries else ""


def _identity_tokens(value: str) -> list[str]:
    ignored = {
        "and",
        "the",
        "of",
        "on",
        "at",
        "conference",
        "centre",
        "center",
        "hotel",
        "hotels",
        "hostel",
        "inn",
        "lodge",
        "motel",
        "resort",
        "resorts",
    }
    return [
        token
        for token in re.sub(r"[^a-z0-9]+", " ", value.casefold()).split()
        if len(token) >= 3 and token not in ignored
    ]


def _clues_share_identity(first: str, second: str) -> bool:
    first_tokens = set(_identity_tokens(first))
    second_tokens = set(_identity_tokens(second))
    if not first_tokens or not second_tokens:
        return False
    overlap = first_tokens.intersection(second_tokens)
    return len(overlap) / min(len(first_tokens), len(second_tokens)) >= 0.5


def _rank_visual_place_candidates(
    candidates: list[PlaceCandidate],
    evidence: VisionEvidence,
    location: ImageLocationContext,
) -> list[PlaceCandidate]:
    identity_clues = (
        *evidence.logo_clues,
        *evidence.web_clues,
        *evidence.matching_page_titles,
        *evidence.text_clues,
        " ".join(evidence.text_clues),
    )
    visual_clues = (
        *evidence.landmark_clues,
        *evidence.web_clues,
        *evidence.matching_page_titles,
    )
    ranked: list[PlaceCandidate] = []
    for candidate in candidates:
        if not _visual_location_matches(
            candidate.formatted_address,
            location,
            coordinates=(
                (candidate.latitude, candidate.longitude)
                if candidate.latitude is not None and candidate.longitude is not None
                else None
            ),
        ):
            continue
        candidate_name = candidate.name.casefold()
        combined = f"{candidate.name} {candidate.formatted_address}".casefold()
        identity_score = max(
            (fuzz.WRatio(clue.casefold(), candidate_name) for clue in identity_clues),
            default=0,
        )
        token_support, is_brand_branch_match = _candidate_identity_support(
            candidate.name,
            identity_clues,
            address=candidate.formatted_address,
        )
        # A nearby hotel or a shared word such as "hotel" is not an identity.
        if token_support < 75 and not is_brand_branch_match:
            continue
        if token_support == 0:
            identity_score = min(identity_score, 45)
        visual_score = max(
            (fuzz.token_set_ratio(clue.casefold(), combined) for clue in visual_clues),
            default=identity_score,
        )
        location_score = _place_location_score(candidate, location)
        provider_score = candidate.query_relevance * 100
        confidence = (
            (0.55 * identity_score)
            + (0.20 * token_support)
            + (0.10 * visual_score)
            + (0.10 * location_score)
            + (0.05 * provider_score)
        )
        if is_brand_branch_match and token_support < 75:
            # Multi-word brand signboard without city text (e.g. "GRAND HYATT"):
            # surface honest candidate branches for manual confirmation, never claim 99%.
            confidence = min(confidence, 78)
        if token_support == 0 and identity_score < 60:
            confidence = min(confidence, 54)
        ranked.append(
            replace(
                candidate,
                query_relevance=round(min(max(confidence / 100, 0), 1), 4),
            )
        )
    return sorted(ranked, key=lambda candidate: candidate.query_relevance, reverse=True)


def _visual_location_matches(
    address: str,
    location: ImageLocationContext,
    *,
    coordinates: tuple[float, float] | None = None,
) -> bool:
    candidate_region = address_region(address)
    if candidate_region is None and coordinates is not None:
        candidate_region = coordinates_region(*coordinates)
    if (
        location.region_code
        and candidate_region
        and location.region_code != candidate_region
    ):
        return False
    if coordinates and location.latitude is not None and location.longitude is not None:
        if _haversine_km(location.latitude, location.longitude, *coordinates) > 150:
            return False
    # With a foreign location hint, unknown-address local matches must not win
    # simply because the catalogue contains many Malaysian hotels.
    if location.region_code and candidate_region is None:
        return False
    return True


def _candidate_identity_support(
    candidate_name: str,
    identity_clues: tuple[str, ...],
    *,
    address: str = "",
) -> tuple[float, bool]:
    candidate_tokens = set(_identity_tokens(candidate_name))
    if not candidate_tokens:
        return 0.0, False
    address_tokens = set(_identity_tokens(address)) if address else set()
    core_name_tokens = candidate_tokens - address_tokens
    best_support = 0.0
    brand_branch_match = False
    for clue in identity_clues:
        clue_tokens = set(_identity_tokens(clue))
        if not clue_tokens:
            continue
        matched = sum(
            any(fuzz.ratio(token, clue_token) >= 86 for clue_token in clue_tokens)
            for token in candidate_tokens
        )
        best_support = max(
            best_support,
            (matched / len(candidate_tokens)) * 100,
        )
        # Allow multi-word specific brand signboards (e.g. "GRAND HYATT", >=2 distinctive tokens)
        # when all non-address tokens of the hotel name are matched and the unmatched tokens are
        # city/branch words from the address. A single brand token like "Hilton" stays rejected.
        if core_name_tokens and len(core_name_tokens) >= 2:
            distinctive_core = [
                t for t in core_name_tokens if t not in _GENERIC_VISUAL_TOKENS
            ]
            if len(distinctive_core) >= 2:
                core_matched = sum(
                    any(fuzz.ratio(token, clue_token) >= 86 for clue_token in clue_tokens)
                    for token in distinctive_core
                )
                if core_matched == len(distinctive_core):
                    brand_branch_match = True
    return best_support, brand_branch_match


def _place_location_score(
    candidate: PlaceCandidate,
    location: ImageLocationContext,
) -> float:
    if not location.has_signal:
        return 70
    combined = f"{candidate.name} {candidate.formatted_address}".casefold()
    if location.label and location.label.casefold() in combined:
        return 100
    if (
        location.latitude is not None
        and location.longitude is not None
        and candidate.latitude is not None
        and candidate.longitude is not None
    ):
        distance_km = _haversine_km(
            location.latitude,
            location.longitude,
            candidate.latitude,
            candidate.longitude,
        )
        return max(0, 100 - min(distance_km, 100))
    return 70


def _haversine_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    radius_km = 6371.0
    phi_a = math.radians(latitude_a)
    phi_b = math.radians(latitude_b)
    delta_phi = math.radians(latitude_b - latitude_a)
    delta_lambda = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * radius_km * math.asin(math.sqrt(haversine))


def _decode_image(request: ImageSearchRequest, settings: Settings) -> bytes:
    try:
        image_bytes = base64.b64decode(request.image_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="image_base64 must contain a valid base64-encoded image.",
        ) from error

    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded image is empty.",
        )
    if len(image_bytes) > settings.google_cloud_vision_max_image_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The uploaded image exceeds the configured size limit.",
        )

    suffix = Path(request.filename).suffix.casefold()
    supported_suffixes = {".jpg", ".jpeg", ".png", ".webp"}
    is_jpeg = image_bytes.startswith(b"\xff\xd8\xff")
    is_png = image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP"
    if suffix not in supported_suffixes or not (is_jpeg or is_png or is_webp):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only valid JPEG, PNG, and WebP images are accepted.",
        )
    return image_bytes


@router.post(
    "/candidates",
    response_model=CandidateSearchResponse,
    summary="Return controlled visual-search candidates",
)
async def visual_candidates(
    request: CandidateRequest,
    settings: Settings = Depends(get_settings),
    ranking: RankingService = Depends(get_ranking_service),
) -> CandidateSearchResponse:
    candidates = ranking.rank_visual_candidates(request.visual_hints, request.limit)
    return CandidateSearchResponse(
        mode=settings.data_mode,
        request_type=request.source,
        ranking_version=ranking.ranking_version,
        candidates=candidates,
    )


@router.get(
    "/provider-offers/{hotel_id}",
    response_model=list[ProviderOffer],
    summary="Retired undated offer route; use the dated live search endpoint",
)
async def provider_offers(
    hotel_id: str,
    catalog: HotelCatalog = Depends(get_catalog),
) -> list[ProviderOffer]:
    if catalog.find(hotel_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel was not found.",
        )

    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail=(
            "Live offers require stay dates. POST to "
            "/api/v1/provider-offers/{hotel_id}/search. Stored sample prices are not served."
        ),
    )


@router.post("/provider-offers/{hotel_id}/search", response_model=list[ProviderResult])
async def search_provider_offers(
    hotel_id: str,
    request: OfferSearch,
    response: Response,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
) -> list[ProviderResult]:
    hotel = catalog.find(hotel_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel was not found.")
    response.headers["Cache-Control"] = "no-store"
    return await _offers_for_hotel(hotel, request, settings, catalog, places)


@router.get("/hotels/{place_id}/review-insights")
async def review_insights(place_id: str, response: Response,
                          settings: Settings = Depends(get_settings),
                          catalog: HotelCatalog = Depends(get_catalog),
                          places: PlaceSearchAdapter = Depends(get_place_search_adapter)):
    response.headers["Cache-Control"] = "no-store"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
        raise HTTPException(422, "Invalid hotel ID.")
    if not settings.o2_bundle:
        return {"status": "model_unavailable", "groups": []}
    if places.source_name != "google_places":
        return {"status": "source_unavailable", "groups": []}
    hotel = catalog.find(place_id)
    google_id = (
        await _resolve_google_place_id(hotel, settings, catalog, places)
        if hotel is not None
        else place_id
    )
    if not google_id:
        return {"status": "source_unavailable", "groups": []}
    try:
        details = await asyncio.wait_for(places.get_details(google_id), settings.google_places_timeout_seconds)
    except (PlaceSearchError, asyncio.TimeoutError):
        details = None
    if details is None:
        return {"status": "source_unavailable", "groups": []}
    try:
        return await asyncio.to_thread(analyse_reviews, details.reviews, settings.o2_bundle)
    except (ImportError, OSError, ValueError, RuntimeError):
        return {"status": "model_unavailable", "groups": []}


@router.get("/hotels/{place_id}/dashboard", response_model=HotelDashboard)
async def hotel_dashboard(
    place_id: str,
    response: Response,
    checkin: str | None = Query(default=None),
    checkout: str | None = Query(default=None),
    adults: int = Query(default=2, ge=1, le=4),
    rooms: int = Query(default=1, ge=1, le=4),
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
) -> HotelDashboard:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
        raise HTTPException(status_code=422, detail="Invalid place ID.")
    try:
        start, end = resolve_stay_dates(checkin, checkout)
        stay = OfferSearch(
            source="live", checkin=start, checkout=end, adults=adults, rooms=rooms
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail="Choose valid stay dates and at least one adult per room.",
        ) from error
    # Reviews and live quotes are request-time data, not permanent catalogue data.
    response.headers["Cache-Control"] = "no-store"
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        return await build_dashboard(place_id, stay, settings, catalog, places, client)


@router.post("/provider-search", response_model=DirectOfferResults)
async def search_providers_by_name(
    request: DirectOfferSearch,
    response: Response,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
    places: PlaceSearchAdapter = Depends(get_place_search_adapter),
) -> DirectOfferResults:
    response.headers["Cache-Control"] = "no-store"
    hotel = catalog.find_named_property(request.query)
    if hotel is None and places.source_name == "google_places":
        try:
            candidates = await asyncio.wait_for(
                places.search_text(request.query, 3),
                timeout=settings.google_places_timeout_seconds,
            )
        except (PlaceSearchError, asyncio.TimeoutError):
            rows = unresolved_offers(request)
            for row in rows:
                row.status = "error"
                row.detail = "Hotel identity lookup is temporarily unavailable. Retry or open a provider search."
            return DirectOfferResults(hotel_id=None, hotel_name=None, providers=rows)
        query = " ".join(re.findall(r"[^\W_]+", request.query.casefold()))
        matches = {}
        for candidate in candidates:
            identities = (
                candidate.name,
                f"{candidate.name} {candidate.formatted_address}",
            )
            if any(
                fuzz.ratio(query, " ".join(re.findall(r"[^\W_]+", value.casefold())))
                >= 92
                for value in identities
            ):
                matches[candidate.place_id] = candidate
        # A broad destination/brand query must still go through candidate confirmation.
        if len(matches) == 1:
            match = next(iter(matches.values()))
            catalog.save_place_search(
                request.query, [match], source_name=places.source_name
            )
            hotel = catalog.find_by_place_id(match.place_id)
    if hotel is None:
        return DirectOfferResults(
            hotel_id=None, hotel_name=None, providers=unresolved_offers(request)
        )
    return DirectOfferResults(
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        providers=await _offers_for_hotel(hotel, request, settings, catalog, places),
    )


@router.post("/provider-links/resolve", response_model=PropertyLinkResult)
async def provider_property_link(
    request: PropertyLinkRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
) -> PropertyLinkResult:
    response.headers["Cache-Control"] = "no-store"
    hotel = (
        catalog.find(request.hotel_id)
        if request.hotel_id
        else catalog.find_named_property(request.hotel_name)
    )
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        return await resolve_property_link(settings, hotel, request, client)


async def _resolve_google_place_id(
    hotel: HotelRecord,
    settings: Settings,
    catalog: HotelCatalog,
    places: PlaceSearchAdapter,
) -> str | None:
    if places.source_name != "google_places":
        return None
    known_id = catalog.place_id_for(hotel.id) or settings.google_hotel_place_ids.get(
        hotel.id
    )
    if known_id:
        return known_id

    coordinates = catalog.coordinates_for(hotel.id)
    location = detect_image_location(VisionEvidence(web_clues=(hotel.name, hotel.address)))
    try:
        candidates = await asyncio.wait_for(
            places.search_text(
                f"{hotel.name}, {hotel.address}",
                3,
                context=PlaceSearchContext(
                    region_code=location.region_code,
                    latitude=coordinates[0] if coordinates else None,
                    longitude=coordinates[1] if coordinates else None,
                ),
            ),
            settings.google_places_timeout_seconds,
        )
    except (PlaceSearchError, asyncio.TimeoutError):
        return None

    matches = [
        candidate
        for candidate in candidates
        if _best_photo_candidate(hotel, [candidate], coordinates=coordinates) is not None
    ]
    if len(matches) != 1:
        return None
    place_id = matches[0].place_id
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", place_id):
        return None
    catalog.remember_place_id(hotel.id, place_id)
    return place_id


async def _offers_for_hotel(
    hotel: HotelRecord,
    request: OfferSearch,
    settings: Settings,
    catalog: HotelCatalog,
    places: PlaceSearchAdapter,
) -> list[ProviderResult]:
    await _resolve_google_place_id(hotel, settings, catalog, places)
    identity, business_status = await current_offer_identity(
        settings, catalog, hotel, places
    )
    if business_status in {"CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY"}:
        rows = unresolved_offers(
            DirectOfferSearch(query=identity.name[:120], **request.model_dump())
        )
        for row in rows:
            row.status = "no_match"
            row.detail = "Google Places marks this property as closed. No rate was requested; confirm its current status with the provider."
    else:
        async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
            rows = await compare_offers(settings, identity, request, client)
    for row in rows:
        row.resolved_hotel_name = identity.name
        if identity.name.casefold() != hotel.name.casefold():
            row.identity_notice = f"Google currently lists this property as {identity.name}. Prices and links use this current listing."
    return rows
