import asyncio
import base64
import shutil
import sqlite3
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.router import (
    get_catalog,
    get_cloud_vision_adapter,
    get_place_search_adapter,
)
from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.dashboard import PlaceDetails, PlaceReview, ReviewAuthor
from app.services import review_insights as review_service
from app.services.catalog import HotelCatalog
from app.services.places import (
    PlaceCandidate,
    PlacePhoto,
    PlacePhotoAttribution,
    PlaceSearchContext,
    ResolvedPlacePhoto,
)
from app.services.vision import VisionEvidence, VisionLandmarkLocation

client = TestClient(app)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = BACKEND_ROOT / "app" / "data" / "herewego.db"


@pytest.fixture(autouse=True)
def controlled_catalog(tmp_path):
    """Keep API tests reproducible as the development catalogue learns hotels."""
    database_path = tmp_path / "controlled-herewego.db"
    shutil.copy2(DATABASE_PATH, database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute("DELETE FROM place_search_cache")
        connection.execute("DELETE FROM discovered_hotels")
        # The mapping table is introduced when HotelCatalog is initialized.
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'hotel_place_ids'"
        ).fetchone():
            connection.execute("DELETE FROM hotel_place_ids")
        connection.commit()

    app.dependency_overrides[get_catalog] = lambda: HotelCatalog(database_path)
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_catalog, None)


class StubCloudVisionAdapter:
    source_name = "google_cloud_vision"

    def __init__(
        self,
        clues: list[str],
        *,
        landmark_clues: tuple[str, ...] = (),
        logo_clues: tuple[str, ...] = (),
        web_clues: tuple[str, ...] = (),
        matching_page_titles: tuple[str, ...] = (),
        landmark_locations: tuple[VisionLandmarkLocation, ...] = (),
    ):
        self._clues = clues
        self._landmark_clues = landmark_clues
        self._logo_clues = logo_clues
        self._web_clues = web_clues
        self._matching_page_titles = matching_page_titles
        self._landmark_locations = landmark_locations

    async def analyze(self, image_bytes: bytes) -> VisionEvidence:
        assert image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        return VisionEvidence(
            text_clues=tuple(self._clues),
            landmark_clues=self._landmark_clues,
            logo_clues=self._logo_clues,
            web_clues=self._web_clues,
            matching_page_titles=self._matching_page_titles,
            landmark_locations=self._landmark_locations,
        )


class StubGooglePlacesAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.call_count = 0
        self.last_query: str | None = None
        self.last_context: PlaceSearchContext | None = None

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        self.call_count += 1
        self.last_query = query
        self.last_context = context
        return [
            PlaceCandidate(
                place_id="mandarin-oriental-google-id",
                name="Mandarin Oriental, Kuala Lumpur",
                formatted_address=(
                    "Kuala Lumpur City Centre, 50088 Kuala Lumpur, Malaysia"
                ),
                rating=4.7,
                types=("hotel", "lodging"),
                query_relevance=0.98,
            )
        ][:limit]


class NoResultsPlaceAdapter:
    source_name = "mock_places"

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        return []


class StubHongKongPlacesAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.last_query: str | None = None
        self.last_context: PlaceSearchContext | None = None

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        self.last_query = query
        self.last_context = context
        return [
            PlaceCandidate(
                place_id="cordis-hong-kong-place-id",
                name="Cordis, Hong Kong",
                formatted_address="555 Shanghai Street, Mong Kok, Hong Kong",
                rating=4.5,
                types=("hotel", "lodging"),
                query_relevance=0.98,
                latitude=22.3186,
                longitude=114.1687,
            ),
            PlaceCandidate(
                place_id="royal-plaza-hong-kong-place-id",
                name="Royal Plaza Hotel",
                formatted_address="193 Prince Edward Road West, Hong Kong",
                rating=4.4,
                types=("hotel", "lodging"),
                query_relevance=0.90,
                latitude=22.3244,
                longitude=114.1737,
            ),
            PlaceCandidate(
                place_id="cityview-hong-kong-place-id",
                name="The Cityview",
                formatted_address="23 Waterloo Road, Yau Ma Tei, Hong Kong",
                rating=4.1,
                types=("hotel", "lodging"),
                query_relevance=0.82,
                latitude=22.3134,
                longitude=114.1719,
            ),
        ][:limit]


class StubConflictingLandmarkPlacesAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.requested_limit = 0
        self.last_query: str | None = None
        self.last_context: PlaceSearchContext | None = None

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        self.requested_limit = limit
        self.last_query = query
        self.last_context = context
        places = [
            PlaceCandidate(
                place_id=f"reykjavik-{index}",
                name=name,
                formatted_address=f"Reykjavik address {index}, Iceland",
                rating=4.0,
                types=("hotel", "lodging"),
                query_relevance=max(0.7, 0.98 - (index * 0.03)),
            )
            for index, name in enumerate(
                (
                    "Center Hotels Arnarhvoll",
                    "Thingholt by Center Hotels",
                    "Tower Suites Reykjavik",
                    "Hotel Borg by Keahotels",
                    "Reykjavik Konsulat Hotel",
                    "Harpa View Hotel",
                )
            )
        ]
        places.extend(
            [
                PlaceCandidate(
                    place_id="kowloon-shangri-la-hong-kong",
                    name="Kowloon Shangri-La, Hong Kong",
                    formatted_address=(
                        "64 Mody Road, Tsim Sha Tsui East, Kowloon, Hong Kong"
                    ),
                    rating=4.6,
                    types=("hotel", "lodging"),
                    query_relevance=0.78,
                ),
                PlaceCandidate(
                    place_id="island-shangri-la-hong-kong",
                    name="Island Shangri-La, Hong Kong",
                    formatted_address="Pacific Place, Supreme Court Road, Hong Kong",
                    rating=4.7,
                    types=("hotel", "lodging"),
                    query_relevance=0.75,
                ),
            ]
        )
        return places[:limit]


class StubGooglePhotoAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.last_context: PlaceSearchContext | None = None

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: PlaceSearchContext | None = None,
    ) -> list[PlaceCandidate]:
        self.last_context = context
        return [
            PlaceCandidate(
                place_id="sunway-resort-place-id",
                name="Sunway Resort Hotel",
                formatted_address="Bandar Sunway, Selangor, Malaysia",
                rating=4.8,
                types=("hotel", "lodging"),
                photo=PlacePhoto(
                    name="places/sunway-resort-place-id/photos/photo-1",
                    author_attributions=(
                        PlacePhotoAttribution(
                            display_name="Example Photographer",
                            uri="https://example.com/photographer",
                        ),
                    ),
                ),
            )
        ][:limit]

    async def resolve_photo(
        self,
        photo: PlacePhoto,
        *,
        max_width: int,
    ) -> ResolvedPlacePhoto | None:
        assert max_width == 720
        return ResolvedPlacePhoto(
            photo_uri="https://lh3.googleusercontent.com/sunway-photo",
            author_attributions=photo.author_attributions,
        )


def _post_cloud_vision_image(
    clues: list[str],
    *,
    landmark_clues: tuple[str, ...] = (),
    logo_clues: tuple[str, ...] = (),
    web_clues: tuple[str, ...] = (),
    matching_page_titles: tuple[str, ...] = (),
    landmark_locations: tuple[VisionLandmarkLocation, ...] = (),
    places_adapter: object | None = None,
):
    app.dependency_overrides[get_cloud_vision_adapter] = lambda: (
        StubCloudVisionAdapter(
            clues,
            landmark_clues=landmark_clues,
            logo_clues=logo_clues,
            web_clues=web_clues,
            matching_page_titles=matching_page_titles,
            landmark_locations=landmark_locations,
        )
    )
    app.dependency_overrides[get_place_search_adapter] = lambda: (
        places_adapter or NoResultsPlaceAdapter()
    )
    try:
        return client.post(
            "/api/v1/search/image",
            json={
                "source": "camera",
                "filename": "hotel-signboard.png",
                "image_base64": base64.b64encode(
                    b"\x89PNG\r\n\x1a\ncontrolled-fixture"
                ).decode("ascii"),
                "limit": 3,
            },
        )
    finally:
        app.dependency_overrides.pop(get_cloud_vision_adapter, None)
        app.dependency_overrides.pop(get_place_search_adapter, None)


def test_health_reports_mock_mode_and_security_headers() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["data_mode"] == "mock"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]


def test_swagger_ui_is_available_in_development() -> None:
    response = client.get("/docs")

    assert response.status_code == 200
    assert "Swagger UI" in response.text


