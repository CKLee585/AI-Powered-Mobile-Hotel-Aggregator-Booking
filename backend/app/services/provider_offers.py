"""Compare one confirmed property across partner availability APIs."""

import asyncio
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

import httpx
from pydantic import Field, model_validator

from app.core.config import Settings
from app.services.booking_links import (
    build_booking_links,
    resolve_stay_dates,
    trusted_provider_url,
)
from app.schemas.hotel import (
    HotelRecord,
    ProviderOffer,
    StayQualityFilter,
    StrictModel,
    SearchQuery,
)


class OfferSearch(StrictModel):
    source: Literal["live"] = "live"
    force_refresh: bool = False
    checkin: date
    checkout: date
    adults: int = Field(default=2, ge=1, le=4)
    rooms: int = Field(default=1, ge=1, le=4)
    filters: set[StayQualityFilter | Literal["free_wifi"]] = Field(default_factory=set)
    max_nightly_myr: int | None = Field(default=None, ge=1, le=100000)

    @model_validator(mode="after")
    def check_stay(self):
        if self.rooms > self.adults:
            raise ValueError("Each room needs at least one adult.")
        resolve_stay_dates(self.checkin.isoformat(), self.checkout.isoformat())
        if ("budget_friendly" in self.filters) != (self.max_nightly_myr is not None):
            raise ValueError("Budget-friendly needs a nightly MYR limit.")
        return self


class DirectOfferSearch(OfferSearch):
    query: str = Field(min_length=2, max_length=120)

    @model_validator(mode="after")
    def check_query(self):
        SearchQuery(query=self.query)
        return self


class ProviderResult(StrictModel):
    provider: str
    status: Literal[
        "match", "no_match", "unverified", "not_configured", "unmapped", "error"
    ]
    detail: str
    offer: ProviderOffer | None = None
    rate_source: Literal["live", "cached", "sandbox", "sample"] | None = None
    listing_url: str | None = None
    link_kind: Literal["property", "provider_search"] = "property"
    unverified_filters: list[str] = Field(default_factory=list)
    resolved_hotel_name: str | None = None
    identity_notice: str | None = None

    @model_validator(mode="after")
    def require_live_provenance(self):
        if self.offer is not None and (
            self.status != "match"
            or self.rate_source not in {"live", "cached"}
            or self.offer.is_mock
            or self.offer.retrieved_at is None
            or (
                (
                    self.rate_source == "cached"
                    or self.offer.data_source == "google_hotels_serpapi"
                )
                and (
                    self.offer.expires_at is None
                    or self.offer.expires_at.tzinfo is None
                    or self.offer.expires_at <= datetime.now(timezone.utc)
                )
            )
        ):
            self.offer = None
            self.rate_source = None
            self.status = "unverified"
            self.detail = (
                "No verified live rate was returned. Check the provider website."
            )
        return self


@dataclass(frozen=True)
class OfferProperty:
    """Identity supplied by Places or a catalogue, without catalogue field limits."""

    id: str
    name: str
    address: str
    latitude: float | None = None
    longitude: float | None = None


class DirectOfferResults(StrictModel):
    hotel_name: str | None
    hotel_id: str | None
    providers: list[ProviderResult]


NAMES = {"booking": "Booking.com", "agoda": "Agoda", "trip": "Trip.com"}
DOMAINS = {"booking": "booking.com", "agoda": "agoda.com", "trip": "trip.com"}
LISTINGS = json.loads(
    (Path(__file__).resolve().parents[1] / "data/provider_listings.json").read_text()
)
NO_MATCH = "No offer matches this stay and the selected filters."


def _result(key, status, message, offer=None):
    return ProviderResult(
        provider=NAMES[key],
        status=status,
        detail=message,
        offer=offer,
        rate_source="live" if offer is not None else None,
    )


def _attach_link(row, key, query, stay, hotel=None, property_urls=None):
    direct = {}
    listing = (property_urls or {}).get(key) or (
        LISTINGS.get(hotel.id, {}).get(key) if hotel else None
    )
    if listing:
        try:
            direct[key] = trusted_provider_url(listing, key)
        except ValueError:
            pass
    if row.offer is not None and not row.offer.is_mock:
        try:
            direct[key] = trusted_provider_url(str(row.offer.external_url), key)
        except ValueError:
            # Keep a safe listing/search fallback if the partner uses another host.
            pass
    row.listing_url = build_booking_links(
        hotel.name if hotel else query,
        hotel.address if hotel else "",
        stay.checkin.isoformat(),
        stay.checkout.isoformat(),
        stay.adults,
        stay.rooms,
        direct,
    )[key]
    row.link_kind = "property" if key in direct else "provider_search"


def unresolved_offers(request: DirectOfferSearch) -> list[ProviderResult]:
    rows = []
    for key in NAMES:
        row = _result(
            key, "unmapped", "No unique hotel match. Search using the name you entered."
        )
        _attach_link(row, key, request.query, request)
        rows.append(row)
    return rows


