import asyncio
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.config import Settings
from app.services.provider_offers import OfferProperty
from app.services.provider_property_links import (
    PropertyLinkRequest,
    _matching_page,
    resolve_property_link,
)

HOTEL = OfferProperty(
    "island-hk",
    "Island Shangri-La, Hong Kong",
    "Supreme Court Road, Admiralty, Hong Kong Island",
)
URL = "https://www.agoda.com/island-shangri-la-hong-kong/hotel/hong-kong-hk.html"


def payload(url=URL, title=HOTEL.name):
    return {
        "search_metadata": {"status": "Success"},
        "organic_results": [{"title": title, "link": url, "snippet": HOTEL.address}],
    }


def request():
    start = date.today() + timedelta(days=5)
    return PropertyLinkRequest(
        provider="Agoda",
        hotel_name=HOTEL.name,
        checkin=start,
        checkout=start + timedelta(days=2),
        adults=3,
    )


def test_property_lookup_is_cached_but_stay_parameters_are_current(tmp_path):
    cfg = Settings(
        _env_file=None, serpapi_api_key="test-key", database_path=tmp_path / "links.db"
    )
    calls = []

    def handler(req):
        calls.append(req)
        assert req.url.params["engine"] == "google"
        assert "site:agoda.com" in req.url.params["q"]
        return httpx.Response(200, json=payload())

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            first = await resolve_property_link(cfg, HOTEL, request(), client)
            changed = request().model_copy(update={"adults": 4, "rooms": 2})
            second = await resolve_property_link(cfg, HOTEL, changed, client)
            assert urlsplit(first.url).path == urlsplit(URL).path
            assert parse_qs(urlsplit(second.url).query)["adults"] == ["4"]
            assert parse_qs(urlsplit(second.url).query)["rooms"] == ["2"]
            assert parse_qs(urlsplit(second.url).query)["los"] == ["2"]

    asyncio.run(run())
    assert len(calls) == 1


@pytest.mark.parametrize(
    "data",
    [
        payload("https://agoda.com.evil.test/island/hotel/hong-kong.html"),
        payload(title="Kowloon Shangri-La, Hong Kong"),
        payload("https://www.agoda.com/city/hong-kong.html"),
        {
            "organic_results": [
                {"title": HOTEL.name, "link": URL, "snippet": ""},
                {
                    "title": HOTEL.name,
                    "link": URL.replace(
                        "island-shangri-la", "another-island-shangri-la"
                    ),
                    "snippet": HOTEL.address,
                },
            ]
        },
    ],
)
def test_unsafe_wrong_or_ambiguous_property_is_not_launched(data):
    assert _matching_page(data, HOTEL, "agoda") is None


def test_wrong_city_requires_location_evidence():
    hotel = OfferProperty("same-name", "Harbour View", "Wellington, New Zealand")
    data = payload(
        "https://www.agoda.com/harbour-view/hotel/hong-kong-hk.html",
        "Harbour View, Hong Kong",
    )
    assert _matching_page(data, hotel, "agoda") is None


def test_missing_match_is_cached_and_timeout_is_safe(tmp_path):
    cfg = Settings(
        _env_file=None, serpapi_api_key="test-key", database_path=tmp_path / "links.db"
    )
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(
            200, json={"search_metadata": {"status": "Success"}, "organic_results": []}
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for _ in range(2):
                assert (
                    await resolve_property_link(cfg, HOTEL, request(), client)
                ).url is None

        def fail(req):
            raise httpx.ReadTimeout("unavailable", request=req)

        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
            different = OfferProperty("other", HOTEL.name, HOTEL.address)
            assert (
                await resolve_property_link(cfg, different, request(), client)
            ).url is None

    asyncio.run(run())
    assert len(calls) == 1
