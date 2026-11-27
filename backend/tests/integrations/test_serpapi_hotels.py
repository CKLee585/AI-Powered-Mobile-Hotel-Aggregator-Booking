"""Contract fixtures only: these prices are never loaded by the application."""

import asyncio
from datetime import date, datetime, timedelta, timezone
import json
import sqlite3
from urllib.parse import urlencode

import httpx
import pytest

from app.core.config import Settings
from app.services.dashboard import normalize_price
from app.services.provider_offers import OfferProperty, OfferSearch, compare_offers


HOTEL = OfferProperty(
    "sunway-resort",
    "Sunway Resort Hotel",
    "Persiaran Lagoon, Bandar Sunway, Selangor",
    3.071,
    101.607,
)


@pytest.fixture
def cfg(tmp_path):
    return Settings(
        _env_file=None,
        hotel_rates_source="serpapi",
        serpapi_api_key="test-only-not-a-real-key",
        database_path=tmp_path / "quotes.db",
    )


@pytest.fixture
def stay():
    start = date.today() + timedelta(days=30)
    return OfferSearch(checkin=start, checkout=start + timedelta(days=2))


def details(stay):
    return {
        "search_metadata": {
            "status": "Success",
            "id": "test-search",
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
        "search_parameters": {
            "engine": "google_hotels",
            "currency": "MYR",
            "adults": stay.adults,
            "check_in_date": str(stay.checkin),
            "check_out_date": str(stay.checkout),
        },
        "type": "hotel",
        "name": HOTEL.name,
        "address": HOTEL.address,
        "gps_coordinates": {"latitude": HOTEL.latitude, "longitude": HOTEL.longitude},
        "property_token": "verified-token",
        "amenities": ["Free Wi-Fi"],
        "prices": [
            {
                "source": name,
                "link": f"https://www.{host}/hotel/test",
                "num_guests": 2,
                "rate_per_night": {"extracted_after_taxes_fees": total / 2},
                "total_rate": {
                    "extracted_before_taxes_fees": total - 40,
                    "extracted_after_taxes_fees": total,
                },
            }
            for name, host, total in [
                ("Agoda", "agoda.com", 640),
                ("Booking.com", "booking.com", 680),
                ("Trip.com", "trip.com", 700),
            ]
        ],
    }


def lookup(cfg, stay, handler, hotel=HOTEL):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await compare_offers(cfg, hotel, stay, client)

    return asyncio.run(run())


def test_real_fields_normalized_and_repeat_uses_sqlite_cache(cfg, stay):
    calls = []
    payload = details(stay)

    def handler(request):
        calls.append(request)
        assert request.url.host == "serpapi.com"
        assert request.url.params["engine"] == "google_hotels"
        assert request.url.params["check_in_date"] == str(stay.checkin)
        assert request.url.params["currency"] == "MYR"
        assert "rooms" not in request.url.params
        return httpx.Response(200, json=payload)

    rows = lookup(cfg, stay, handler)
    assert [r.offer.price_per_night for r in rows] == [340, 320, 350]
    assert all(r.rate_source == "live" for r in rows)
    agoda = rows[1].offer
    assert agoda.price_breakdown.base_amount == 600
    assert agoda.price_breakdown.taxes_and_fees == 40
    assert agoda.price_breakdown.total_amount == 640
    assert agoda.data_source == "google_hotels_serpapi"
    again = lookup(cfg, stay, handler)
    assert len(calls) == 1
    assert all(r.rate_source == "cached" for r in again)
    assert again[1].offer.retrieved_at == agoda.retrieved_at
    assert normalize_price(again[1], stay).source == "cached"
    with sqlite3.connect(cfg.database_path) as db:
        saved = db.execute("SELECT payload FROM serpapi_rate_cache").fetchone()[0]
    assert "test-only-not-a-real-key" not in saved


def test_explicit_refresh_rechecks_price_and_coalesces_rapid_refreshes(cfg, stay):
    payload = details(stay)
    payload["search_metadata"]["created_at"] = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    ).isoformat()
    first = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    refreshed_payload = details(stay)
    refreshed_payload["prices"][0]["total_rate"] = {"extracted_after_taxes_fees": 600}
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=refreshed_payload)

    assert lookup(cfg, stay, handler)[1].offer.price_per_night == 320
    assert calls == []
    refresh = stay.model_copy(update={"force_refresh": True})
    refreshed = lookup(cfg, refresh, handler)
    assert refreshed[1].offer.price_per_night == 300
    assert refreshed[1].offer.retrieved_at > first[1].offer.retrieved_at
    again = lookup(cfg, refresh, handler)
    assert again[1].rate_source == "cached"
    assert len(calls) == 1


