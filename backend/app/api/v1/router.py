import base64
import binascii
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import Settings, get_settings
from app.schemas import (
    CandidateRequest,
    CandidateSearchResponse,
    CandidateSource,
    HotelCandidate,
    ImageSearchRequest,
    ProviderOffer,
    SearchQuery,
)
from app.services.catalog import HotelCatalog
from app.services.places import (
    GooglePlacesAdapter,
    MockPlaceSearchAdapter,
    PlaceSearchAdapter,
    PlaceSearchError,
)
from app.services.ranking import RankingService
from app.services.vision import (
    CloudVisionAdapter,
    GoogleCloudVisionAdapter,
    VisionAnalysisError,
    VisionConfigurationError,
)

router = APIRouter()


@lru_cache
def _catalog_for_path(database_path: str) -> HotelCatalog:
    return HotelCatalog(Path(database_path))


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

    place_query = " ".join(clues[:3])[:240]
    candidates = ranking.rank_visual_candidates(clues, request.limit)
    if _is_reliable_visual_result(candidates):
        return CandidateSearchResponse(
            mode=settings.data_mode,
            request_type=request.source,
            ranking_version=ranking.ranking_version,
            result_source="local_catalog",
            recognition_source=vision.source_name,
            detected_clues=clues[:12],
            candidates=candidates,
        )

    cached_matches = catalog.cached_search(place_query, request.limit)
    if cached_matches:
        candidates = ranking.rank_cached_text(
            place_query,
            set(),
            cached_matches,
            request.limit,
        )
        if candidates:
            return CandidateSearchResponse(
                mode=settings.data_mode,
                request_type=request.source,
                ranking_version=ranking.ranking_version,
                result_source="place_cache",
                recognition_source=vision.source_name,
                detected_clues=clues[:12],
                candidates=candidates,
            )

    place_candidates = []
    persisted_count = 0
    candidates = []
    if place_query and places.source_name == "google_places":
        try:
            place_candidates = await places.search_text(place_query, request.limit)
        except PlaceSearchError:
            place_candidates = []
        persisted_count = catalog.save_place_search(
            place_query,
            place_candidates,
            source_name=places.source_name,
        )
        cached_matches = catalog.cached_search(place_query, request.limit)
        candidates = ranking.rank_cached_text(
            place_query,
            set(),
            cached_matches,
            request.limit,
        )

    if not candidates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "The detected signboard text does not clearly identify one hotel "
                "in the prototype catalogue. Capture a closer hotel-name photo "
                "or use text search."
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
        candidates=candidates,
    )


def _is_reliable_visual_result(candidates: list[HotelCandidate]) -> bool:
    if not candidates or candidates[0].match_confidence < 0.82:
        return False
    return not (
        len(candidates) > 1
        and candidates[0].match_confidence - candidates[1].match_confidence < 0.08
    )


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
    summary="Return traceable mock provider offers from SQLite",
)
async def provider_offers(
    hotel_id: str,
    settings: Settings = Depends(get_settings),
    catalog: HotelCatalog = Depends(get_catalog),
) -> list[ProviderOffer]:
    if settings.data_mode == "live":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Live provider offers are not configured. Set "
                "HEREWEGO_DATA_MODE=mock for the controlled prototype dataset."
            ),
        )
    if catalog.find(hotel_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel was not found.",
        )

    return list(catalog.offers_for(hotel_id))
