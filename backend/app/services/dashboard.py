"""Compose live Places identity and independently available partner quotes."""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256

import httpx

from app.core.config import Settings
from app.schemas.dashboard import (
    DashboardHotel,
    DashboardProvider,
    DashboardReviews,
    DashboardStay,
    HotelDashboard,
    NormalizedPrice,
)
from app.services.booking_links import PROVIDER_NAMES
from app.services.catalog import HotelCatalog
from app.services.places import PlaceSearchAdapter, PlaceSearchError
from app.services.provider_offers import (
    OfferProperty,
    OfferSearch,
    ProviderResult,
    compare_offers,
)


def normalize_price(row: ProviderResult, stay: OfferSearch) -> NormalizedPrice | None:
    offer = row.offer
    if (
        offer is None
        or offer.is_mock
        or row.rate_source not in {"live", "cached"}
        or offer.retrieved_at is None
        or row.status != "match"
    ):
        return None
    nights = (stay.checkout - stay.checkin).days
    nightly = Decimal(str(offer.price_per_night))
    if offer.price_basis == "per_room_per_night":
        # Multiplication is only valid for quotes whose occupancy was verified.
        if stay.rooms != 1:
            return None
    total = (
        Decimal(str(offer.displayed_stay_amount))
        if offer.displayed_stay_amount is not None
        else nightly * nights
    )

    def money(value: Decimal) -> float:
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    return NormalizedPrice(
        currency=offer.currency,
        nightly_all_rooms=money(total / nights),
        nightly_per_room=money(total / nights / stay.rooms),
        displayed_stay_amount=money(total),
        total_including_taxes=(
            money(total) if offer.tax_inclusion == "included" else None
        ),
        tax_inclusion=offer.tax_inclusion,
        fee_note=offer.fee_note,
        source=row.rate_source,
        retrieved_at=offer.retrieved_at,
        expires_at=offer.expires_at,
        data_source=offer.data_source,
        source_reference=offer.source_reference,
        room_name=offer.room_name,
        conditions=offer.conditions,
        has_discount=offer.has_discount,
        booking_link_kind=offer.booking_link_kind,
        price_breakdown=offer.price_breakdown,
    )


async def build_dashboard(
    place_id: str,
    stay: OfferSearch,
    settings: Settings,
    catalog: HotelCatalog,
    places: PlaceSearchAdapter,
    client: httpx.AsyncClient,
) -> HotelDashboard:
    warnings = []
    local = catalog.find(place_id) or catalog.find_by_place_id(place_id)
    google_id = place_id
    if local and local.id == place_id:
        google_id = catalog.place_id_for(
            local.id
        ) or settings.google_hotel_place_ids.get(local.id)
    details = None
    if google_id and places.source_name == "google_places":
        try:
            details = await asyncio.wait_for(
                places.get_details(google_id), settings.google_places_timeout_seconds
            )
            if details is None:
                warnings.append("Google Places could not find this property.")
        except (PlaceSearchError, asyncio.TimeoutError):
            warnings.append(
                "Google Places is unavailable. Live identity and reviews could not be refreshed."
            )
    else:
        warnings.append(
            "Live Google Places details are not configured for this property."
        )
    now = datetime.now(timezone.utc)
    hotel = None
    reviews = DashboardReviews(status="unavailable")
    if details:
        hotel = DashboardHotel(
            **details.model_dump(exclude={"reviews"}),
            local_hotel_id=local.id if local else None,
            source="google_places",
            retrieved_at=now,
        )
        reviews = DashboardReviews(
            status="live" if details.reviews else "empty",
            items=details.reviews,
            retrieved_at=now,
            returned_count=len(details.reviews),
        )
    elif local:
        hotel = DashboardHotel(
            place_id=google_id,
            local_hotel_id=local.id,
            name=local.name,
            address=local.address,
            rating=local.rating or None,
            source="local_catalog",
        )
        warnings.append(
            "Local catalogue identity is shown and may be outdated. Reviews are not cached or invented."
        )

    providers = []
    if hotel:
        record_id = (
            local.id if local else "place-" + sha256(place_id.encode()).hexdigest()[:16]
        )
        coordinates = catalog.coordinates_for(local.id) if local else None
        record = OfferProperty(
            id=record_id,
            name=hotel.name,
            address=hotel.address,
            latitude=(
                hotel.latitude
                if hotel.latitude is not None
                else (coordinates[0] if coordinates else None)
            ),
            longitude=(
                hotel.longitude
                if hotel.longitude is not None
                else (coordinates[1] if coordinates else None)
            ),
        )
        # Google and OTA IDs are unrelated. Only explicit mappings may join them.
        mapped_settings = settings.model_copy(
            update={
                "provider_hotel_ids": settings.provider_hotel_ids
                | {
                    record_id: settings.provider_hotel_ids.get(record_id)
                    or settings.provider_hotel_ids.get(google_id, {}),
                },
                "provider_property_urls": settings.provider_property_urls
                | {
                    record_id: settings.provider_property_urls.get(record_id)
                    or settings.provider_property_urls.get(google_id, {}),
                },
            }
        )
        rows = await compare_offers(mapped_settings, record, stay, client)
        for row in rows:
            providers.append(
                DashboardProvider(
                    provider=row.provider,
                    status=row.status,
                    detail=row.detail,
                    redirect_url=row.listing_url,
                    link_kind=row.link_kind,
                    price=normalize_price(row, stay),
                    unverified_filters=row.unverified_filters,
                )
            )
        if any(row.price is None for row in providers):
            warnings.append(
                "Some live prices are unavailable. Open the provider to check availability and final charges."
            )
        if any(row.unverified_filters for row in providers if row.price):
            warnings.append(
                "Available rates do not confirm every stay preference. Check the listed unverified preferences on the provider."
            )
    else:
        providers = [
            DashboardProvider(
                provider=name,
                status="unavailable",
                detail="Hotel identity is unavailable. Retry before choosing a provider.",
            )
            for name in PROVIDER_NAMES.values()
        ]
    return HotelDashboard(
        status="unavailable" if hotel is None else "partial" if warnings else "ok",
        hotel=hotel,
        stay=DashboardStay(
            checkin=stay.checkin,
            checkout=stay.checkout,
            nights=(stay.checkout - stay.checkin).days,
            adults=stay.adults,
            rooms=stay.rooms,
        ),
        reviews=reviews,
        providers=providers,
        warnings=warnings,
    )
