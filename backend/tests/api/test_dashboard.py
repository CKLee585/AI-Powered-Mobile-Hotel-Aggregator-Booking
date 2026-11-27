import shutil
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.router import get_catalog
from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.hotel import ProviderOffer
from app.services.catalog import HotelCatalog
from app.services.dashboard import normalize_price
from app.services.places import PlaceCandidate, GooglePlacesAdapter
from app.services.provider_offers import OfferSearch, ProviderResult
from app.services.booking_links import resolve_stay_dates


@pytest.fixture
def dashboard_setup(monkeypatch, tmp_path):
    cfg = Settings(
        _env_file=None,
        places_mode="google",
        google_places_api_key="test-secret",
        booking_token=None,
        agoda_key=None,
        trip_user_key=None,
    )
    db = tmp_path / "catalog.db"
    shutil.copyfile(cfg.database_path, db)
    catalog = HotelCatalog(db)
    monkeypatch.setitem(app.dependency_overrides, get_catalog, lambda: catalog)
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: cfg)
    factory = httpx.AsyncClient

    def connect(handler):
        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            lambda **kw: factory(transport=httpx.MockTransport(handler), **kw),
        )

    return cfg, catalog, connect


def google_details():
    return {
        "id": "ChIJ_test",
        "displayName": {"text": "Example Hotel"},
        "formattedAddress": "1 Example Road, Hong Kong",
        "rating": 4.4,
        "location": {"latitude": 22.3, "longitude": 114.2},
        "userRatingCount": 1250,
        "googleMapsUri": "https://maps.google.com/?cid=123",
        "attributions": [
            {"provider": "Example attribution", "providerUri": "https://example.com"}
        ],
        "reviews": [
            {
                "name": "places/ChIJ_test/reviews/one",
                "text": {"text": "Clean room", "languageCode": "en"},
                "originalText": {"text": "Clean room", "languageCode": "en"},
                "rating": 5,
                "publishTime": "2026-01-01T12:00:00Z",
                "authorAttribution": {
                    "displayName": "Guest",
                    "uri": "https://maps.google.com/contrib/123",
                },
                "googleMapsUri": "https://maps.google.com/review/123",
            }
        ],
    }


