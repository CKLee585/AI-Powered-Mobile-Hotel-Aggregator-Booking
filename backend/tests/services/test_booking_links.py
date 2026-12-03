from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

from app.services.booking_links import (
    build_booking_links,
    canonical_provider_url,
    trusted_provider_url,
)


def test_default_dates_names_and_address_are_url_encoded():
    links = build_booking_links("旅館 & Sea + 2", "Hong Kong #8 / 香港")
    assert set(links) == {"booking", "agoda", "trip"}
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date()
    for key, fields in {
        "booking": (
            "ss", "checkin", "checkout", "group_adults", "no_rooms", "selected_currency"
        ),
        "agoda": (
            "textToSearch", "checkIn", "checkOut", "adults", "rooms", "currencyCode"
        ),
        "trip": ("keyword", "checkin", "checkout", "adult", "crn", "curr"),
    }.items():
        url = links[key]
        assert trusted_provider_url(url, key) == url
        query = parse_qs(urlsplit(url).query)
        name, start, end, adults, rooms, currency = fields
        assert query == {
            name: ["旅館 & Sea + 2, Hong Kong #8 / 香港"],
            start: [str(today + timedelta(days=1))],
            end: [str(today + timedelta(days=2))],
            adults: ["2"],
            rooms: ["1"],
            currency: ["MYR"],
            **({"los": ["1"]} if key == "agoda" else {}),
        }
        assert urlsplit(url).fragment == ""


def test_regional_trip_quote_preserves_deal_parameters():
    path = "/hotels/redirect?roomid=123&token=a%2Bb"
    regional_url = "https://br.trip.com" + path
    assert canonical_provider_url(regional_url, "trip") == "https://www.trip.com" + path
    with pytest.raises(ValueError):
        trusted_provider_url(regional_url, "trip")


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.br.trip.com/hotels/redirect",
        "https://br.trip.com/other",
        "https://user:pass@br.trip.com/hotels/redirect",
        "https://br.trip.com:8080/hotels/redirect",
    ],
)
def test_regional_trip_canonicalization_rejects_untrusted_urls(url):
    with pytest.raises(ValueError):
        canonical_provider_url(url, "trip")


def test_removed_provider_is_not_allowed():
    with pytest.raises(ValueError, match="Unknown booking provider"):
        trusted_provider_url("https://www.trivago.com/", "trivago")
    with pytest.raises(ValueError, match="Unknown booking provider"):
        build_booking_links(
            "Hotel",
            "Address",
            direct_property_urls={"Trivago": "https://www.trivago.com/"},
        )


def test_direct_property_queries_replaced_once_and_affiliate_fields_preserved():
    start = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date() + timedelta(days=30)
    links = build_booking_links(
        "Hotel",
        "Address",
        str(start),
        adults=4,
        rooms=2,
        direct_property_urls={
            "Booking.com": "https://www.booking.com/hotel/test?aid=123&checkin=old&CHECKIN=older&no_rooms=9&selected_currency=USD#rooms",
            "agoda": "https://www.agoda.com/hotel/test?cid=123&checkIn=old&rooms=9&CURRENCYCODE=USD",
            "Trip.com": "https://trip.com/hotels/test?allianceid=123&adult=1&crn=9&curr=USD",
        },
    )
    for key, names in {
        "booking": ("checkin", "checkout", "group_adults", "no_rooms", "selected_currency"),
        "agoda": ("checkIn", "checkOut", "adults", "rooms", "currencyCode"),
        "trip": ("checkin", "checkout", "adult", "crn", "curr"),
    }.items():
        fields = parse_qs(urlsplit(links[key]).query)
        assert fields[names[0]] == [str(start)]
        assert fields[names[1]] == [str(start + timedelta(days=1))]
        assert fields[names[2]] == ["4"] and fields[names[3]] == ["2"]
        assert fields[names[4]] == ["MYR"]
        assert "CURRENCYCODE" not in fields
    assert parse_qs(urlsplit(links["booking"]).query)["aid"] == ["123"]
    assert "CHECKIN" not in parse_qs(urlsplit(links["booking"]).query)
    assert urlsplit(links["booking"]).fragment == "rooms"


@pytest.mark.parametrize(
    "url",
    [
        "http://www.agoda.com/hotel",
        "https://agoda.com.evil.test/hotel",
        "https://evilagoda.com",
        "https://user@agoda.com",
        "https://agoda.com@evil.test",
        "https://my.agoda.com",
        "https://agoda.com:8080",
        "https://agoda.com./hotel",
        "intent://agoda.com",
        "javascript:alert(1)",
        "//agoda.com",
        "https://agoda.com\\@evil.test",
        "https://agoda.com/\npath",
        "https://%61goda.com",
        "https://www.booking.com/hotel",
    ],
)
def test_direct_urls_reject_untrusted_or_mismatched_hosts(url):
    with pytest.raises(ValueError):
        build_booking_links("Hotel", "Address", direct_property_urls={"agoda": url})


@pytest.mark.parametrize(
    "changes",
    [
        {"checkin": "2026-99-01"},
        {"checkin": "20261101"},
        {"checkin": "2000-01-01"},
        {"checkin": ""},
        {"adults": 0},
        {"adults": True},
        {"adults": 2.0},
        {"rooms": 0},
        {"rooms": 3},
    ],
)
def test_invalid_inputs_are_rejected(changes):
    with pytest.raises(ValueError):
        build_booking_links("Hotel", "Address", **changes)