def test_failed_explicit_refresh_does_not_claim_old_quote_is_current(cfg, stay):
    payload = details(stay)
    payload["search_metadata"]["created_at"] = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    ).isoformat()
    lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    rows = lookup(
        cfg,
        stay.model_copy(update={"force_refresh": True}),
        lambda _: httpx.Response(500),
    )
    assert all(row.offer is None and row.status == "error" for row in rows)


def test_two_step_lookup_uses_verified_token_not_arbitrary_response_url(cfg, stay):
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.host == "serpapi.com"
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={
                    "search_metadata": {"status": "Success"},
                    "properties": [
                        {
                            "name": HOTEL.name,
                            "property_token": "verified-token",
                            "serpapi_property_details_link": "https://evil.invalid/?api_key=steal",
                        }
                    ],
                },
            )
        assert request.url.params["property_token"] == "verified-token"
        assert "q" not in request.url.params
        return httpx.Response(200, json=details(stay))

    assert all(r.offer for r in lookup(cfg, stay, handler))
    assert len(calls) == 2


def test_new_stay_reuses_property_identity_but_not_old_rates(cfg, stay):
    lookup(cfg, stay, lambda _: httpx.Response(200, json=details(stay)))
    changed = stay.model_copy(
        update={
            "checkin": stay.checkin + timedelta(days=1),
            "checkout": stay.checkout + timedelta(days=1),
        }
    )

    def handler(request):
        assert request.url.params["property_token"] == "verified-token"
        assert request.url.params["check_in_date"] == str(changed.checkin)
        return httpx.Response(200, json=details(changed))

    assert all(r.rate_source == "live" for r in lookup(cfg, changed, handler))


def test_concurrent_identical_searches_share_one_request(cfg, stay):
    calls = []

    async def handler(request):
        calls.append(request)
        await asyncio.sleep(0.02)
        return httpx.Response(200, json=details(stay))

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await asyncio.gather(
                *(compare_offers(cfg, HOTEL, stay, client) for _ in range(4))
            )

    results = asyncio.run(run())
    assert len(calls) == 1
    assert all(all(r.offer for r in rows) for rows in results)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "Another Resort"},
        {"gps_coordinates": {"latitude": 22.3, "longitude": 114.2}},
        {"type": "vacation rental"},
    ],
)
def test_wrong_identity_never_shows_rates(cfg, stay, change):
    rows = lookup(cfg, stay, lambda _: httpx.Response(200, json=details(stay) | change))
    assert all(r.status == "unmapped" and r.offer is None for r in rows)


def test_address_verification_without_coordinates(cfg, stay):
    hotel = OfferProperty(HOTEL.id, HOTEL.name, HOTEL.address)
    assert all(
        r.offer
        for r in lookup(
            cfg, stay, lambda _: httpx.Response(200, json=details(stay)), hotel
        )
    )


@pytest.mark.parametrize(
    "field,value", [("currency", "USD"), ("adults", 1), ("check_in_date", "2000-01-01")]
)
def test_mismatched_stay_is_rejected(cfg, stay, field, value):
    payload = details(stay)
    payload["search_parameters"][field] = value
    assert all(
        r.offer is None
        for r in lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    )


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_upstream_failure_retains_safe_links_without_prices_or_secrets(
    cfg, stay, status
):
    rows = lookup(
        cfg,
        stay,
        lambda _: httpx.Response(status, text="api_key=test-only-not-a-real-key"),
    )
    assert all(
        r.offer is None and r.listing_url.startswith("https://www.") for r in rows
    )
    assert "test-only-not-a-real-key" not in json.dumps(
        [r.model_dump(mode="json") for r in rows]
    )


def test_timeout_and_expired_cache_do_not_return_stale_prices(cfg, stay):
    lookup(cfg, stay, lambda _: httpx.Response(200, json=details(stay)))
    with sqlite3.connect(cfg.database_path) as db:
        db.execute("UPDATE serpapi_rate_cache SET expires_at=0")

    def handler(request):
        raise httpx.ReadTimeout(
            "Never expose query api_key=test-only-not-a-real-key", request=request
        )

    assert all(r.offer is None for r in lookup(cfg, stay, handler))


