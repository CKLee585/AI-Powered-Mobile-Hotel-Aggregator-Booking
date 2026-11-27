import asyncio
import hashlib
import json
from urllib.parse import parse_qs, urlsplit
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.services.catalog import HotelCatalog
from app.services.provider_offers import OfferSearch, compare_offers


def stay(**changes):
    tomorrow = date.today() + timedelta(days=1)
    return OfferSearch(
        checkin=tomorrow, checkout=tomorrow + timedelta(days=2), **changes
    )


def settings(**overrides):
    options = dict(
        booking_token="dummy",
        booking_affiliate_id="12",
        booking_free_wifi_facility_id=42,
        agoda_key="dummy",
        agoda_site_id="34",
        agoda_endpoint="https://partner.agoda.com/test",
        trip_aid=56,
        trip_sid=0,
        trip_icode="testcode",
        trip_user_key="testkey",
        provider_hotel_ids={"sunway-resort": {"booking": 1, "agoda": 2, "trip": 3}},
    )
    return Settings(_env_file=None, **(options | overrides))


def run_search(cfg, request, handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await compare_offers(
                cfg, HotelCatalog().find("sunway-resort"), request, client
            )

    return asyncio.run(run())


def test_three_distinct_partner_apis_filter_and_normalize_one_stay():
    def respond(request):
        body = json.loads(request.content)
        if request.url.host == "demandapi.booking.com":
            assert body["filters"] == {
                "accommodation_facilities": [42],
                "price": {"maximum": 500},
            }
            assert body["accommodations"] == [1]
            assert request.headers["Authorization"] == "Bearer dummy"
            data = {
                "data": [
                    {
                        "id": 1,
                        "price": {"display": {"booker_currency": 960}},
                        "currency": {"booker": "MYR"},
                        "url": "https://www.booking.com/hotel/test",
                    }
                ]
            }
        elif request.url.host == "partner.agoda.com":
            assert body["criteria"]["hotelId"] == [2]
            assert request.headers["Authorization"] == "34:dummy"
            data = {
                "results": [
                    {
                        "hotelId": 2,
                        "dailyRate": 300,
                        "currency": "MYR",
                        "freeWifi": False,
                        "landingURL": "https://www.agoda.com/no-wifi",
                    },
                    {
                        "hotelId": 2,
                        "dailyRate": 450,
                        "currency": "MYR",
                        "freeWifi": True,
                        "landingURL": "https://www.agoda.com/with-wifi",
                    },
                ]
            }
        else:
            assert request.url.host == "openservice.ctrip.com" and body["HotelIDs"] == [
                3
            ]
            uid = request.url.params["uuid"]
            token = hashlib.sha256(
                f"aid=56&sid=0&userkey=testkey&icode=testcode&uuid={uid}".encode()
            )
            assert request.url.params["token"] == token.hexdigest()
            data = {
                "ResponseStatus": {"Ack": "Success"},
                "DataResponse": {
                    "Hotel": [
                        {
                            "HotelID": 3,
                            "Hotel_Availability": "Available",
                            "SubRoom": [
                                {
                                    "RoomRates": {
                                        "Price": 520,
                                        "BasePrice": 500,
                                        "TaxFee": 20,
                                        "Currency": "MYR",
                                    },
                                    "Inclusions": [{"type": "FreeWifi", "Value": "1"}],
                                    "BookURL": "https://my.trip.com/hotels/redirect?room=1",
                                }
                            ],
                        }
                    ]
                },
            }
        return httpx.Response(200, json=data)

    rows = run_search(
        settings(),
        stay(filters=["free_wifi", "budget_friendly"], max_nightly_myr=500),
        respond,
    )
    assert [r.status for r in rows] == ["match", "match", "no_match"]
    assert [r.offer.price_per_night for r in rows[:2]] == [480, 450]
    assert all(not r.offer.is_mock for r in rows[:2])
    assert rows[0].rate_source == "live"
    assert rows[1].rate_source == "live"
    assert rows[2].rate_source is None


def test_trip_filters_room_smoking_and_keeps_the_matching_room_link():
    def respond(request):
        assert request.url.host == "openservice.ctrip.com"
        rooms = [
            {
                "IsSmoking": flag,
                "RoomRates": {
                    "Price": price,
                    "BasePrice": price,
                    "TaxFee": 0,
                    "Currency": "MYR",
                },
                "BookURL": f"https://my.trip.com/test?room={flag}",
            }
            for flag, price in ((2, 200), (1, 250), (0, 350))
        ]
        return httpx.Response(
            200,
            json={
                "ResponseStatus": {"Ack": "Success"},
                "DataResponse": {
                    "Hotel": [
                        {
                            "HotelID": 3,
                            "Hotel_Availability": "Available",
                            "SubRoom": rooms,
                        }
                    ]
                },
            },
        )

    rows = run_search(settings(), stay(filters=["non_smoking"]), respond)
    assert [r.status for r in rows] == ["unverified", "unverified", "match"]
    assert rows[2].offer.price_per_night == 350
    assert "room=0" in str(rows[2].offer.external_url)


def test_missing_access_unsupported_filters_and_failures_are_independent():
    def unauthorized(_):
        return httpx.Response(401)

    rows = run_search(
        settings(agoda_key=None, provider_hotel_ids={"sunway-resort": {"booking": 1}}),
        stay(),
        unauthorized,
    )
    assert [r.status for r in rows] == ["error", "not_configured", "unmapped"]
    rows = run_search(
        settings(),
        stay(filters=["quiet_rooms"]),
        lambda _: pytest.fail("unnecessary call"),
    )
    assert all(r.status == "unverified" and r.offer is None for r in rows)


def test_multiple_rooms_are_forwarded_only_to_a_supported_adapter():
    def reply(request):
        assert request.url.host == "demandapi.booking.com"
        assert json.loads(request.content)["guests"] == {
            "number_of_adults": 4,
            "number_of_rooms": 2,
        }
        return httpx.Response(200, json={"data": []})

    rows = run_search(settings(), stay(adults=4, rooms=2), reply)
    assert [r.status for r in rows] == ["no_match", "unverified", "unverified"]
    assert parse_qs(urlsplit(rows[1].listing_url).query)["rooms"] == ["2"]
    assert parse_qs(urlsplit(rows[2].listing_url).query)["crn"] == ["2"]


def test_timed_out_provider_keeps_other_results_and_safe_dated_links():
    def reply(request):
        if request.url.host == "demandapi.booking.com":
            raise httpx.ReadTimeout("private provider error", request=request)
        if request.url.host == "partner.agoda.com":
            return httpx.Response(200, json={"error": {"id": 911}})
        return httpx.Response(
            200,
            json={"ResponseStatus": {"Ack": "Success"}, "DataResponse": {"Hotel": []}},
        )

    rows = run_search(settings(), stay(), reply)
    assert [r.status for r in rows] == ["error", "no_match", "no_match"]
    assert all(
        row.listing_url and "private provider error" not in row.detail for row in rows
    )


def test_named_live_query_dispatches_to_all_three_partner_apis(monkeypatch):
    hosts = set()

    def reply(request):
        hosts.add(request.url.host)
        body = {
            "demandapi.booking.com": {"data": []},
            "partner.agoda.com": {"error": {"id": 911}},
            "openservice.ctrip.com": {
                "ResponseStatus": {"Ack": "Success"},
                "DataResponse": {"Hotel": []},
            },
        }[request.url.host]
        return httpx.Response(200, json=body)

    client_factory = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_factory(transport=httpx.MockTransport(reply), **kwargs),
    )
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings())
    body = stay(source="live").model_dump(mode="json") | {"query": "Sunway Resort"}
    response = TestClient(app).post("/api/v1/provider-search", json=body)
    assert response.status_code == 200
    assert hosts == {
        "demandapi.booking.com",
        "partner.agoda.com",
        "openservice.ctrip.com",
    }
    assert all(row["status"] == "no_match" for row in response.json()["providers"])


