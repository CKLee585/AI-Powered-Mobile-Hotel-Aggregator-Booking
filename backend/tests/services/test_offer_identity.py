import asyncio
import sqlite3
from types import SimpleNamespace

from app.core.config import Settings
from app.schemas.dashboard import PlaceDetails
from app.services.offer_identity import current_offer_identity
from app.services.places import PlaceSearchError


class Catalog:
    def coordinates_for(self, hotel_id):
        return (4.48, 101.37)

    def place_id_for(self, hotel_id):
        return "confirmed-place-id"


class Places:
    source_name = "google_places"

    def __init__(self):
        self.calls = 0

    async def get_identity(self, place_id):
        self.calls += 1
        return PlaceDetails(
            place_id=place_id,
            name="Current Long Hotel Name",
            address="Current Street, Pahang, Malaysia",
            latitude=4.4801,
            longitude=101.3701,
            business_status="OPERATIONAL",
        )


def test_current_mapped_name_address_and_coordinates_replace_stale_lookup_identity(
    tmp_path,
):
    cfg = Settings(_env_file=None, database_path=tmp_path / "test.db")
    hotel = SimpleNamespace(
        id="local-hotel", name="Old Name", address="Approximate Address"
    )
    places = Places()

    async def run():
        first, status = await current_offer_identity(cfg, Catalog(), hotel, places)
        again, _ = await current_offer_identity(cfg, Catalog(), hotel, places)
        assert first == again
        assert first.id == hotel.id
        assert first.name == "Current Long Hotel Name"
        assert first.latitude == 4.4801
        assert status == "OPERATIONAL"

    asyncio.run(run())
    assert places.calls == 1
    with sqlite3.connect(cfg.database_path) as db:
        db.execute("UPDATE price_lookup_identities SET expires_at=0")
    asyncio.run(current_offer_identity(cfg, Catalog(), hotel, places))
    assert places.calls == 2


def test_identity_failure_keeps_existing_catalogue_lookup_without_faking_a_match(
    tmp_path,
):
    cfg = Settings(_env_file=None, database_path=tmp_path / "test.db")
    hotel = SimpleNamespace(
        id="local-hotel", name="Original Hotel", address="Original Address"
    )

    class Failing(Places):
        async def get_identity(self, place_id):
            raise PlaceSearchError("Unavailable")

    identity, status = asyncio.run(
        current_offer_identity(cfg, Catalog(), hotel, Failing())
    )
    assert identity.name == hotel.name and identity.address == hotel.address
    assert status is None


def test_wrong_place_id_is_not_used_or_cached(tmp_path):
    cfg = Settings(_env_file=None, database_path=tmp_path / "test.db")
    hotel = SimpleNamespace(
        id="local-hotel", name="Original Hotel", address="Original Address"
    )

    class Wrong(Places):
        async def get_identity(self, place_id):
            return await super().get_identity("another-place")

    identity, _ = asyncio.run(current_offer_identity(cfg, Catalog(), hotel, Wrong()))
    assert identity.name == hotel.name
    with sqlite3.connect(cfg.database_path) as db:
        assert (
            db.execute("SELECT COUNT(*) FROM price_lookup_identities").fetchone()[0]
            == 0
        )