def _safe_url(url, domain):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or parts.username
        or parts.password
        or not (host == domain or host.endswith("." + domain))
    ):
        raise ValueError("Invalid provider URL")
    return url


def _price(amount, currency):
    number = float(amount)
    if currency != "MYR" or not isfinite(number) or number <= 0:
        raise ValueError("Invalid MYR rate")
    return number


def _offer(
    key,
    hotel_id,
    amount,
    note,
    url,
    *,
    taxes="unknown",
    basis="per_room_per_night",
    total=None,
):
    return ProviderOffer(
        id=f"{hotel_id}-{key}",
        hotel_id=hotel_id,
        provider=NAMES[key],
        price_per_night=round(amount, 2),
        currency="MYR",
        fee_note=note,
        retrieved_at=datetime.now(timezone.utc),
        is_mock=False,
        external_url=_safe_url(url, DOMAINS[key]),
        tax_inclusion=taxes,
        price_basis=basis,
        displayed_stay_amount=total,
    )


async def _booking(client, cfg, hotel_id, pid, stay):
    filters = {}
    if stay.max_nightly_myr is not None:
        filters["price"] = {"maximum": stay.max_nightly_myr}
    facilities = [
        value
        for tag, value in (
            ("non_smoking", cfg.booking_non_smoking_facility_id),
            ("family_friendly", cfg.booking_family_rooms_facility_id),
            ("free_wifi", cfg.booking_free_wifi_facility_id),
        )
        if tag in stay.filters and value
    ]
    if facilities:
        filters["accommodation_facilities"] = facilities
    host = "demandapi-sandbox" if cfg.booking_sandbox else "demandapi"
    response = await client.post(
        f"https://{host}.booking.com/3.2/accommodations/search",
        headers={
            "Authorization": f"Bearer {cfg.booking_token.get_secret_value()}",
            "X-Affiliate-Id": cfg.booking_affiliate_id,
        },
        json={
            "booker": {"country": "my", "platform": "android"},
            "checkin": stay.checkin.isoformat(),
            "checkout": stay.checkout.isoformat(),
            "accommodations": [pid],
            "currency": "MYR",
            "guests": {"number_of_adults": stay.adults, "number_of_rooms": stay.rooms},
            "filters": filters,
        },
    )
    rows = response.raise_for_status().json()["data"]
    for row in rows:
        if row["id"] == pid:
            total = _price(
                row["price"]["display"]["booker_currency"], row["currency"]["booker"]
            )
            return [
                _offer(
                    "booking",
                    hotel_id,
                    total / (stay.checkout - stay.checkin).days,
                    f"Displayed stay price MYR {total:.2f}. Additional charges may apply.",
                    row["url"],
                    basis="all_rooms_per_night",
                    total=total,
                )
            ]
    return []


async def _agoda(client, cfg, hotel_id, pid, stay):
    response = await client.post(
        _safe_url(cfg.agoda_endpoint, "agoda.com"),
        headers={
            "Authorization": f"{cfg.agoda_site_id}:{cfg.agoda_key.get_secret_value()}",
            "Accept-Encoding": "gzip, deflate",
        },
        json={
            "criteria": {
                "checkInDate": stay.checkin.isoformat(),
                "checkOutDate": stay.checkout.isoformat(),
                "hotelId": [pid],
                "additional": {
                    "currency": "MYR",
                    "language": "en-us",
                    "occupancy": {"numberOfAdult": stay.adults, "numberOfChildren": 0},
                },
            }
        },
    )
    data = response.raise_for_status().json()
    if error := data.get("error"):
        if str(error.get("id")) == "911":
            return []
        raise ValueError("Agoda returned an error")
    return [
        _offer(
            "agoda",
            hotel_id,
            _price(row["dailyRate"], row["currency"]),
            "Daily rate excludes taxes and fees.",
            row["landingURL"],
            taxes="excluded",
        )
        for row in data["results"]
        if row["hotelId"] == pid
        and ("free_wifi" not in stay.filters or row.get("freeWifi") is True)
    ]