@pytest.mark.parametrize("change", ["key", "rooms"])
def test_unconfigured_or_unsupported_requests_make_no_network_call(cfg, stay, change):
    if change == "key":
        cfg.serpapi_api_key = None
    elif change == "rooms":
        stay = stay.model_copy(update={"rooms": 2})

    def handler(_):
        pytest.fail("Should not spend a search")

    assert all(r.offer is None for r in lookup(cfg, stay, handler))


def test_nested_rates_preserve_terms_and_extract_only_allowed_ota_links(cfg, stay):
    payload = details(stay)
    payload["prices"] = []
    link = "https://www.agoda.com/hotel/test?checkIn=" + str(stay.checkin)
    payload["featured_prices"] = [
        {
            "source": "Agoda",
            "rooms": [
                {
                    "name": "Deluxe Twin",
                    "num_guests": 2,
                    "rates": [
                        {
                            "link": "https://www.google.com/travel/clk?"
                            + urlencode({"pcurl": link}),
                            "discount_remarks": ["Member rate"],
                            "free_cancellation": True,
                            "rate_per_night": {"extracted_lowest": 300},
                            "total_rate": {"extracted_lowest": 599},
                        },
                        {"num_guests": 1, "rate_per_night": {"extracted_lowest": 200}},
                    ],
                }
            ],
        }
    ]
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.offer.price_per_night == 299.5
    assert row.offer.tax_inclusion == "unknown" and row.offer.price_breakdown is None
    assert (
        row.offer.room_name == "Deluxe Twin" and "Member rate" in row.offer.conditions
    )
    assert row.listing_url == link and row.link_kind == "property"


@pytest.mark.parametrize(
    "link",
    [
        "https://evil.invalid",
        "https://www.google.com/travel/clk?pcurl=https%3A%2F%2Fevil.invalid",
        "http://agoda.com/test",
    ],
)
def test_untrusted_price_links_use_safe_search_fallback(cfg, stay, link):
    payload = details(stay)
    payload["prices"][0]["link"] = link
    unknown = OfferProperty(
        "unmapped-id", HOTEL.name, HOTEL.address, HOTEL.latitude, HOTEL.longitude
    )
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload), unknown)[1]
    assert row.offer is not None and row.link_kind == "provider_search"
    assert row.listing_url.startswith("https://www.agoda.com/")


def test_current_lodging_links_preserve_hotel_identity_and_trip_locale(cfg, stay):
    payload = details(stay)
    booking = (
        "https://www.booking.com/searchresults.en.html?dest_type=hotel&dest_id=180544&highlighted_hotels=180544&checkin="
        + str(stay.checkin)
    )
    trip = "https://mx.trip.com/hotels/redirect?hotelid=344948&city=58&adult=2"
    payload["prices"][1]["link"] = (
        "https://www.google.com/travel/lodging/clk?" + urlencode({"pcurl": booking})
    )
    payload["prices"][2]["link"] = (
        "https://www.google.com/travel/lodging/clk?" + urlencode({"pcurl": trip})
    )
    payload["featured_prices"] = [
        {
            "source": "Booking.com",
            "link": "https://www.google.com/aclk?adurl",
            "total_rate": {"extracted_after_taxes_fees": 600},
        }
    ]
    rows = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    # The cheaper opaque ad must not borrow the URL from the 340/night quote.
    assert rows[0].offer.price_per_night == 340
    assert rows[0].offer.booking_link_kind == "quote"
    assert rows[0].listing_url == booking
    assert str(rows[0].offer.external_url) == booking
    assert rows[2].listing_url == trip.replace("mx.trip.com", "www.trip.com")
    assert rows[2].link_kind == "property"


def test_missing_quote_link_keeps_known_property_not_generic_search(cfg, stay):
    payload = details(stay)
    payload["prices"][0]["link"] = "https://www.google.com/aclk?adurl"
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.link_kind == "property"
    assert row.offer.booking_link_kind == "property"
    assert "/sunway-resort-hotel-spa/hotel/" in row.listing_url
    assert "checkIn=" + str(stay.checkin) in row.listing_url


