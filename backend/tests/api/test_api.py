import base64
import shutil
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.v1.router import (
    get_catalog,
    get_cloud_vision_adapter,
    get_place_search_adapter,
)
from app.main import app
from app.services.catalog import HotelCatalog
from app.services.places import PlaceCandidate
from app.services.vision import VisionEvidence

client = TestClient(app)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = BACKEND_ROOT / "app" / "data" / "herewego.db"


class StubCloudVisionAdapter:
    source_name = "google_cloud_vision"

    def __init__(self, clues: list[str]):
        self._clues = clues

    async def analyze(self, image_bytes: bytes) -> VisionEvidence:
        assert image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        return VisionEvidence(text_clues=tuple(self._clues))


class StubGooglePlacesAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.call_count = 0

    async def search_text(self, query: str, limit: int) -> list[PlaceCandidate]:
        self.call_count += 1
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

    async def search_text(self, query: str, limit: int) -> list[PlaceCandidate]:
        return []


def _post_cloud_vision_image(clues: list[str]):
    app.dependency_overrides[get_cloud_vision_adapter] = lambda: (
        StubCloudVisionAdapter(clues)
    )
    app.dependency_overrides[get_place_search_adapter] = lambda: (
        NoResultsPlaceAdapter()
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
    assert response.headers["access-control-allow-origin"] == (
        "http://localhost:54321"
    )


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
    assert payload["ranking_version"] == "week3-rapidfuzz-places-v3"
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
    assert first_payload["candidates"][0]["name"] == (
        "Mandarin Oriental, Kuala Lumpur"
    )

    assert second_response.status_code == 200
    assert second_response.json()["result_source"] == "place_cache"
    assert second_response.json()["candidates"][0]["id"] == (
        first_payload["candidates"][0]["id"]
    )
    assert places.call_count == 1

    reopened_catalog = HotelCatalog(database_path)
    assert reopened_catalog.cached_search(
        "Mandarin Oriental Kuala Lumpur",
        3,
    )[0].hotel.name == "Mandarin Oriental, Kuala Lumpur"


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
    assert len(payload["candidates"]) == 3
    assert payload["candidates"][0]["id"] == "sunway-resort"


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
    response = _post_cloud_vision_image(
        ["GRANO", "HYATT", "KUALA LUMPUR"]
    )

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
    location_response = _post_cloud_vision_image(
        ["KL SENTRAL", "JALAN STESEN SENTRAL"]
    )
    landmark_response = _post_cloud_vision_image(
        ["SUNWAY PYRAMID", "SHOPPING MALL"]
    )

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


def test_provider_offer_contract_is_mock_and_traceable() -> None:
    response = client.get("/api/v1/provider-offers/sunway-resort")

    assert response.status_code == 200
    offers = response.json()
    assert len(offers) == 3
    assert all(offer["is_mock"] for offer in offers)
    assert all(offer["currency"] == "MYR" for offer in offers)
    assert all(offer["retrieved_at"] for offer in offers)


def test_unknown_hotel_offer_request_returns_not_found() -> None:
    response = client.get("/api/v1/provider-offers/not-a-hotel")

    assert response.status_code == 404