def test_dashboard_live_places_and_three_independent_normalized_prices(dashboard_setup):
    cfg, _, connect = dashboard_setup
    cfg.booking_token = Settings(_env_file=None, booking_token="dummy").booking_token
    cfg.booking_affiliate_id = "12"
    cfg.agoda_key = Settings(_env_file=None, agoda_key="dummy").agoda_key
    cfg.agoda_site_id, cfg.agoda_endpoint = "34", "https://partner.agoda.com/test"
    cfg.trip_aid, cfg.trip_sid = 56, 0
    cfg.trip_icode = Settings(_env_file=None, trip_icode="dummy").trip_icode
    cfg.trip_user_key = Settings(_env_file=None, trip_user_key="dummy").trip_user_key
    cfg.provider_hotel_ids = {"ChIJ_test": {"booking": 1, "agoda": 2, "trip": 3}}
    seen = set()

    def handler(request):
        seen.add(request.url.host)
        if request.url.host == "places.googleapis.com":
            assert request.url.path == "/v1/places/ChIJ_test"
            assert (
                request.headers["X-Goog-FieldMask"]
                == GooglePlacesAdapter.details_field_mask
            )
            assert request.headers["X-Goog-Api-Key"] == "test-secret"
            return httpx.Response(200, json=google_details())
        if request.url.host == "demandapi.booking.com":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": 1,
                            "price": {"display": {"booker_currency": 1000}},
                            "currency": {"booker": "MYR"},
                            "url": "https://www.booking.com/hotel/test",
                        }
                    ]
                },
            )
        if request.url.host == "partner.agoda.com":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "hotelId": 2,
                            "dailyRate": 300,
                            "currency": "MYR",
                            "landingURL": "https://www.agoda.com/hotel/test",
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "ResponseStatus": {"Ack": "Success"},
                "DataResponse": {
                    "Hotel": [
                        {
                            "HotelID": 3,
                            "Hotel_Availability": "Available",
                            "SubRoom": [
                                {
                                    "RoomRates": {
                                        "Price": 350,
                                        "BasePrice": 300,
                                        "TaxFee": 50,
                                        "Currency": "MYR",
                                    },
                                    "BookURL": "https://www.trip.com/hotels/test",
                                }
                            ],
                        }
                    ]
                },
            },
        )

    connect(handler)
    start, _ = resolve_stay_dates()
    response = TestClient(app).get(
        "/api/v1/hotels/ChIJ_test/dashboard",
        params={"checkin": str(start), "checkout": str(start + timedelta(days=3))},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "ok" and response.headers["Cache-Control"] == "no-store"
    assert (
        data["hotel"]["latitude"] == 22.3 and data["hotel"]["source"] == "google_places"
    )
    assert data["hotel"]["user_rating_count"] == 1250
    assert data["reviews"]["returned_count"] == 1
    assert data["reviews"]["items"][0]["author"]["display_name"] == "Guest"
    booking, agoda, trip = [r["price"] for r in data["providers"]]
    assert booking["nightly_all_rooms"] == 333.33
    assert (
        booking["displayed_stay_amount"] == 1000
    )  # Never round 333.33 * 3 back to 999.99.
    assert booking["total_including_taxes"] is None
    assert (
        agoda["displayed_stay_amount"] == 900 and agoda["tax_inclusion"] == "excluded"
    )
    assert agoda["total_including_taxes"] is None
    assert trip["total_including_taxes"] == 1050
    assert len(seen) == 4 and "test-secret" not in response.text


def test_no_partner_access_returns_links_without_invented_prices(dashboard_setup):
    _, _, connect = dashboard_setup
    connect(lambda _: httpx.Response(200, json=google_details()))
    data = TestClient(app).get("/api/v1/hotels/ChIJ_test/dashboard").json()
    assert data["status"] == "partial"
    assert all(
        r["price"] is None and r["redirect_url"].startswith("https://www.")
        for r in data["providers"]
    )
    assert all(r["status"] == "not_configured" for r in data["providers"])


def test_dashboard_serpapi_quotes_and_cache_keep_original_provenance(
    dashboard_setup, tmp_path
):
    cfg, _, connect = dashboard_setup
    cfg.hotel_rates_source = "serpapi"
    cfg.database_path = tmp_path / "rate-cache.db"
    cfg.serpapi_api_key = Settings(
        _env_file=None, serpapi_api_key="test-only-key"
    ).serpapi_api_key
    start, end = resolve_stay_dates()
    calls = []
    retrieved = datetime.now(timezone.utc).isoformat()

    def handler(request):
        if request.url.host == "places.googleapis.com":
            return httpx.Response(200, json=google_details())
        assert request.url.host == "serpapi.com"
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "search_metadata": {
                    "status": "Success",
                    "created_at": retrieved,
                    "id": "test-source",
                },
                "search_parameters": {
                    "engine": "google_hotels",
                    "currency": "MYR",
                    "adults": 2,
                    "check_in_date": str(start),
                    "check_out_date": str(end),
                },
                "type": "hotel",
                "name": "Example Hotel",
                "address": "1 Example Road, Hong Kong",
                "gps_coordinates": {"latitude": 22.3, "longitude": 114.2},
                "prices": [
                    {
                        "source": "Agoda",
                        "link": "https://www.agoda.com/hotel/test",
                        "total_rate": {
                            "extracted_before_taxes_fees": 300,
                            "extracted_after_taxes_fees": 330,
                        },
                        "discount_remarks": ["Member rate"],
                    }
                ],
            },
        )

    connect(handler)
    client = TestClient(app)
    params = {"checkin": str(start), "checkout": str(end)}
    first = client.get("/api/v1/hotels/ChIJ_test/dashboard", params=params)
    second = client.get("/api/v1/hotels/ChIJ_test/dashboard", params=params)
    assert first.status_code == second.status_code == 200
    original = first.json()["providers"][1]["price"]
    cached = second.json()["providers"][1]["price"]
    assert original["source"] == "live" and cached["source"] == "cached"
    assert cached["data_source"] == "google_hotels_serpapi"
    assert original["retrieved_at"] == cached["retrieved_at"]
    assert cached["total_including_taxes"] == 330
    assert cached["price_breakdown"]["taxes_and_fees"] == 30
    assert cached["conditions"] == ["Member rate"]
    assert len(calls) == 1 and "test-only-key" not in second.text