def test_rate_keeps_its_own_room_discount_and_promotion_url(cfg, stay):
    payload = details(stay)
    direct = "https://www.agoda.com/hotel/test?" + urlencode(
        {
            "CkInDay": stay.checkin.day,
            "CkInMonth": stay.checkin.month,
            "CkInYear": stay.checkin.year,
            "CkOutDay": stay.checkout.day,
            "CkOutMonth": stay.checkout.month,
            "CkOutYear": stay.checkout.year,
            "NumberOfAdults": 2,
            "NumberOfRooms": 1,
            "Currency": "MYR",
            "RoomID": "deluxe-twin",
            "RatePlan": "member+breakfast",
            "pkgId": "promo/10%",
            "los": 2,
        }
    )
    payload["prices"][0] = {
        "source": "Agoda",
        "discount_remarks": ["Member rate, save 15%"],
        "num_guests": 2,
        "rooms": [
            {
                "name": "Deluxe Twin",
                "breakfast_included": True,
                "rates": [
                    {
                        "link": "https://www.google.com/travel/clk?"
                        + urlencode({"pcurl": direct}),
                        "inclusions": ["Breakfast", "Non-refundable"],
                        "total_rate": {"extracted_after_taxes_fees": 550},
                    }
                ],
            }
        ],
    }
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.offer.price_per_night == 275
    assert row.offer.room_name == "Deluxe Twin"
    assert row.offer.has_discount
    assert "Member rate, save 15%" in row.offer.conditions
    assert "Non-refundable" in row.offer.conditions
    assert row.offer.booking_link_kind == "quote"
    assert row.listing_url == direct
    assert str(row.offer.external_url) == direct
    dashboard = normalize_price(row, stay)
    assert dashboard.has_discount and dashboard.booking_link_kind == "quote"
    assert (
        lookup(cfg, stay, lambda _: pytest.fail("Must reuse quote"))[1].offer
        == row.offer
    )


def test_inherited_link_is_property_only_never_claimed_as_rate_link(cfg, stay):
    payload = details(stay)
    payload["prices"][0] = {
        "source": "Agoda",
        "link": "https://www.agoda.com/hotel/test?rate=parent",
        "rooms": [
            {
                "name": "Twin",
                "num_guests": 2,
                "rates": [{"total_rate": {"extracted_lowest": 500}}],
            }
        ],
    }
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.offer.price_per_night == 250
    assert row.offer.booking_link_kind == "property"


@pytest.mark.parametrize(
    "params",
    [
        {"checkIn": "2000-01-01"},
        {"NumberOfAdults": 1},
        {"NumberOfRooms": 2},
        {"los": 1},
        {"CkInYear": 2000},
        {"checkin": "2000-01-01", "checkIn": "2000-01-02"},
    ],
)
def test_conflicting_quote_stay_uses_disclosed_fallback_not_wrong_offer(
    cfg, stay, params
):
    payload = details(stay)
    payload["prices"][0]["link"] = "https://www.agoda.com/hotel/test?" + urlencode(
        params
    )
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.offer is not None
    assert row.offer.booking_link_kind == "property"
    assert "/hotel/test?" not in row.listing_url
    assert str(stay.checkin) in row.listing_url


def test_discount_without_eligibility_is_not_presented_as_unconditional(cfg, stay):
    payload = details(stay)
    payload["prices"][0]["original_rate_per_night"] = {"extracted_lowest": 500}
    row = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))[1]
    assert row.offer.has_discount
    assert any("eligibility" in condition for condition in row.offer.conditions)


@pytest.mark.parametrize(
    "url",
    [
        "https://mx.trip.com.evil.test/hotels/redirect?hotelid=1",
        "https://user@mx.trip.com/hotels/redirect?hotelid=1",
        "https://mx.trip.com:8080/hotels/redirect?hotelid=1",
        "https://www.google.com/travel/lodging/clk?pcurl=https%3A%2F%2Fevil.test",
    ],
)
def test_regional_support_does_not_weaken_allowlist(url):
    from app.services.serpapi_hotels import _quote_link

    assert _quote_link(url, "trip") is None


def test_no_fake_rate_for_missing_provider_and_bad_quote_does_not_hide_others(
    cfg, stay
):
    payload = details(stay)
    payload["prices"] = payload["prices"][:2]
    payload["prices"][0]["rate_per_night"] = {"extracted_lowest": "nan"}
    payload["prices"][0]["total_rate"] = None
    rows = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    assert rows[0].offer is not None
    assert rows[1].offer is None and rows[2].offer is None


@pytest.mark.parametrize("age", [-120, 3600])
def test_future_or_old_retrieval_timestamp_is_rejected(cfg, stay, age):
    payload = details(stay)
    payload["search_metadata"]["created_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=age)
    ).isoformat()
    assert all(
        r.offer is None
        for r in lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    )


