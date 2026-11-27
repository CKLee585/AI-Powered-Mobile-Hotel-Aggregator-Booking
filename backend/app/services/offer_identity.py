"""Refresh a mapped property's current Google identity before looking up rates."""

import asyncio
import sqlite3
from datetime import datetime, timezone
from weakref import WeakValueDictionary

from app.schemas.dashboard import PlaceDetails
from app.services.places import PlaceSearchError
from app.services.provider_offers import OfferProperty
from app.services.rate_cache import RateCache

_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


async def current_offer_identity(cfg, catalog, hotel, places):
    coordinates = catalog.coordinates_for(hotel.id)
    fallback = OfferProperty(
        hotel.id, hotel.name, hotel.address, *(coordinates or (None, None))
    )
    place_id = catalog.place_id_for(hotel.id) or cfg.google_hotel_place_ids.get(
        hotel.id
    )
    if not place_id or places.source_name != "google_places":
        return fallback, None

    lock = _locks.setdefault(f"{cfg.database_path}:{place_id}", asyncio.Lock())
    async with lock:
        try:
            cache = await asyncio.to_thread(RateCache, cfg.database_path)
            now = datetime.now(timezone.utc).timestamp()
            payload = await asyncio.to_thread(cache.identity, place_id, now)
            details = PlaceDetails.model_validate(payload) if payload else None
            if details is None:
                details = await asyncio.wait_for(
                    places.get_identity(place_id), cfg.google_places_timeout_seconds
                )
                if details and details.place_id == place_id:
                    await asyncio.to_thread(
                        cache.save_identity,
                        place_id,
                        details.model_dump(mode="json"),
                        now,
                    )
            if details is None or details.place_id != place_id:
                return fallback, None
            return (
                OfferProperty(
                    hotel.id,
                    details.name,
                    details.address,
                    details.latitude,
                    details.longitude,
                ),
                details.business_status,
            )
        except (PlaceSearchError, asyncio.TimeoutError, sqlite3.Error, ValueError):
            # A temporary identity refresh failure must not disable the existing lookup.
            return fallback, None