@pytest.mark.parametrize("failure", ["timeout", "unauthorized", "malformed", "missing"])
def test_places_failure_preserves_known_identity_but_never_fakes_live_reviews(
    dashboard_setup, failure
):
    _, catalog, connect = dashboard_setup
    catalog.save_place_search(
        "Example",
        [
            PlaceCandidate(
                "ChIJ_test", "Example Hotel", "1 Example Road", 4.4, ("hotel",)
            )
        ],
        source_name="google_places",
    )

    def fail(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("secret upstream message", request=request)
        return httpx.Response(
            {"unauthorized": 401, "missing": 404, "malformed": 200}[failure], json=[]
        )

    connect(fail)
    response = TestClient(app).get("/api/v1/hotels/ChIJ_test/dashboard")
    data = response.json()
    assert response.status_code == 200 and data["status"] == "partial"
    assert data["hotel"]["source"] == "local_catalog"
    assert data["hotel"]["retrieved_at"] is None and data["hotel"]["latitude"] is None
    assert data["reviews"]["status"] == "unavailable" and data["reviews"]["items"] == []
    assert "secret upstream message" not in response.text


def test_unknown_place_and_failed_api_returns_structured_unavailable(dashboard_setup):
    _, _, connect = dashboard_setup
    connect(lambda _: httpx.Response(503))
    response = TestClient(app).get("/api/v1/hotels/unknown/dashboard")
    data = response.json()
    assert data["status"] == "unavailable" and data["hotel"] is None
    assert len(data["providers"]) == 3
    assert all(
        r["redirect_url"] is None and r["price"] is None for r in data["providers"]
    )


@pytest.mark.parametrize(
    "params",
    [{"adults": 0}, {"rooms": 3}, {"checkin": "2000-01-01"}, {"checkin": "2026-99-01"}],
)
def test_dashboard_rejects_invalid_stay_before_api_calls(dashboard_setup, params):
    _, _, connect = dashboard_setup
    connect(lambda _: pytest.fail("Invalid request must not call Google or providers"))
    assert (
        TestClient(app)
        .get("/api/v1/hotels/ChIJ_test/dashboard", params=params)
        .status_code
        == 422
    )


def test_money_normalization_does_not_multiply_an_unverified_multiroom_quote():
    start, end = resolve_stay_dates()
    stay = OfferSearch(checkin=start, checkout=end, adults=4, rooms=2)
    offer = ProviderOffer(
        id="1",
        hotel_id="h",
        provider="Booking.com",
        price_per_night=1000,
        displayed_stay_amount=1000,
        currency="MYR",
        fee_note="Unknown taxes",
        retrieved_at=datetime.now(timezone.utc),
        external_url="https://www.booking.com/hotel/test",
        is_mock=False,
        price_basis="all_rooms_per_night",
    )
    row = ProviderResult(
        provider="Booking.com",
        status="match",
        detail="Rate",
        offer=offer,
        rate_source="live",
    )
    price = normalize_price(row, stay)
    assert price.nightly_all_rooms == 1000 and price.nightly_per_room == 500
    row.offer.price_basis = "per_room_per_night"
    assert normalize_price(row, stay) is None