def test_flutter_web_local_origin_is_allowed() -> None:
    response = client.options(
        "/api/v1/search/text",
        headers={
            "Origin": "http://localhost:54321",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ("http://localhost:54321")


def test_text_search_returns_ranked_top_three_candidates() -> None:
    response = client.post(
        "/api/v1/search/text",
        json={"query": "Sunway", "required_tags": [], "limit": 3},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "mock"
    assert payload["request_type"] == "text"
    assert payload["result_source"] == "local_catalog"
    assert payload["place_source"] == "not_used"
    assert payload["place_candidates_considered"] == 0
    assert payload["ranking_version"] == "week5-identity-first-vision-v6"
    assert len(payload["candidates"]) == 3
    assert payload["candidates"][0]["id"] == "sunway-resort"
    assert payload["candidates"][0]["match_confidence"] >= 0.95


def test_text_search_tolerates_a_misspelled_hotel_name() -> None:
    response = client.post(
        "/api/v1/search/text",
        json={"query": "Sunwey Resor Hotel"},
    )

    assert response.status_code == 200
    first_candidate = response.json()["candidates"][0]
    assert first_candidate["id"] == "sunway-resort"
    assert first_candidate["match_confidence"] >= 0.8


def test_hotel_photo_returns_google_image_and_attribution() -> None:
    places = StubGooglePhotoAdapter()
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        response = client.get("/api/v1/hotel-photos/sunway-resort")
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)

    assert response.status_code == 200
    assert places.last_context is not None
    assert places.last_context.region_code == "MY"
    assert response.json() == {
        "image_url": "https://lh3.googleusercontent.com/sunway-photo",
        "source": "Google Places",
        "attributions": [
            {
                "display_name": "Example Photographer",
                "uri": "https://example.com/photographer",
            }
        ],
    }


def test_text_search_resolves_alias_and_location_disambiguation() -> None:
    alias_response = client.post(
        "/api/v1/search/text",
        json={"query": "klcc traders", "limit": 3},
    )
    location_response = client.post(
        "/api/v1/search/text",
        json={"query": "Jalan Pinang", "limit": 3},
    )
    typo_response = client.post(
        "/api/v1/search/text",
        json={"query": "Grand Hyat KL", "limit": 3},
    )

    assert alias_response.status_code == 200
    assert location_response.status_code == 200
    assert typo_response.status_code == 200
    assert alias_response.json()["candidates"][0]["id"] == "traders-kl"
    assert location_response.json()["candidates"][0]["id"] == "grand-hyatt-kl"
    assert typo_response.json()["candidates"][0]["id"] == "grand-hyatt-kl"


def test_required_tags_act_as_strict_filters() -> None:
    response = client.post(
        "/api/v1/search/text",
        json={
            "query": "Kuala Lumpur",
            "required_tags": ["budget_friendly", "family_friendly"],
        },
    )

    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert [candidate["id"] for candidate in candidates] == ["aloft-kl"]


def test_unknown_hotel_is_saved_and_reused_without_a_second_places_call(
    tmp_path,
) -> None:
    database_path = tmp_path / "herewego-test.db"
    shutil.copy2(DATABASE_PATH, database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute("DELETE FROM place_search_cache")
        connection.execute("DELETE FROM discovered_hotels")
        connection.commit()
    catalog = HotelCatalog(database_path)
    places = StubGooglePlacesAdapter()
    app.dependency_overrides[get_catalog] = lambda: catalog
    app.dependency_overrides[get_place_search_adapter] = lambda: places

    try:
        first_response = client.post(
            "/api/v1/search/text",
            json={"query": "Mandarin Oriental Kuala Lumpur", "limit": 3},
        )
        second_response = client.post(
            "/api/v1/search/text",
            json={"query": "Mandarin Oriental Kuala Lumpur", "limit": 3},
        )
    finally:
        app.dependency_overrides.pop(get_catalog, None)
        app.dependency_overrides.pop(get_place_search_adapter, None)

    assert first_response.status_code == 200
    first_payload = first_response.json()
    assert first_payload["result_source"] == "google_places_saved"
    assert first_payload["persisted_place_candidates"] == 1
    assert first_payload["candidates"][0]["name"] == ("Mandarin Oriental, Kuala Lumpur")

    assert second_response.status_code == 200
    assert second_response.json()["result_source"] == "place_cache"
    assert second_response.json()["candidates"][0]["id"] == (
        first_payload["candidates"][0]["id"]
    )
    assert places.call_count == 1

    reopened_catalog = HotelCatalog(database_path)
    assert (
        reopened_catalog.cached_search(
            "Mandarin Oriental Kuala Lumpur",
            3,
        )[0].hotel.name
        == "Mandarin Oriental, Kuala Lumpur"
    )


def test_invalid_query_and_unknown_fields_are_rejected() -> None:
    invalid_query = client.post(
        "/api/v1/search/text",
        json={"query": "!!"},
    )
    unknown_field = client.post(
        "/api/v1/search/text",
        json={"query": "Sunway", "api_key": "must-not-be-accepted"},
    )

    assert invalid_query.status_code == 422
    assert unknown_field.status_code == 422


def test_visual_candidate_contract_returns_three_ranked_matches() -> None:
    response = client.post(
        "/api/v1/candidates",
        json={
            "source": "camera",
            "image_reference": "hotel-signboard.jpg",
            "visual_hints": ["Sunway"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["request_type"] == "camera"
    assert payload["place_source"] == "not_used"
    assert payload["place_candidates_considered"] == 0
    assert len(payload["candidates"]) == 3
    assert payload["candidates"][0]["id"] == "sunway-resort"
    assert payload["candidates"][0]["match_confidence"] >= 0.9


def test_google_cloud_vision_evidence_ranks_hotel_candidates() -> None:
    response = _post_cloud_vision_image(["SUNWAY RESORT", "Bandar Sunway"])

    assert response.status_code == 200
    payload = response.json()
    assert payload["request_type"] == "camera"
    assert payload["place_source"] == "not_used"
    assert payload["place_candidates_considered"] == 0
    assert payload["recognition_source"] == "google_cloud_vision"
    assert "SUNWAY RESORT" in payload["detected_clues"]
    assert len(payload["candidates"]) == 1  # Do not pad with unrelated hotels.
    assert payload["candidates"][0]["id"] == "sunway-resort"


def test_ambiguous_known_ocr_returns_candidates_for_user_confirmation() -> None:
    response = _post_cloud_vision_image(
        [
            "SUNWAY RESORT HOTEL",
            "HILTON KUALA LUMPUR",
            "ALOFT KUALA LUMPUR SENTRAL",
        ]
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["result_source"] == "local_catalog"
    assert {candidate["id"] for candidate in payload["candidates"]} == {
        "sunway-resort",
        "hilton-kl",
        "aloft-kl",
    }


def test_places_fallback_uses_hotel_clues_instead_of_interface_text() -> None:
    places = StubGooglePlacesAdapter()
    app.dependency_overrides[get_cloud_vision_adapter] = lambda: (
        StubCloudVisionAdapter(
            [
                "Confirm hotel",
                "Top 3 ranked candidates",
                "MANDARIN ORIENTAL HOTEL",
                "KUALA LUMPUR",
            ]
        )
    )
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        response = client.post(
            "/api/v1/search/image",
            json={
                "source": "gallery",
                "filename": "hotel-signboard.png",
                "image_base64": base64.b64encode(
                    b"\x89PNG\r\n\x1a\ncontrolled-fixture"
                ).decode("ascii"),
                "limit": 3,
            },
        )
    finally:
        app.dependency_overrides.pop(get_cloud_vision_adapter, None)
        app.dependency_overrides.pop(get_place_search_adapter, None)

    assert response.status_code == 200
    assert places.last_query is not None
    assert "MANDARIN ORIENTAL HOTEL" in places.last_query
    assert "Confirm hotel" not in places.last_query
    assert "ranked candidates" not in places.last_query


def test_hong_kong_image_does_not_return_malaysia_catalogue_results() -> None:
    places = StubHongKongPlacesAdapter()
    response = _post_cloud_vision_image(
        ["CORDIS"],
        web_clues=("Cordis, Hong Kong", "Mong Kok, Hong Kong"),
        matching_page_titles=("Cordis Hong Kong luxury hotel",),
        places_adapter=places,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["result_source"] == "google_places_saved"
    assert payload["detected_location"] == "Hong Kong"
    assert payload["detected_region_code"] == "HK"
    assert payload["location_evidence_source"] == "web_detection"
    assert payload["candidates"][0]["name"] == "Cordis, Hong Kong"
    assert all(
        "Malaysia" not in candidate["address"] for candidate in payload["candidates"]
    )
    assert places.last_query is not None
    assert "Hong Kong" in places.last_query
    assert places.last_context is not None
    assert places.last_context.region_code == "HK"


class ShanghaiPlacesAdapter:
    source_name = "google_places"

    def __init__(self):
        self.calls = 0

    async def search_text(self, query, limit, *, context=None):
        self.calls += 1
        assert "J Hotel" in query
        assert context.region_code == "CN"
        return [
            PlaceCandidate(
                "wrong-branch",
                "Shangri-La Hotel",
                "Kuala Lumpur, Malaysia",
                types=("hotel",),
                query_relevance=1,
            ),
            PlaceCandidate(
                "wrong-generic",
                "The Crown Borneo Hotel",
                "Kota Kinabalu, Malaysia",
                types=("hotel",),
                query_relevance=1,
            ),
            PlaceCandidate(
                "wrong-nearby",
                "Tower View Hotel",
                "Shanghai, China",
                types=("hotel",),
                query_relevance=1,
            ),
            PlaceCandidate(
                "j-hotel-shanghai",
                "J Hotel, Shanghai Tower",
                "126 Dong Tai Road, Shanghai, China",
                types=("hotel",),
                query_relevance=0.75,
            ),
        ]


def test_shanghai_screenshot_clues_reject_malaysia_and_unrelated_hotels():
    places = ShanghaiPlacesAdapter()
    kwargs = dict(
        web_clues=(
            "shanghai tower entrance",
            "Shanghai Tower",
            "J Hotel, Shanghai Tower",
            "The St. Regis on the Bund, Shanghai",
            "Hotel",
        ),
        places_adapter=places,
    )
    first = _post_cloud_vision_image(["JHHOLE"], **kwargs)
    assert first.status_code == 200
    payload = first.json()
    assert payload["detected_region_code"] == "CN"
    assert [item["name"] for item in payload["candidates"]] == [
        "J Hotel, Shanghai Tower"
    ]
    second = _post_cloud_vision_image(["JHHOLE"], **kwargs)
    assert second.status_code == 200
    assert second.json()["candidates"] == payload["candidates"]
    assert places.calls == 1


def test_shanghai_clues_do_not_fall_back_to_local_when_places_unavailable():
    response = _post_cloud_vision_image(
        ["JHHOLE"], web_clues=("J Hotel, Shanghai Tower", "Shanghai Tower", "Hotel")
    )
    assert response.status_code == 422


def test_generic_the_and_hotel_words_are_not_identity_evidence():
    response = _post_cloud_vision_image(["THE HOTEL"])
    assert response.status_code == 422


def test_build_place_query_skips_generic_category_and_listicle_noise():
    from app.api.v1.router import _build_place_query
    from app.services.image_location import detect_image_location

    lakehouse_ev = VisionEvidence(
        web_clues=("lakehouse cameron highlands", "The Lakehouse Cameron Highlands", "Hotel", "Resort", "Tripadvisor"),
    )
    lakehouse_q = _build_place_query(lakehouse_ev, detect_image_location(lakehouse_ev))
    assert "lakehouse" in lakehouse_q.casefold()
    assert lakehouse_q.strip().casefold() != "hotel"

    first_world_ev = VisionEvidence(
        text_clues=("First World Hotel",),
        web_clues=("commercial building", "Commercial property", "Building", "Real Estate", "Office"),
        matching_page_titles=("HOW TO DESIGN A COMMERCIAL BUILDING. - YouTube", "84 Commercial building ideas - Pinterest"),
    )
    first_world_q = _build_place_query(first_world_ev, detect_image_location(first_world_ev))
    assert "first world hotel" in first_world_q.casefold()
    assert "commercial" not in first_world_q.casefold()

    ferns_ev = VisionEvidence(
        web_clues=("cameron highland hotel", "Hotel De'la Ferns Cameron Highlands", "Hotel"),
        matching_page_titles=(
            "THE 10 BEST Hotels in Cameron Highlands 2026 (from RM 58)",
            "The Best Hotel in Cameron Highlands Malaysia - YouTube",
        ),
    )
    ferns_q = _build_place_query(ferns_ev, detect_image_location(ferns_ev))
    assert "ferns" in ferns_q.casefold()
    assert "youtube" not in ferns_q.casefold()


def test_multi_word_brand_signboard_surfaces_branches_with_honest_cap():
    class GrandHyattPlaces:
        source_name = "google_places"

        async def search_text(self, query, limit, *, context=None):
            assert "grand hyatt" in query.casefold()
            return [
                PlaceCandidate(
                    "gh-kl-test",
                    "Grand Hyatt Kuala Lumpur",
                    "12 Jalan Pinang, Kuala Lumpur, Malaysia",
                    rating=4.7,
                    types=("hotel",),
                    query_relevance=1.0,
                ),
            ]

    response = _post_cloud_vision_image(
        ["GRAND HYATT"],
        logo_clues=("Hyatt",),
        web_clues=("commercial building", "Commercial property", "Building"),
        places_adapter=GrandHyattPlaces(),
    )
    assert response.status_code == 200
    cand = response.json()["candidates"][0]
    assert cand["name"] == "Grand Hyatt Kuala Lumpur"
    assert 0.58 <= cand["match_confidence"] <= 0.78

    # Single generic chain word alone must still be rejected.
    single = _post_cloud_vision_image(["HILTON"])
    assert single.status_code == 422


def test_hotel_photo_tries_next_verified_photo_if_first_resolution_fails(tmp_path):
    import shutil
    from app.core.config import get_settings
    from app.services.catalog import HotelCatalog
    from app.services.places import PlacePhoto, ResolvedPlacePhoto

    class MultiPhotoPlaces:
        source_name = "google_places"

        def __init__(self):
            self.resolved_names = []

        async def get_photos(self, place_id, *, limit=4):
            return [
                PlacePhoto(f"places/{place_id}/photos/broken-1"),
                PlacePhoto(f"places/{place_id}/photos/working-2"),
            ]

        async def get_photo(self, place_id):
            return PlacePhoto(f"places/{place_id}/photos/broken-1")

        async def resolve_photo(self, photo, *, max_width):
            self.resolved_names.append(photo.name)
            if photo.name.endswith("broken-1"):
                return None
            return ResolvedPlacePhoto(photo_uri="https://lh3.googleusercontent.com/working-2.jpg")

    copy_db = tmp_path / "herewego.db"
    shutil.copy2(get_settings().database_path, copy_db)
    catalog = HotelCatalog(copy_db)
    catalog.remember_place_id("sunway-resort", "test-multi-photo-place")
    places = MultiPhotoPlaces()
    app.dependency_overrides[get_catalog] = lambda: catalog
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        res = client.get("/api/v1/hotel-photos/sunway-resort")
    finally:
        app.dependency_overrides.pop(get_catalog, None)
        app.dependency_overrides.pop(get_place_search_adapter, None)
    assert res.status_code == 200
    assert res.json()["image_url"] == "https://lh3.googleusercontent.com/working-2.jpg"
    assert len(places.resolved_names) == 2


def test_photo_lookup_uses_exact_stored_place_id():
    catalog = app.dependency_overrides[get_catalog]()
    catalog.save_place_search(
        "J Hotel test",
        [
            PlaceCandidate(
                "j-hotel-shanghai",
                "J Hotel, Shanghai Tower",
                "Shanghai, China",
                types=("hotel",),
            )
        ],
        source_name="google_places",
    )
    hotel = catalog.find_by_place_id("j-hotel-shanghai")

    class ExactPhotoAdapter(StubGooglePhotoAdapter):
        async def get_photo(self, place_id):
            assert place_id == "j-hotel-shanghai"
            return PlacePhoto("places/j-hotel-shanghai/photos/fresh")

        async def search_text(self, *args, **kwargs):
            raise AssertionError("Known place IDs must not run another name search")

    app.dependency_overrides[get_place_search_adapter] = lambda: ExactPhotoAdapter()
    try:
        response = client.get(f"/api/v1/hotel-photos/{hotel.id}")
        assert response.status_code == 200
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)


def test_local_osm_hotel_can_load_a_verified_google_photo():
    catalog = app.dependency_overrides[get_catalog]()
    hotel = next(item for item in catalog.hotels if item.id.startswith("osm-"))

    class LocalPhotoAdapter(StubGooglePhotoAdapter):
        async def search_text(self, query, limit, *, context=None):
            return [
                PlaceCandidate(
                    "verified-local",
                    hotel.name,
                    hotel.address,
                    photo=PlacePhoto("places/verified-local/photos/fresh"),
                )
            ]

    app.dependency_overrides[get_place_search_adapter] = lambda: LocalPhotoAdapter()
    try:
        assert client.get(f"/api/v1/hotel-photos/{hotel.id}").status_code == 200
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)


@pytest.fixture
def local_review_lookup(monkeypatch, tmp_path):
    catalog = app.dependency_overrides[get_catalog]()
    hotel = next(item for item in catalog.hotels if item.id.startswith("osm-"))
    assert catalog.place_id_for(hotel.id) is None

    settings = Settings(
        _env_file=None,
        o2_bundle=tmp_path,
        google_hotel_place_ids={},
        google_places_timeout_seconds=0.05,
    )
    places = StubGooglePlacesAdapter()
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
    monkeypatch.setitem(app.dependency_overrides, get_place_search_adapter, lambda: places)
    places.search_text = AsyncMock()
    places.get_details = AsyncMock()
    return catalog, hotel, places


def test_review_insights_resolves_and_reuses_local_google_place_id(
    local_review_lookup, monkeypatch
):
    catalog, hotel, places = local_review_lookup
    place_id = "verified-review-place"
    places.search_text.return_value = [PlaceCandidate(place_id, hotel.name, hotel.address)]
    quote = "The room was spotless."
    places.get_details.return_value = PlaceDetails(
        place_id=place_id,
        name=hotel.name,
        address=hotel.address,
        reviews=[
            PlaceReview(
                id="source-review-1",
                original_text=quote,
                original_language_code="en",
                author=ReviewAuthor(display_name="Lee"),
            )
        ],
    )

    def predict(texts, **kwargs):
        assert texts == [quote]
        return [{"label": "cleanliness/positive"}]

    monkeypatch.setattr(review_service, "classifier", lambda _: predict)

    url = f"/api/v1/hotels/{hotel.id}/review-insights"
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "status": "ready",
        "groups": [
            {
                "aspect": "cleanliness",
                "polarity": "positive",
                "count": 1,
                "evidence": [
                    {"review_id": "source-review-1", "quote": quote, "author": "Lee"}
                ],
            }
        ],
    }
    assert catalog.place_id_for(hotel.id) == place_id
    places.get_details.assert_awaited_once_with(place_id)
    assert client.get(url).json() == response.json()
    places.search_text.assert_awaited_once()
    assert places.search_text.await_args.args == (f"{hotel.name}, {hotel.address}", 3)
    context = places.search_text.await_args.kwargs["context"]
    assert (context.latitude, context.longitude) == catalog.coordinates_for(hotel.id)


@pytest.mark.parametrize("outcome", ["no_match", "ambiguous", "timeout"])
def test_review_insights_skips_unresolved_local_hotel(local_review_lookup, outcome):
    catalog, hotel, places = local_review_lookup
    if outcome == "timeout":

        async def slow_search(*args, **kwargs):
            await asyncio.sleep(10)
            pytest.fail("Place ID lookup should have been cancelled by the timeout")

        places.search_text.side_effect = slow_search
    elif outcome == "ambiguous":
        places.search_text.return_value = [
            PlaceCandidate(place_id, hotel.name, hotel.address)
            for place_id in ("branch-a", "branch-b")
        ]
    else:
        places.search_text.return_value = []

    response = client.get(f"/api/v1/hotels/{hotel.id}/review-insights")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"status": "source_unavailable", "groups": []}
    assert catalog.place_id_for(hotel.id) is None
    places.search_text.assert_awaited_once()
    places.get_details.assert_not_awaited()


def test_photo_missing_from_search_is_retrieved_from_exact_place_details():
    catalog = app.dependency_overrides[get_catalog]()
    hotel = catalog.find("sunway-resort")

    class DetailsPhotoAdapter(StubGooglePhotoAdapter):
        async def search_text(self, query, limit, *, context=None):
            return [PlaceCandidate("exact-sunway", hotel.name, hotel.address)]

        async def get_photo(self, place_id):
            assert place_id == "exact-sunway"
            return PlacePhoto("places/exact-sunway/photos/fresh")

    app.dependency_overrides[get_place_search_adapter] = lambda: DetailsPhotoAdapter()
    try:
        assert client.get("/api/v1/hotel-photos/sunway-resort").status_code == 200
        assert catalog.place_id_for(hotel.id) == "exact-sunway"
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)


def test_same_named_foreign_hotel_is_not_merged_into_a_local_record():
    catalog = app.dependency_overrides[get_catalog]()
    local = next(item for item in catalog.hotels if item.id.startswith("osm-"))
    catalog.save_place_search("foreign exact-name test", [
        PlaceCandidate("foreign-same-name", local.name, "126 Dong Tai Road, Shanghai, China",
                       types=("hotel",))
    ], source_name="google_places")
    foreign = catalog.find_by_place_id("foreign-same-name")
    assert foreign is not None
    assert foreign.id != local.id
    assert foreign.address.endswith("Shanghai, China")


def test_missing_photo_does_not_use_another_branch_photo():
    from app.api.v1.router import _best_photo_candidate
    from app.schemas import HotelRecord

    hotel = HotelRecord(
        id="correct",
        name="Example Hotel",
        address="Shanghai, China",
        rating=0,
        tags=[],
        search_aliases=[],
    )
    correct = PlaceCandidate("correct", "Example Hotel", "Shanghai, China")
    wrong = PlaceCandidate(
        "wrong",
        "Example Hotel",
        "Kuala Lumpur, Malaysia",
        photo=PlacePhoto("places/wrong/photos/image"),
    )
    assert _best_photo_candidate(hotel, [wrong, correct]) == correct


def test_photo_lookup_accepts_google_name_variation_at_same_address():
    from app.api.v1.router import _best_photo_candidate
    from app.schemas import HotelRecord

    hotel = HotelRecord(id="local", name="Shangri-La Hotel",
                        address="11, Jalan Sultan Ismail, 50250, Kuala Lumpur", rating=0)
    google = PlaceCandidate("google", "Shangri-La Kuala Lumpur",
                            "11, Jln Sultan Ismail, Kuala Lumpur, 50250 Kuala Lumpur, Wilayah Persekutuan Kuala Lumpur",
                            latitude=3.154, longitude=101.706)
    assert _best_photo_candidate(hotel, [google]) == google
    assert _best_photo_candidate(hotel, [google], coordinates=(5.2, 100.0)) is None


def test_hotel_identity_overrides_a_conflicting_unknown_landmark() -> None:
    places = StubConflictingLandmarkPlacesAdapter()
    response = _post_cloud_vision_image(
        ["Shangri-La", "香格里拉"],
        landmark_clues=(
            "Harpa Concert Hall And Conference Centre",
            "The National Gallery Of Iceland",
        ),
        logo_clues=("Shangri-La",),
        web_clues=(
            "Shangri-La Hotels and Resorts",
            "hong kong shangri la",
        ),
        matching_page_titles=("Kowloon Shangri-La, Hong Kong | Official Site",),
        landmark_locations=(
            VisionLandmarkLocation(
                description="Harpa Concert Hall And Conference Centre",
                latitude=64.1500,
                longitude=-21.9326,
            ),
        ),
        places_adapter=places,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_location"] == "Hong Kong"
    assert payload["detected_region_code"] == "HK"
    assert payload["location_evidence_source"] == (
        "web_detection_over_landmark_conflict"
    )
    assert places.requested_limit == 12
    assert places.last_query is not None
    assert "shangri" in places.last_query.casefold()
    assert "hong kong" in places.last_query.casefold()
    assert "harpa" not in places.last_query.casefold()
    assert places.last_context is not None
    assert places.last_context.region_code == "HK"
    assert places.last_context.latitude is None
    candidate_names = [candidate["name"] for candidate in payload["candidates"]]
    assert candidate_names[0] == "Kowloon Shangri-La, Hong Kong"
    assert all("Reykjavik" not in name for name in candidate_names)


def test_each_curated_hotel_signboard_name_resolves_to_itself() -> None:
    expected_matches = {
        "ALOFT KUALA LUMPUR SENTRAL": "aloft-kl",
        "GRAND HYATT KUALA LUMPUR": "grand-hyatt-kl",
        "HILTON KUALA LUMPUR": "hilton-kl",
        "SUNWAY RESORT HOTEL": "sunway-resort",
        "TRADERS HOTEL KUALA LUMPUR": "traders-kl",
    }

    for detected_name, expected_id in expected_matches.items():
        response = _post_cloud_vision_image([detected_name])

        assert response.status_code == 200, detected_name
        assert response.json()["candidates"][0]["id"] == expected_id


def test_split_and_slightly_misread_hotel_name_still_matches() -> None:
    response = _post_cloud_vision_image(["GRANO", "HYATT", "KUALA LUMPUR"])

    assert response.status_code == 200
    assert response.json()["candidates"][0]["id"] == "grand-hyatt-kl"


def test_image_search_rejects_invalid_image_payloads() -> None:
    invalid_base64_response = client.post(
        "/api/v1/search/image",
        json={
            "source": "gallery",
            "filename": "hotel.png",
            "image_base64": "not-base64",
        },
    )
    invalid_file_response = client.post(
        "/api/v1/search/image",
        json={
            "source": "gallery",
            "filename": "hotel.gif",
            "image_base64": base64.b64encode(b"GIF89a").decode("ascii"),
        },
    )

    assert invalid_base64_response.status_code == 400
    assert invalid_file_response.status_code == 400


def test_cloud_vision_evidence_does_not_invent_an_out_of_catalogue_match() -> None:
    response = _post_cloud_vision_image(["Marriott Hotel"])

    assert response.status_code == 422
    assert "does not clearly identify" in response.json()["detail"]


def test_location_only_or_non_hotel_landmark_text_is_not_a_hotel_match() -> None:
    location_response = _post_cloud_vision_image(["KL SENTRAL", "JALAN STESEN SENTRAL"])
    landmark_response = _post_cloud_vision_image(["SUNWAY PYRAMID", "SHOPPING MALL"])

    assert location_response.status_code == 422
    assert landmark_response.status_code == 422


def test_visual_candidate_contract_rejects_device_paths() -> None:
    response = client.post(
        "/api/v1/candidates",
        json={
            "source": "gallery",
            "image_reference": "/private/user/photos/hotel.jpg",
        },
    )

    assert response.status_code == 422


def test_undated_offer_route_cannot_expose_stored_sample_prices() -> None:
    response = client.get("/api/v1/provider-offers/sunway-resort")

    assert response.status_code == 410
    assert "Live offers require stay dates" in response.json()["detail"]


def test_unknown_hotel_offer_request_returns_not_found() -> None:
    response = client.get("/api/v1/provider-offers/not-a-hotel")

    assert response.status_code == 404