def test_live_route_dates_validated_and_missing_access_never_returns_samples(
    monkeypatch,
):
    monkeypatch.setitem(
        app.dependency_overrides,
        get_settings,
        lambda: Settings(_env_file=None, data_mode="mock"),
    )
    client = TestClient(app)
    request = stay(filters=["budget_friendly"], max_nightly_myr=430).model_dump(
        mode="json"
    )
    request.pop("source")
    path = "/api/v1/provider-offers/sunway-resort/search"
    response = client.post(path, json=request)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert all(
        r["status"] == "not_configured" and r["offer"] is None for r in response.json()
    )
    assert (
        client.post(path, json=request | {"checkout": request["checkin"]}).status_code
        == 422
    )
    assert (
        client.post(path.replace("sunway-resort", "missing"), json=request).status_code
        == 404
    )


@pytest.mark.parametrize(
    ("query", "hid"),
    [
        ("Hilton KL", "hilton-kl"),
        (" Sunway Resort ", "sunway-resort"),
        ("Grand Hyatt Kuala Lumpur", "grand-hyatt-kl"),
        ("Traders KL", "traders-kl"),
        ("aloft kl", "aloft-kl"),
    ],
)
def test_direct_search_reuses_property_offers_and_all_three_listing_links(query, hid):
    client = TestClient(app)
    body = stay(
        source="live", filters=["budget_friendly"], max_nightly_myr=500
    ).model_dump(mode="json")
    direct = client.post(
        "/api/v1/provider-search", json={"query": query, **body}
    ).json()
    assert direct["hotel_id"] == hid
    assert (
        direct["providers"]
        == client.post(f"/api/v1/provider-offers/{hid}/search", json=body).json()
    )
    assert {row["provider"] for row in direct["providers"]} == {
        "Booking.com",
        "Agoda",
        "Trip.com",
    }
    amounts = [
        row["offer"]["price_per_night"] for row in direct["providers"] if row["offer"]
    ]
    assert amounts == sorted(amounts)
    for row in direct["providers"]:
        assert row["link_kind"] == "property"
        assert "/hotel" in row["listing_url"]


