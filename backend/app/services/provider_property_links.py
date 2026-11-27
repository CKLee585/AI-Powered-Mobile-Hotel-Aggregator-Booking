"""Resolve missing property pages on demand, independently of price availability."""

import asyncio
import hashlib
import json
import re
import sqlite3
import time
from typing import Literal
from urllib.parse import parse_qs, unquote, urlsplit, urlunsplit
from weakref import WeakValueDictionary

from pydantic import Field

from app.schemas.hotel import StrictModel
from app.services.booking_links import build_booking_links, canonical_provider_url
from app.services.provider_offers import LISTINGS, OfferSearch
from app.services.rate_cache import RateCache
from app.services.serpapi_hotels import RateLookupError, _request, _words

PROVIDERS = {
    "Booking.com": "booking",
    "Agoda": "agoda",
    "Trip.com": "trip",
}
_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class PropertyLinkRequest(OfferSearch):
    provider: Literal["Booking.com", "Agoda", "Trip.com"]
    hotel_id: str | None = Field(default=None, max_length=255)
    hotel_name: str = Field(min_length=2, max_length=255)


class PropertyLinkResult(StrictModel):
    url: str | None = None
    detail: str


def _property_identity(url, key):
    parts = urlsplit(url)
    path = unquote(parts.path).lower()
    query = parse_qs(parts.query)
    if key == "booking" and re.fullmatch(r"/hotel/[a-z]{2}/[^/]+\.html", path):
        return re.sub(r"\.[a-z]{2}(?:-[a-z]{2})?\.html$", ".html", path)
    if key == "agoda" and "/hotel/" in path and path.endswith(".html"):
        return re.sub(r"^/[a-z]{2}(?:-[a-z]{2})?/", "/", path)
    if key == "trip":
        match = re.search(r"-hotel-detail-(\d+)/", path)
        if match:
            return match[1]
        if path.rstrip("/") == "/hotels/detail" and re.fullmatch(
            r"\d+", query.get("hotelId", [""])[0]
        ):
            return query["hotelId"][0]
    return None


def _matching_page(data, hotel, key):
    ignored = {"hotel", "hotels", "the", "and", "spa"}
    name = set(_words(hotel.name)) - ignored
    location = set(_words(hotel.address)) - ignored - {"road", "street", "jalan", "no"}
    if not name or not location:
        return None
    matches = {}
    for row in data.get("organic_results", []) or []:
        if not isinstance(row, dict):
            continue
        try:
            url = canonical_provider_url(row.get("link"), key)
        except (ValueError, TypeError):
            continue
        identity = _property_identity(url, key)
        title = set(_words(row.get("title", "")))
        evidence = set(
            _words(
                " ".join(
                    (
                        str(row.get("title", "")),
                        str(row.get("snippet", "")),
                        unquote(urlsplit(url).path),
                    )
                )
            )
        )
        # Require the distinctive name plus geographic evidence. Multiple
        # different matching properties are ambiguous, never choose the first.
        if identity and name <= title and len(location & evidence) >= 2:
            parts = urlsplit(url)
            clean = (
                url
                if parts.path.rstrip("/") == "/hotels/detail"
                else urlunsplit(parts._replace(query="", fragment=""))
            )
            matches.setdefault(identity, clean)
    return next(iter(matches.values())) if len(matches) == 1 else None


async def resolve_property_link(cfg, hotel, request, client):
    key = PROVIDERS[request.provider]
    if hotel is None:
        return PropertyLinkResult(
            detail="No confirmed hotel identity. Search by hotel name instead."
        )

    def result(url):
        if url:
            url = canonical_provider_url(url, key)
            url = build_booking_links(
                hotel.name,
                hotel.address,
                str(request.checkin),
                str(request.checkout),
                request.adults,
                request.rooms,
                {key: url},
            )[key]
        return PropertyLinkResult(
            url=url,
            detail=(
                "Matched property page. Confirm the hotel and stay on the provider."
                if url
                else "No unambiguous property page was found. Search by hotel name instead."
            ),
        )

    if known := LISTINGS.get(hotel.id, {}).get(key):
        return result(known)
    if not cfg.serpapi_api_key or not cfg.serpapi_api_key.get_secret_value().strip():
        return result(None)
    identity = hashlib.sha256(
        json.dumps([2, hotel.id, hotel.name, hotel.address, key]).encode()
    ).hexdigest()
    lock = _locks.setdefault(str(cfg.database_path) + identity, asyncio.Lock())
    async with lock:
        try:
            cache = await asyncio.to_thread(RateCache, cfg.database_path)
            cached = await asyncio.to_thread(cache.property_link, identity, time.time())
            if cached is not None:
                return result(cached[0])
            name = re.sub(r'["\\\x00-\x1f\x7f]', " ", hotel.name).strip()
            data = await asyncio.wait_for(
                _request(
                    client,
                    cfg,
                    {
                        "engine": "google",
                        "q": f'site:{key}.com "{name}"',
                        "hl": "en",
                        "gl": "my",
                    },
                ),
                timeout=15,
            )
            url = _matching_page(data, hotel, key)
            await asyncio.to_thread(
                cache.save_property_link, identity, url, time.time()
            )
            return result(url)
        except (
            RateLookupError,
            asyncio.TimeoutError,
            sqlite3.Error,
            ValueError,
            TypeError,
        ):
            return PropertyLinkResult(
                detail="The property link could not be checked. Search by hotel name instead."
            )