def test_budget_and_wifi_filters_use_returned_evidence(cfg, stay):
    stay = stay.model_copy(
        update={"filters": {"budget_friendly", "free_wifi"}, "max_nightly_myr": 330}
    )
    rows = lookup(cfg, stay, lambda _: httpx.Response(200, json=details(stay)))
    assert rows[1].offer.price_per_night == 320
    assert rows[0].offer is None and rows[2].offer is None


def test_quality_preferences_keep_live_rates_but_never_claim_verified_matches(
    cfg, stay
):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=details(stay))

    filtered = stay.model_copy(update={"filters": {"non_smoking", "clean_rooms"}})
    rows = lookup(cfg, filtered, handler)
    assert all(row.offer and row.rate_source == "live" for row in rows)
    assert all(row.unverified_filters == ["clean_rooms", "non_smoking"] for row in rows)
    assert all("not confirmed" in row.detail for row in rows)
    again = lookup(cfg, stay, handler)
    assert all(row.rate_source == "cached" for row in again)
    assert all(
        not row.unverified_filters and "not confirmed" not in row.detail
        for row in again
    )
    assert len(calls) == 1


def test_preference_and_budget_edits_reuse_quotes_without_losing_filtering(cfg, stay):
    calls = []
    payload = details(stay) | {"amenities": []}

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=payload)

    strict = stay.model_copy(
        update={"filters": {"budget_friendly"}, "max_nightly_myr": 100}
    )
    assert all(
        row.offer is None and "budget" in row.detail
        for row in lookup(cfg, strict, handler)
    )
    relaxed = stay.model_copy(
        update={"filters": {"budget_friendly", "free_wifi"}, "max_nightly_myr": 330}
    )
    rows = lookup(cfg, relaxed, handler)
    assert rows[1].offer.price_per_night == 320
    assert rows[1].unverified_filters == ["free_wifi"]
    assert rows[0].offer is None and rows[2].offer is None
    assert len(calls) == 1


@pytest.mark.parametrize("failure", ["wrong_property", "bad_token"])
def test_stale_property_token_recovers_once_using_name_and_address(cfg, stay, failure):
    lookup(cfg, stay, lambda _: httpx.Response(200, json=details(stay)))
    changed = stay.model_copy(
        update={
            "checkin": stay.checkin + timedelta(days=1),
            "checkout": stay.checkout + timedelta(days=1),
        }
    )
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            assert request.url.params["property_token"] == "verified-token"
            return (
                httpx.Response(400)
                if failure == "bad_token"
                else httpx.Response(
                    200, json=details(changed) | {"name": "Unrelated hotel"}
                )
            )
        assert request.url.params["q"] == f"{HOTEL.name}, {HOTEL.address}"
        assert "property_token" not in request.url.params
        return httpx.Response(
            200, json=details(changed) | {"property_token": "new-token"}
        )

    assert all(row.offer for row in lookup(cfg, changed, handler))
    assert len(calls) == 2


def test_nested_provider_rates_preserve_source_currency_and_guest_constraints(
    cfg, stay
):
    payload = details(stay)
    payload["prices"] = [
        {
            "source": "Agoda",
            "num_guests": 2,
            "rates": [
                {"rate_per_night": {"extracted_after_taxes_fees": 310}},
                {
                    "num_guests": 1,
                    "rate_per_night": {"extracted_after_taxes_fees": 100},
                },
                {
                    "currency": "USD",
                    "rate_per_night": {"extracted_after_taxes_fees": 50},
                },
            ],
        }
    ]
    rows = lookup(cfg, stay, lambda _: httpx.Response(200, json=payload))
    assert rows[1].offer.price_per_night == 310
    assert rows[0].offer is None and rows[2].offer is None


def test_empty_upstream_inventory_is_explicit_and_briefly_cached(cfg, stay):
    calls = []
    payload = details(stay) | {"prices": []}

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=payload)

    for _ in range(2):
        rows = lookup(cfg, stay, handler)
        assert all(row.offer is None and row.status == "no_match" for row in rows)
        assert all("does not confirm" in row.detail for row in rows)
        assert all(row.listing_url for row in rows)
    assert len(calls) == 1
    with sqlite3.connect(cfg.database_path) as db:
        expiry = db.execute("SELECT expires_at FROM serpapi_rate_cache").fetchone()[0]
        assert 0 < expiry - datetime.now(timezone.utc).timestamp() <= 60
