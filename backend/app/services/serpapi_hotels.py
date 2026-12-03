"""Google Hotels prices via SerpApi; never a direct OTA partnership claim."""

import asyncio
import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_UP
from urllib.parse import parse_qs, urlsplit
from weakref import WeakValueDictionary

import httpx
from rapidfuzz.fuzz import ratio

from app.schemas.hotel import OfferPriceBreakdown, ProviderOffer
from app.services.booking_links import build_booking_links, canonical_provider_url
from app.services.provider_offers import LISTINGS, NAMES, ProviderResult
from app.services.rate_cache import RateCache

ENDPOINT = "https://serpapi.com/search.json"
SOURCE = "google_hotels_serpapi"
QUALITY_PREFERENCES = {
    "clean_rooms",
    "quiet_rooms",
    "family_friendly",
    "non_smoking",
    "safety_secure",
}
_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class RateLookupError(Exception):
    def __init__(self, message, status="error"):
        self.status = status
        super().__init__(message)


def _words(value):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", str(value)).casefold())


def _name_score(expected, actual):
    ignored = {"hotel", "hotels", "and", "the", "spa"}

    def name(value):
        return " ".join(w for w in _words(value) if w not in ignored)

    return ratio(name(expected), name(actual))


def _location_match(hotel, data):
    coords = data.get("gps_coordinates") or {}
    lat, lng = getattr(hotel, "latitude", None), getattr(hotel, "longitude", None)
    if lat is not None and lng is not None and coords:
        try:
            other_lat, other_lng = float(coords["latitude"]), float(coords["longitude"])
            if not (-90 <= other_lat <= 90 and -180 <= other_lng <= 180):
                return False
            a, b = math.radians(lat), math.radians(other_lat)
            delta = (
                math.sin((b - a) / 2) ** 2
                + math.cos(a)
                * math.cos(b)
                * math.sin(math.radians(other_lng - lng) / 2) ** 2
            )
            return 6371 * 2 * math.asin(min(1, math.sqrt(delta))) <= 1.0
        except (ValueError, TypeError, KeyError):
            return False
    ignored = {"jalan", "road", "street", "no", "hotel", "malaysia", "the"}
    expected = set(_words(hotel.address)) - ignored
    actual = set(_words(data.get("address", ""))) - ignored
    return (
        len(expected & actual) >= 2
        and len(expected & actual) / max(1, len(expected)) >= 0.6
    )


def _select_property(hotel, properties):
    candidates = [
        p
        for p in properties
        if isinstance(p, dict)
        and p.get("property_token")
        and _name_score(hotel.name, p.get("name", "")) >= 88
    ]
    located = [p for p in candidates if _location_match(hotel, p)]
    if len(located) == 1:
        return located[0]
    if len(candidates) == 1:
        # Search-list rows can omit addresses. Details must confirm location below.
        return candidates[0]
    raise RateLookupError(
        "Google Hotels did not identify one matching property. No prices were attached to this hotel.",
        "unmapped",
    )


def _verified_details(hotel, data):
    return (
        isinstance(data, dict)
        and data.get("type") == "hotel"
        and _name_score(hotel.name, data.get("name", "")) >= 88
        and _location_match(hotel, data)
    )


async def _request(client, cfg, params):
    try:
        response = await asyncio.wait_for(
            client.get(
                ENDPOINT,
                params=params | {"api_key": cfg.serpapi_api_key.get_secret_value()},
                timeout=cfg.serpapi_timeout_seconds,
                follow_redirects=False,
            ),
            timeout=cfg.serpapi_timeout_seconds,
        )
        if response.status_code in {401, 403}:
            raise RateLookupError(
                "SerpApi authentication failed. Check the backend API key."
            )
        if response.status_code == 429:
            raise RateLookupError(
                "SerpApi quota or rate limit reached. Try again later."
            )
        if response.status_code in {400, 404} and params.get("property_token"):
            raise RateLookupError(
                "The stored hotel reference needs refreshing.", "unmapped"
            )
        response.raise_for_status()
        data = response.json()
        if (
            not isinstance(data, dict)
            or data.get("error")
            or data.get("search_metadata", {}).get("status") != "Success"
        ):
            raise RateLookupError(
                "SerpApi could not return hotel prices for this request."
            )
        return data
    except (httpx.HTTPError, asyncio.TimeoutError, ValueError):
        # Never include the exception URL: SerpApi authentication is a query parameter.
        raise RateLookupError(
            "Google Hotels price lookup is unavailable. Please retry."
        ) from None


