"""Direct price searches resolve new hotels without guessing among branches."""

import importlib
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import Settings, get_settings
from app.schemas.dashboard import PlaceDetails
from app.services.catalog import HotelCatalog
from app.services.places import PlaceCandidate, PlaceSearchError
from app.services.provider_offers import ProviderResult

routes = importlib.import_module("app.api.v1.router")


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    path = tmp_path / "hotels.db"
    shutil.copy2(Path(__file__).resolve().parents[2] / "app/data/herewego.db", path)
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM place_search_cache")
        db.execute("DELETE FROM discovered_hotels")
    catalog = HotelCatalog(path)
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM hotel_place_ids")
    monkeypatch.setitem(app.dependency_overrides, routes.get_catalog, lambda: catalog)
    return catalog


def request():
    start = date.today() + timedelta(days=2)
    return {
        "query": "New Identity Test Hotel",
        "checkin": str(start),
        "checkout": str(start + timedelta(days=1)),
    }


class Places:
    source_name = "google_places"

    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    async def search_text(self, query, limit):
        self.calls += 1
        if isinstance(self.rows, Exception):
            raise self.rows
        return self.rows


def candidate(place_id):
    return PlaceCandidate(
        place_id=place_id,
        name="New Identity Test Hotel",
        formatted_address="123 Test Street, Kuala Lumpur, Malaysia",
        types=("lodging",),
        latitude=3.15,
        longitude=101.7,
    )


def test_new_unique_hotel_is_resolved_saved_and_sent_to_live_price_pipeline(
    catalog, monkeypatch
):
    places = Places([candidate("new-place")])
    monkeypatch.setitem(
        app.dependency_overrides, routes.get_place_search_adapter, lambda: places
    )
    looked_up = []

    async def offers(hotel, stay, settings, catalog, places):
        looked_up.append(hotel.id)
        return [
            ProviderResult(
                provider="Agoda", status="no_match", detail="No quote for test stay."
            )
        ]

    monkeypatch.setattr(routes, "_offers_for_hotel", offers)
    client = TestClient(app)
    first = client.post("/api/v1/provider-search", json=request())
    assert first.status_code == 200
    hotel = catalog.find_by_place_id("new-place")
    assert hotel and first.json()["hotel_id"] == hotel.id
    assert first.json()["hotel_name"] == "New Identity Test Hotel"
    client.post("/api/v1/provider-search", json=request())
    assert places.calls == 1 and looked_up == [hotel.id, hotel.id]


@pytest.mark.parametrize("rows", [[candidate("branch-a"), candidate("branch-b")], []])
def test_ambiguous_or_missing_hotel_never_receives_another_propertys_prices(
    catalog, monkeypatch, rows
):
    monkeypatch.setitem(
        app.dependency_overrides, routes.get_place_search_adapter, lambda: Places(rows)
    )

    async def unexpected(*args):
        pytest.fail("Do not query prices without a unique hotel identity")

    monkeypatch.setattr(routes, "_offers_for_hotel", unexpected)
    result = TestClient(app).post("/api/v1/provider-search", json=request()).json()
    assert result["hotel_id"] is None
    assert all(
        row["offer"] is None and row["listing_url"] for row in result["providers"]
    )


def test_identity_service_failure_keeps_provider_links_and_explanation(
    catalog, monkeypatch
):
    monkeypatch.setitem(
        app.dependency_overrides,
        routes.get_place_search_adapter,
        lambda: Places(PlaceSearchError("Unavailable")),
    )
    result = TestClient(app).post("/api/v1/provider-search", json=request())
    assert result.status_code == 200
    assert all(
        row["status"] == "error" and row["listing_url"]
        for row in result.json()["providers"]
    )


@pytest.mark.parametrize("closed", [False, True])
def test_confirmed_catalogue_hotel_uses_current_identity_independently_of_photos(
    catalog, monkeypatch, tmp_path, closed
):
    hotel = catalog.find("sunway-resort")
    coordinates = catalog.coordinates_for(hotel.id)
    cfg = Settings(_env_file=None, database_path=tmp_path / "hotels.db")
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: cfg)

    class Current(Places):
        async def search_text(self, query, limit, *, context=None):
            return [
                PlaceCandidate(
                    place_id="current-property",
                    name=hotel.name,
                    formatted_address=hotel.address,
                    latitude=coordinates[0],
                    longitude=coordinates[1],
                )
            ]

        async def get_identity(self, place_id):
            return PlaceDetails(
                place_id=place_id,
                name=hotel.name + " Current Listing",
                address=hotel.address,
                latitude=coordinates[0],
                longitude=coordinates[1],
                business_status="CLOSED_PERMANENTLY" if closed else "OPERATIONAL",
            )

    places = Current([])
    monkeypatch.setitem(
        app.dependency_overrides, routes.get_place_search_adapter, lambda: places
    )
    calls = []

    async def compare(cfg, identity, stay, client):
        calls.append(identity)
        assert identity.name.endswith("Current Listing")
        assert identity.latitude == coordinates[0]
        return [
            ProviderResult(
                provider="Agoda", status="no_match", detail="No quote in this test."
            )
        ]

    monkeypatch.setattr(routes, "compare_offers", compare)
    body = request()
    body.pop("query")
    response = TestClient(app).post(
        f"/api/v1/provider-offers/{hotel.id}/search", json=body
    )
    assert response.status_code == 200
    assert catalog.place_id_for(hotel.id) == "current-property"
    assert all(
        row["resolved_hotel_name"].endswith("Current Listing")
        for row in response.json()
    )
    assert all(row["identity_notice"] for row in response.json())
    if closed:
        assert not calls and all("closed" in row["detail"] for row in response.json())
    else:
        assert len(calls) == 1