async def _trip(client, cfg, hotel_id, pid, stay):
    uid = uuid4().hex
    code = cfg.trip_icode.get_secret_value()
    signature = (
        f"aid={cfg.trip_aid}&sid={cfg.trip_sid}&userkey="
        f"{cfg.trip_user_key.get_secret_value()}&icode={code}&uuid={uid}"
    )
    response = await client.post(
        "https://openservice.ctrip.com/openservice/serviceproxy.ashx",
        params={
            "e": "r6",
            "aid": cfg.trip_aid,
            "sid": cfg.trip_sid,
            "icode": code,
            "uuid": uid,
            "token": sha256(signature.encode()).hexdigest(),
        },
        json={
            "CheckInTime": stay.checkin.isoformat(),
            "CheckOuttime": stay.checkout.isoformat(),
            "HotelIDs": [pid],
            "Language": "en_MY",
            "Currency": "MYR",
            "QueryType": "List",
            "Adults": stay.adults,
            "ChildRen": [],
            "UserIPCountryCode": "MY",
            "POS": "MY",
            "Device": "Mobile",
            "AllianceID": cfg.trip_aid,
            "SID": cfg.trip_sid,
            "QueryKey": uid,
        },
    )
    data = response.raise_for_status().json()
    if data["ResponseStatus"]["Ack"] != "Success" or data["ResponseStatus"].get(
        "Errors"
    ):
        raise ValueError("Trip.com returned an error")
    offers = []
    for hotel in data["DataResponse"]["Hotel"]:
        if hotel["HotelID"] != pid or hotel["Hotel_Availability"] != "Available":
            continue
        for room in hotel["SubRoom"]:
            if "non_smoking" in stay.filters and str(room.get("IsSmoking")) != "0":
                continue
            if "free_wifi" in stay.filters and not any(
                item.get("type") == "FreeWifi" and str(item.get("Value")) == "1"
                for item in room.get("Inclusions", [])
            ):
                continue
            rates = room["RoomRates"]
            price = _price(rates["Price"], rates["Currency"])
            url = _safe_url(room["BookURL"], "trip.com")
            params = urlencode(
                {
                    "pri": rates["BasePrice"],
                    "tf": rates["TaxFee"],
                    "curr": "MYR",
                    "display": "incavg",
                    "ouid": uuid4().hex,
                }
            )
            link = urlsplit(url)
            url = link._replace(
                query="&".join(filter(None, (link.query, params)))
            ).geturl()
            offers.append(
                _offer(
                    "trip",
                    hotel_id,
                    price,
                    "Includes taxes and fees.",
                    url,
                    taxes="included",
                )
            )
    return offers


async def compare_offers(
    cfg: Settings,
    hotel: HotelRecord | OfferProperty,
    stay: OfferSearch,
    client: httpx.AsyncClient,
) -> list[ProviderResult]:
    """Keep provider failures isolated and only expose offers matching every filter."""
    if cfg.hotel_rates_source == "serpapi":
        from app.services.serpapi_hotels import compare_google_hotel_offers

        return await compare_google_hotel_offers(cfg, hotel, stay, client)
    ids = cfg.provider_hotel_ids.get(hotel.id, {})
    credentials = {
        "booking": cfg.booking_affiliate_id and cfg.booking_token,
        "agoda": cfg.agoda_site_id and cfg.agoda_key and cfg.agoda_endpoint,
        "trip": cfg.trip_aid
        and cfg.trip_sid is not None
        and cfg.trip_user_key
        and cfg.trip_icode,
    }
    supported = {
        "booking": {"budget_friendly"},
        "trip": {"budget_friendly", "non_smoking", "free_wifi"},
        "agoda": {"budget_friendly", "free_wifi"},
    }
    if cfg.booking_family_rooms_facility_id:
        supported["booking"].add("family_friendly")
    if cfg.booking_non_smoking_facility_id:
        supported["booking"].add("non_smoking")
    if cfg.booking_free_wifi_facility_id:
        supported["booking"].add("free_wifi")
    adapters = {"booking": _booking, "agoda": _agoda, "trip": _trip}

    async def search(key):
        if not credentials[key]:
            return _result(key, "not_configured", "Partner access is not configured.")
        if key == "booking" and cfg.booking_sandbox:
            return _result(
                key,
                "unverified",
                "Only test access is configured. Live provider access is required for prices.",
            )
        if stay.rooms != 1 and key in {"agoda", "trip"}:
            return _result(
                key,
                "unverified",
                "Multi-room rates are not supported by this adapter. Check on the provider.",
            )
        if ids.get(key, 0) <= 0:
            return _result(key, "unmapped", "This hotel has no verified provider ID.")
        missing = stay.filters - supported[key]
        if missing:
            names = ", ".join(tag.replace("_", " ") for tag in sorted(missing))
            return _result(key, "unverified", f"This provider cannot verify: {names}.")
        try:
            offers = await asyncio.wait_for(
                adapters[key](client, cfg, hotel.id, ids[key], stay), timeout=8
            )
            return _select(
                key,
                offers,
                stay,
                "Provider rate for the selected stay.",
            )
        except (
            asyncio.TimeoutError,
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            return _result(key, "error", "Provider rate unavailable. Try again later.")

    rows = await asyncio.gather(*(search(key) for key in NAMES))
    for key, row in zip(NAMES, rows):
        _attach_link(
            row,
            key,
            f"{hotel.name}, {hotel.address}",
            stay,
            hotel,
            cfg.provider_property_urls.get(hotel.id),
        )
    return rows


def _select(key, offers, stay, description):
    eligible = [
        offer
        for offer in offers
        if not offer.is_mock
        and offer.retrieved_at is not None
        and offer.currency == "MYR"
        and (
            stay.max_nightly_myr is None
            or offer.price_per_night <= stay.max_nightly_myr
        )
    ]
    if not eligible:
        return _result(key, "no_match", NO_MATCH)
    result = _result(
        key, "match", description, min(eligible, key=lambda o: o.price_per_night)
    )
    return result