@pytest.mark.parametrize("query", ["Kuala Lumpur", "旅館 & Sea + 2", "Bandar Sunway"])
def test_unresolved_search_keeps_query_and_never_quotes_a_different_property(query):
    body = stay(source="live").model_dump(mode="json")
    payload = (
        TestClient(app)
        .post("/api/v1/provider-search", json={"query": query, **body})
        .json()
    )
    assert payload["hotel_id"] is None
    rows = payload["providers"]
    assert len(rows) == 3 and all(row["offer"] is None for row in rows)
    booking, agoda, trip = rows
    params = parse_qs(urlsplit(booking["listing_url"]).query)
    assert params["ss"] == [query] and params["checkout"] == [body["checkout"]]
    for row, domain, query_key in (
        (agoda, "www.agoda.com", "textToSearch"),
        (trip, "www.trip.com", "keyword"),
    ):
        assert row["link_kind"] == "provider_search"
        assert urlsplit(row["listing_url"]).hostname == domain
        assert parse_qs(urlsplit(row["listing_url"]).query)[query_key] == [query]


@pytest.mark.parametrize("source", ["sample", "sandbox", None])
@pytest.mark.parametrize(
    "path", ["/api/v1/provider-offers/sunway-resort/search", "/api/v1/provider-search"]
)
def test_public_price_routes_reject_non_live_sources(source, path):
    body = stay().model_dump(mode="json") | {"source": source}
    if path.endswith("provider-search"):
        body["query"] = "Sunway Resort"
    assert TestClient(app).post(path, json=body).status_code == 422


def test_booking_sandbox_cannot_supply_a_live_price():
    rows = run_search(
        settings(booking_sandbox=True, agoda_key=None, trip_user_key=None),
        stay(),
        lambda _: pytest.fail("Test endpoints must not be called"),
    )
    assert rows[0].status == "unverified"
    assert all(row.offer is None and row.rate_source is None for row in rows)
    assert all(row.listing_url for row in rows)
