from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from app.main import app


def body():
    start = date.today() + timedelta(days=2)
    return {
        "provider": "Agoda",
        "hotel_id": "sunway-resort",
        "hotel_name": "Sunway Resort Hotel",
        "checkin": str(start),
        "checkout": str(start + timedelta(days=2)),
        "adults": 3,
        "rooms": 1,
    }


def test_known_property_route_returns_current_stay_without_credentials():
    response = TestClient(app).post("/api/v1/provider-links/resolve", json=body())
    assert response.status_code == 200
    url = urlsplit(response.json()["url"])
    assert url.hostname == "www.agoda.com"
    assert "/sunway-resort-hotel-spa/hotel/" in url.path
    assert parse_qs(url.query)["adults"] == ["3"]
    assert parse_qs(url.query)["los"] == ["2"]
    assert response.headers["cache-control"] == "no-store"


def test_unknown_hotel_does_not_invent_a_property_url():
    response = TestClient(app).post(
        "/api/v1/provider-links/resolve", json=body() | {"hotel_id": "missing"}
    )
    assert response.status_code == 200 and response.json()["url"] is None


def test_provider_and_stay_are_validated_before_lookup():
    client = TestClient(app)
    for change in (
        {"provider": "evil.test"},
        {"provider": "Trivago"},
        {"adults": 0},
        {"rooms": 4},
        {"checkin": "2000-01-01"},
    ):
        assert (
            client.post(
                "/api/v1/provider-links/resolve", json=body() | change
            ).status_code
            == 422
        )
