from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

import pytest

from app.services.provider_offers import OfferProperty, OfferSearch
from app.services.serpapi_hotels import _offer


@pytest.fixture
def make_offer():
    start = date.today() + timedelta(days=30)
    stay = OfferSearch(checkin=start, checkout=start + timedelta(days=2))
    hotel = OfferProperty("test-hotel", "Test Hotel", "Kuala Lumpur", None, None)
    retrieved = datetime.now(timezone.utc)

    def build(provider, url, total_rate):
        offer, _ = _offer(
            {
                "link": url,
                "total_rate": total_rate,
                "rate_per_night": {"extracted_lowest": 250},
            },
            provider,
            hotel,
            stay,
            retrieved,
            retrieved + timedelta(minutes=10),
            "test-search",
            "https://www.trip.com/hotels/list",
        )
        return offer

    return build


@pytest.mark.parametrize(
    "provider, url, currency_key, price_fields, taxes",
    [
        (
            "booking",
            "https://www.booking.com/hotel/test",
            "selected_currency",
            {"ext_price_total": "500", "ext_price_tax": "50"},
            50,
        ),
        (
            "booking",
            "https://www.booking.com/hotel/test",
            "xfc",
            {"ext_price_total": "500", "ext_price_tax": "0"},
            0,
        ),
        (
            "agoda",
            "https://www.agoda.com/hotel/test",
            "Currency",
            {"PriceTotal": "500", "PriceTax": "45"},
            45,
        ),
        (
            "agoda",
            "https://www.agoda.com/hotel/test",
            "PartnerCurrency",
            {"PriceTotal": "500", "PriceTax": "45", "PriceFee": "5"},
            50,
        ),
        (
            "trip",
            "https://br.trip.com/hotels/redirect",
            "curr",
            {"br": "500", "tf": "50", "display": "incavg", "roomid": "123"},
            50,
        ),
    ],
)
@pytest.mark.parametrize(
    "currency, quoted_total, included",
    [("myr", "498.00", True), ("MYR", "497.99", False), ("USD", "500", False)],
)
def test_verified_quote_breakdown_matches_myr_stay_total(
    make_offer, provider, url, currency_key, price_fields, taxes, currency, quoted_total,
    included,
):
    query = urlencode(price_fields | {currency_key: currency})
    offer = make_offer(provider, f"{url}?{query}", {"extracted_lowest": quoted_total})
    assert offer.booking_link_kind == "quote"
    expected_url = url.replace("br.trip.com", "www.trip.com")
    assert str(offer.external_url) == f"{expected_url}?{query}"
    if included:
        assert offer.tax_inclusion == "included"
        assert offer.price_breakdown.base_amount == 500 - taxes
        assert offer.price_breakdown.taxes_and_fees == taxes
        assert offer.price_breakdown.total_amount == 500
    else:
        assert offer.tax_inclusion == "unknown"
        assert offer.price_breakdown is None


@pytest.mark.parametrize(
    "query",
    [
        "curr=MYR&br=500&display=incavg",
        "curr=MYR&br=500&tf=50",
        "curr=MYR&br=500&tf=50&display=exavg",
        "br=500&tf=50&display=incavg",
        "curr=MYR&curr=USD&br=500&tf=50&display=incavg",
        "curr=MYR&br=500&tf=NaN&display=incavg",
        "curr=MYR&br=500&tf=Infinity&display=incavg",
        "curr=MYR&br=500&tf=-1&display=incavg",
        "curr=MYR&br=500&tf=500&display=incavg",
        "curr=MYR&br=500&tf=10&tf=50&display=incavg",
    ],
)
def test_invalid_trip_quote_breakdown_keeps_offer(make_offer, query):
    offer = make_offer(
        "trip",
        f"https://www.trip.com/hotels/redirect?{query}",
        {"extracted_lowest": 500},
    )
    assert offer.booking_link_kind == "quote"
    assert offer.tax_inclusion == "unknown"
    assert offer.price_breakdown is None


@pytest.mark.parametrize(
    "total_rate, tax_inclusion",
    [({}, "unknown"), ({"extracted_before_taxes_fees": 500}, "excluded")],
)
def test_link_breakdown_requires_unknown_tax_treatment_and_reported_stay_total(
    make_offer, total_rate, tax_inclusion
):
    offer = make_offer(
        "trip",
        "https://www.trip.com/hotels/redirect?curr=MYR&br=500&tf=50&display=incavg",
        total_rate,
    )
    assert offer.tax_inclusion == tax_inclusion
    assert offer.price_breakdown is None
