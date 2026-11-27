import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.v1.router import get_place_search_adapter
from app.main import app


BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = BACKEND_ROOT / "app" / "data" / "herewego.db"
CASES_PATH = BACKEND_ROOT / "evaluation" / "fixtures" / "malaysia_100_hotel_cases.json"


class CountingGooglePlacesAdapter:
    source_name = "google_places"

    def __init__(self) -> None:
        self.call_count = 0

    async def search_text(
        self,
        query: str,
        limit: int,
        *,
        context: object | None = None,
    ) -> list[object]:
        self.call_count += 1
        return []


def load_cases() -> list[dict[str, object]]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


def test_malaysia_fixture_has_100_unique_traceable_hotels() -> None:
    fixture = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = fixture["cases"]

    assert fixture["hotel_count"] == 100
    assert fixture["region_counts"] == {
        "Peninsular Malaysia": 70,
        "Sarawak": 15,
        "Sabah and Labuan": 15,
    }
    assert len({case["expected_hotel_id"] for case in cases}) == 100
    assert len({case["query"].casefold() for case in cases}) == 100
    assert all(
        str(case["osm_url"]).startswith("https://www.openstreetmap.org/")
        for case in cases
    )


def test_all_100_hotels_are_persisted_in_sqlite() -> None:
    expected_ids = {case["expected_hotel_id"] for case in load_cases()}
    with sqlite3.connect(DATABASE_PATH) as connection:
        stored_ids = {
            row[0]
            for row in connection.execute(
                "SELECT hotel_id FROM hotels WHERE hotel_id LIKE 'osm-%'"
            )
        }

    assert stored_ids == expected_ids


def test_all_100_hotel_queries_are_local_and_repeat_without_places_calls() -> None:
    cases = load_cases()
    places = CountingGooglePlacesAdapter()
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        with TestClient(app) as client:
            for _ in range(2):
                for case in cases:
                    response = client.post(
                        "/api/v1/search/text",
                        json={"query": case["query"], "limit": 3},
                    )
                    assert response.status_code == 200
                    payload = response.json()
                    assert payload["result_source"] == "local_catalog"
                    assert payload["candidates"][0]["id"] == case["expected_hotel_id"]
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)

    assert places.call_count == 0


def test_local_fixture_photo_attempts_verified_lookup_before_fallback() -> None:
    hotel_id = str(load_cases()[0]["expected_hotel_id"])
    places = CountingGooglePlacesAdapter()
    app.dependency_overrides[get_place_search_adapter] = lambda: places
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/v1/hotel-photos/{hotel_id}")
    finally:
        app.dependency_overrides.pop(get_place_search_adapter, None)

    assert response.status_code == 404
    assert (
        response.json()["detail"]
        == "Google Places has no verified photo for this hotel."
    )
    assert places.call_count == 1