def _retrieved_at(data, stay):
    params = {"children": 0} | (data.get("search_parameters") or {})
    expected = {
        "engine": "google_hotels",
        "currency": "MYR",
        "check_in_date": stay.checkin.isoformat(),
        "check_out_date": stay.checkout.isoformat(),
        "adults": str(stay.adults),
        "children": "0",
    }
    if any(str(params.get(k, "")) != str(v) for k, v in expected.items()):
        raise RateLookupError(
            "The returned rates did not match the requested stay or currency."
        )
    try:
        value = data["search_metadata"]["created_at"]
        result = datetime.fromisoformat(
            value.replace(" UTC", "+00:00").replace("Z", "+00:00")
        )
        if result.tzinfo is None:
            raise ValueError("Missing timezone")
        return result.astimezone(timezone.utc)
    except (KeyError, TypeError, ValueError):
        raise RateLookupError(
            "The price source did not supply a valid retrieval timestamp."
        ) from None


def _amount(data, key):
    if not isinstance(data, dict):
        return None
    value = (data or {}).get(key)
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result > 0 else None
    except InvalidOperation:
        return None


def _money(value):
    return float(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def _quote_link(value, key):
    try:
        return canonical_provider_url(value, key)
    except (ValueError, TypeError):
        pass
    try:
        parsed = urlsplit(value or "")
        if (
            parsed.scheme == "https"
            and parsed.hostname == "www.google.com"
            and parsed.path in {"/travel/clk", "/travel/lodging/clk", "/aclk"}
            and not parsed.username
            and not parsed.password
            and parsed.port in {None, 443}
        ):
            query = parse_qs(parsed.query)
            for param in ("pcurl", "adurl"):
                values = query.get(param, [])
                if len(values) == 1:
                    try:
                        return canonical_provider_url(values[0], key)
                    except ValueError:
                        pass
    except (ValueError, TypeError):
        pass
    return None


def _price_rows(data):
    def walk(row, parent=None, *, room=False):
        parent = parent or {}
        # Inherit descriptive context, never another row's amount or booking link.
        context = {
            key: parent[key]
            for key in (
                "source",
                "room_name",
                "num_guests",
                "currency",
                "free_cancellation",
                "free_cancellation_until_date",
                "free_cancellation_until_time",
                "breakfast_included",
            )
            if key in parent
        }
        current = context | row
        if room:
            current["room_name"] = row.get("name") or context.get("room_name")
        for key in ("discount_remarks", "inclusions"):
            current[key] = list(
                dict.fromkeys(_strings(parent.get(key)) + _strings(row.get(key)))
            )
        current["_property_link"] = parent.get("link") or parent.get("_property_link")
        current["_has_discount"] = bool(
            parent.get("_has_discount")
            or current["discount_remarks"]
            or row.get("original_rate_per_night")
            or row.get("original_total_rate")
        )
        yield current
        for child_key in ("rooms", "rates"):
            for child in row.get(child_key, []) or []:
                if isinstance(child, dict):
                    yield from walk(child, current, room=child_key == "rooms")

    for section in ("prices", "featured_prices"):
        for row in data.get(section, []) or []:
            if isinstance(row, dict):
                yield from walk(row)


def _strings(value):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [s.strip() for s in (value or []) if isinstance(s, str) and s.strip()]


def _stay_quote_link(value, key, stay):
    """Preserve promotion/rate parameters verbatim, but reject known stay conflicts."""
    link = _quote_link(value, key)
    if not link:
        return None
    params = {}
    for name, values in parse_qs(urlsplit(link).query).items():
        params.setdefault(name.casefold(), []).extend(values)
    expected = {
        "checkin": stay.checkin.isoformat(),
        "checkout": stay.checkout.isoformat(),
        "checkindate": stay.checkin.isoformat(),
        "checkoutdate": stay.checkout.isoformat(),
        "adults": str(stay.adults),
        "adult": str(stay.adults),
        "group_adults": str(stay.adults),
        "numberofadults": str(stay.adults),
        "rooms": str(stay.rooms),
        "no_rooms": str(stay.rooms),
        "crn": str(stay.rooms),
        "numberofrooms": str(stay.rooms),
        "los": str((stay.checkout - stay.checkin).days),
    }
    for prefix, date in (("ckin", stay.checkin), ("ckout", stay.checkout)):
        for part in ("day", "month", "year"):
            expected[prefix + part] = str(getattr(date, part))
    for name, expected_value in expected.items():
        for value in params.get(name, []):
            if expected_value.isdigit() and value.isdigit():
                value = str(int(value))
            if value != expected_value:
                return None
    return link


def _quote_link_breakdown(
    direct: str, key: str, quoted_total: Decimal
) -> OfferPriceBreakdown | None:
    params = parse_qs(urlsplit(direct).query, keep_blank_values=True)
    currency_keys, total_key, tax_key = {
        "booking": (("selected_currency", "xfc"), "ext_price_total", "ext_price_tax"),
        "agoda": (("Currency", "PartnerCurrency"), "PriceTotal", "PriceTax"),
        "trip": (("curr",), "br", "tf"),
    }[key]
    currencies = [value for name in currency_keys for value in params.get(name, [])]
    if not currencies or any(value.upper() != "MYR" for value in currencies):
        return None
    if key == "trip" and params.get("display") != ["incavg"]:
        return None
    try:
        (total_value,) = params.get(total_key, [])
        (tax_value,) = params.get(tax_key, [])
        (fee_value,) = params.get("PriceFee", ["0"]) if key == "agoda" else ["0"]
        total, tax, fee = map(Decimal, (total_value, tax_value, fee_value))
        if not (total.is_finite() and tax.is_finite() and fee.is_finite()):
            return None
        taxes_and_fees = tax + fee
        if not (
            0 <= taxes_and_fees < total
            and abs(total - quoted_total) <= Decimal("2.00")
        ):
            return None
        return OfferPriceBreakdown(
            base_amount=_money(total - taxes_and_fees),
            taxes_and_fees=_money(taxes_and_fees),
            total_amount=_money(total),
        )
    except (DecimalException, ValueError):
        return None


def _offer(
    row,
    key,
    hotel,
    stay,
    retrieved,
    expires,
    search_id,
    fallback,
    fallback_is_property=False,
):
    if row.get("currency", "MYR") != "MYR":
        return None
    if row.get("num_guests") is not None:
        try:
            if int(row["num_guests"]) < stay.adults:
                return None
        except (TypeError, ValueError):
            return None
    night, total = row.get("rate_per_night") or {}, row.get("total_rate") or {}
    nights = (stay.checkout - stay.checkin).days
    amount = full = None
    taxes = "unknown"
    # Only explicit before/after fields establish tax treatment; `lowest` does not.
    for field, inclusion in (
        ("extracted_after_taxes_fees", "included"),
        ("extracted_before_taxes_fees", "excluded"),
        ("extracted_display_price", "unknown"),
        ("extracted_lowest", "unknown"),
    ):
        amount, full = _amount(night, field), _amount(total, field)
        if amount is not None or full is not None:
            taxes = inclusion
            break
    if amount is None and full is None:
        return None
    if full is not None:
        amount = full / nights
    if stay.max_nightly_myr is not None and amount > stay.max_nightly_myr:
        return None
    breakdown = None
    base, inclusive = _amount(total, "extracted_before_taxes_fees"), _amount(
        total, "extracted_after_taxes_fees"
    )
    if base is not None and inclusive is not None and inclusive >= base:
        breakdown = OfferPriceBreakdown(
            base_amount=_money(base),
            taxes_and_fees=_money(inclusive - base),
            total_amount=_money(inclusive),
        )
    direct = _stay_quote_link(row.get("link"), key, stay)
    quote_breakdown = None
    if direct and breakdown is None and taxes == "unknown" and full is not None:
        quote_breakdown = _quote_link_breakdown(direct, key, full)
        if quote_breakdown is not None:
            breakdown = quote_breakdown
            taxes = "included"
    remarks = _strings(row.get("discount_remarks"))
    conditions = remarks + _strings(row.get("inclusions"))
    has_discount = bool(row.get("_has_discount") or remarks)
    if has_discount and not remarks:
        conditions.append(
            "Discount reported; eligibility and promotion terms were not supplied."
        )
    if row.get("free_cancellation") is True:
        conditions.append("Free cancellation reported; check the provider deadline.")
    if row.get("breakfast_included") is True:
        conditions.append("Breakfast included according to Google Hotels.")
    property_link = _stay_quote_link(row.get("_property_link"), key, stay)
    link_kind = (
        "quote"
        if direct
        else (
            "property" if property_link or fallback_is_property else "provider_search"
        )
    )
    note = {
        "included": "Google Hotels reports taxes and fees included.",
        "excluded": "Google Hotels reports taxes and fees extra.",
        "unknown": "Tax inclusion was not supplied by Google Hotels.",
    }[taxes]
    if quote_breakdown is not None:
        note = "The provider quote link reports taxes and fees included."
    offer = ProviderOffer(
        id=f"{hotel.id}-serpapi-{key}",
        hotel_id=hotel.id,
        provider=NAMES[key],
        price_per_night=_money(amount),
        currency="MYR",
        fee_note=note,
        retrieved_at=retrieved,
        expires_at=expires,
        data_source=SOURCE,
        source_reference=search_id,
        external_url=direct or property_link or fallback,
        is_mock=False,
        tax_inclusion=taxes,
        price_basis="all_rooms_per_night",
        displayed_stay_amount=_money(full) if full is not None else None,
        price_breakdown=breakdown,
        room_name=row.get("room_name"),
        conditions=list(dict.fromkeys(conditions)),
        has_discount=has_discount,
        booking_link_kind=link_kind,
    )
    return offer, direct


def _normalize(
    data, hotel, stay, retrieved, expires, fallback, property_keys=frozenset()
):
    rows = []
    names = {
        "booking.com": "booking",
        "agoda": "agoda",
        "agoda.com": "agoda",
        "trip.com": "trip",
    }
    candidates = {k: [] for k in NAMES}
    property_links = {}
    for item in _price_rows(data):
        key = names.get(str(item.get("source", "")).strip().casefold())
        if key:
            if link := _quote_link(item.get("link"), key):
                property_links.setdefault(key, link)
            try:
                result = _offer(
                    item,
                    key,
                    hotel,
                    stay,
                    retrieved,
                    expires,
                    data.get("search_metadata", {}).get("id"),
                    fallback[key],
                    key in property_keys,
                )
            except (ValueError, TypeError, InvalidOperation):
                # A malformed provider quote must not hide other valid providers.
                continue
            if result:
                candidates[key].append(result)
    for key, name in NAMES.items():
        quotes = candidates[key]
        if quotes:
            # A directly linked quote is actionable; never pair a cheaper row
            # with another room/rate's URL. Keep fallback prices explicitly labelled.
            linked = [q for q in quotes if q[1]]
            eligible = linked or quotes
            complete = [q for q in eligible if q[0].tax_inclusion == "included"]
            offer, direct = min(
                complete or eligible,
                key=lambda q: (
                    q[0].price_per_night,
                    not bool(q[0].room_name),
                    -len(q[0].conditions),
                ),
            )
            destination = str(offer.external_url)
            rows.append(
                ProviderResult(
                    provider=name,
                    status="match",
                    detail="Price observed on Google Hotels via SerpApi. Confirm final availability and terms on the provider.",
                    offer=offer,
                    rate_source="live",
                    listing_url=destination,
                    link_kind=(
                        "property"
                        if offer.booking_link_kind != "provider_search"
                        else "provider_search"
                    ),
                )
            )
        else:
            rows.append(
                ProviderResult(
                    provider=name,
                    status="no_match",
                    detail="Google Hotels returned no rate from this provider for the selected dates and guests. This does not confirm the hotel is sold out. Try other dates or check the provider directly.",
                    listing_url=property_links.get(key) or fallback[key],
                    link_kind=(
                        "property"
                        if key in property_links or key in property_keys
                        else "provider_search"
                    ),
                )
            )
    return rows


def _apply_preferences(rows, stay):
    """Keep genuine rates separate from claims about unverified room preferences."""
    result = []
    for original in rows:
        row = original.model_copy(deep=True)
        row.unverified_filters = sorted(set(row.unverified_filters) & stay.filters)
        if (
            row.offer
            and stay.max_nightly_myr is not None
            and row.offer.price_per_night > stay.max_nightly_myr
        ):
            row.offer = None
            row.rate_source = None
            row.status = "no_match"
            row.detail = "No returned rate is within the selected nightly budget. Increase the budget or change dates."
        elif row.offer and row.unverified_filters:
            row.detail += (
                " Available rate only; these preferences are not confirmed: "
                + ", ".join(tag.replace("_", " ") for tag in row.unverified_filters)
                + ". Confirm them with the provider before booking."
            )
        result.append(row)
    return result


async def compare_google_hotel_offers(cfg, hotel, stay, client):
    property_urls = LISTINGS.get(hotel.id, {})
    fallback = build_booking_links(
        hotel.name,
        hotel.address,
        stay.checkin.isoformat(),
        stay.checkout.isoformat(),
        stay.adults,
        stay.rooms,
        property_urls,
    )

    def unavailable(message, status="error"):
        return [
            ProviderResult(
                provider=name,
                status=status,
                detail=message,
                listing_url=fallback[key],
                link_kind="property" if key in property_urls else "provider_search",
            )
            for key, name in NAMES.items()
        ]

    if not cfg.serpapi_api_key or not cfg.serpapi_api_key.get_secret_value().strip():
        return unavailable(
            "SerpApi is not configured. Add the API key on the backend to load Google Hotels prices.",
            "not_configured",
        )
    if stay.rooms != 1:
        return unavailable(
            "Google Hotels lookup supports one room here. Multi-room pricing must be checked on the provider.",
            "unverified",
        )
    # Preference edits must not suppress genuine quotes or consume another search.
    quote_stay = stay.model_copy(
        update={"filters": set(), "max_nightly_myr": None, "force_refresh": False}
    )
    identity = hashlib.sha256(
        json.dumps(
            [
                hotel.id,
                hotel.name,
                hotel.address,
                getattr(hotel, "latitude", None),
                getattr(hotel, "longitude", None),
            ],
            ensure_ascii=True,
        ).encode()
    ).hexdigest()
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "version": 5,
                "identity": identity,
                "stay": quote_stay.model_dump(mode="json"),
                "currency": "MYR",
                "gl": "my",
                "hl": "en",
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    lock_key = str(cfg.database_path) + cache_key
    lock = _locks.setdefault(lock_key, asyncio.Lock())
    async with lock:
        try:
            cache = await asyncio.to_thread(RateCache, cfg.database_path)
            now = datetime.now(timezone.utc)
            cached = (
                await asyncio.to_thread(cache.get, cache_key, now.timestamp())
                if cfg.serpapi_cache_seconds
                else None
            )
            if cached:
                rows = [ProviderResult.model_validate(r) for r in cached]
                refresh_due = stay.force_refresh and any(
                    row.offer and (now - row.offer.retrieved_at).total_seconds() >= 60
                    for row in rows
                )
                if not refresh_due:
                    for row in rows:
                        if row.offer:
                            row.rate_source = "cached"
                    return _apply_preferences(rows, stay)
            token = await asyncio.to_thread(cache.token, identity, now.timestamp())
            params = {
                "engine": "google_hotels",
                "currency": "MYR",
                "gl": "my",
                "hl": "en",
                "check_in_date": stay.checkin.isoformat(),
                "check_out_date": stay.checkout.isoformat(),
                "adults": stay.adults,
                "children": 0,
                "no_cache": "true",
            }

            async def lookup(use_token):
                data = await _request(
                    client,
                    cfg,
                    params
                    | (
                        {"property_token": use_token}
                        if use_token
                        else {"q": f"{hotel.name}, {hotel.address}"}
                    ),
                )
                if isinstance(data.get("properties"), list):
                    candidate = _select_property(hotel, data["properties"])
                    data = await _request(
                        client,
                        cfg,
                        params | {"property_token": candidate["property_token"]},
                    )
                return data

            async def resolve_details():
                try:
                    data = await lookup(token)
                except RateLookupError as error:
                    if not token or error.status != "unmapped":
                        raise
                    data = None
                if token and not _verified_details(hotel, data):
                    await asyncio.to_thread(cache.forget_token, identity)
                    data = await lookup(None)
                return data

            data = await asyncio.wait_for(resolve_details(), timeout=35)
            if not _verified_details(hotel, data):
                await asyncio.to_thread(cache.forget_token, identity)
                return unavailable(
                    "Google Hotels returned a different or unverified property. No price was attached to this hotel.",
                    "unmapped",
                )
            retrieved = _retrieved_at(data, stay)
            now = datetime.now(timezone.utc)
            expires = retrieved + timedelta(seconds=cfg.serpapi_cache_seconds or 900)
            if retrieved > now + timedelta(seconds=60) or expires <= now:
                return unavailable(
                    "Google Hotels returned outdated pricing. Please retry for current prices."
                )
            if data.get("property_token"):
                await asyncio.to_thread(
                    cache.save_token, identity, data["property_token"], now.timestamp()
                )
            unverified = set(QUALITY_PREFERENCES)
            if not any(
                str(a).casefold() in {"free wi-fi", "free wifi"}
                for a in data.get("amenities", [])
            ):
                unverified.add("free_wifi")
            rows = _normalize(
                data,
                hotel,
                quote_stay,
                retrieved,
                expires,
                fallback,
                property_urls.keys(),
            )
            for row in rows:
                row.unverified_filters = sorted(unverified)
            if cfg.serpapi_cache_seconds:
                # Repeated taps on an empty result should not spend a new credit each time.
                cache_expiry = (
                    expires.timestamp()
                    if any(row.offer for row in rows)
                    else min(expires.timestamp(), now.timestamp() + 60)
                )
                await asyncio.to_thread(
                    cache.put,
                    cache_key,
                    cache_expiry,
                    [row.model_dump(mode="json") for row in rows],
                    now.timestamp(),
                )
            return _apply_preferences(rows, stay)
        except RateLookupError as error:
            return unavailable(str(error), error.status)
        except (
            asyncio.TimeoutError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            sqlite3.Error,
        ):
            return unavailable(
                "Hotel prices are temporarily unavailable. No sample prices were substituted."
            )
