import hashlib
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Iterator, Sequence

from app.schemas import HotelRecord, ProviderOffer
from app.services.places import PlaceCandidate


@dataclass(frozen=True, slots=True)
class CachedHotelMatch:
    hotel: HotelRecord
    query_relevance: float


class HotelCatalog:
    """Reads curated fixtures and persists validated Google Places discoveries."""

    def __init__(self, database_path: Path | None = None) -> None:
        self._database_path = database_path or (
            Path(__file__).resolve().parents[1] / "data" / "herewego.db"
        )
        if not self._database_path.is_file():
            raise FileNotFoundError(
                f"Hotel database not found at {self._database_path}. "
                "Run scripts/prepare_dataset.py first."
            )
        self._write_lock = RLock()
        self._ensure_discovery_schema()
        self._hotels = self._load_hotels()

    @property
    def hotels(self) -> tuple[HotelRecord, ...]:
        return self._hotels

    def find(self, hotel_id: str) -> HotelRecord | None:
        return next((hotel for hotel in self._hotels if hotel.id == hotel_id), None)

    def offers_for(self, hotel_id: str) -> tuple[ProviderOffer, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT offer_id, hotel_id, provider, price_per_night, currency,
                       fee_note, retrieved_at, external_url, is_mock
                FROM provider_offers
                WHERE hotel_id = ?
                ORDER BY price_per_night ASC, provider ASC
                """,
                (hotel_id,),
            ).fetchall()

        return tuple(
            ProviderOffer(
                id=row["offer_id"],
                hotel_id=row["hotel_id"],
                provider=row["provider"],
                price_per_night=row["price_per_night"],
                currency=row["currency"],
                fee_note=row["fee_note"],
                retrieved_at=row["retrieved_at"],
                external_url=row["external_url"],
                is_mock=bool(row["is_mock"]),
            )
            for row in rows
        )

    def cached_search(
        self,
        query: str,
        limit: int,
    ) -> tuple[CachedHotelMatch, ...]:
        normalized_query = _normalize(query)
        if not normalized_query:
            return ()

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT hotel_id, query_relevance
                FROM place_search_cache
                WHERE normalized_query = ?
                ORDER BY result_rank ASC
                LIMIT ?
                """,
                (normalized_query, limit),
            ).fetchall()

        hotels_by_id = {hotel.id: hotel for hotel in self._hotels}
        return tuple(
            CachedHotelMatch(
                hotel=hotels_by_id[row["hotel_id"]],
                query_relevance=row["query_relevance"],
            )
            for row in rows
            if row["hotel_id"] in hotels_by_id
        )

    def save_place_search(
        self,
        query: str,
        places: Sequence[PlaceCandidate],
        *,
        source_name: str,
    ) -> int:
        """Persist safe hotel identities and cache their order for this query."""
        normalized_query = _normalize(query)
        if not normalized_query or source_name != "google_places":
            return 0

        valid_places = [place for place in places if _is_cacheable_hotel(place)]
        if not valid_places:
            return 0

        now = datetime.now(timezone.utc).isoformat()
        saved_hotel_ids: list[tuple[str, float]] = []
        seen_hotel_ids: set[str] = set()

        with self._write_lock, self._connect(read_only=False) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM place_search_cache WHERE normalized_query = ?",
                (normalized_query,),
            )

            for place in valid_places:
                hotel_id = self._upsert_discovered_hotel(
                    connection,
                    place,
                    source_name=source_name,
                    now=now,
                )
                if hotel_id in seen_hotel_ids:
                    continue
                seen_hotel_ids.add(hotel_id)
                saved_hotel_ids.append((hotel_id, place.query_relevance))

            for rank, (hotel_id, relevance) in enumerate(saved_hotel_ids, start=1):
                connection.execute(
                    """
                    INSERT INTO place_search_cache (
                        normalized_query, hotel_id, result_rank,
                        query_relevance, cached_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        normalized_query,
                        hotel_id,
                        rank,
                        min(max(relevance, 0), 1),
                        now,
                    ),
                )

            connection.commit()
            self._hotels = self._load_hotels(connection)

        return len(saved_hotel_ids)

    def _upsert_discovered_hotel(
        self,
        connection: sqlite3.Connection,
        place: PlaceCandidate,
        *,
        source_name: str,
        now: str,
    ) -> str:
        source_row = connection.execute(
            """
            SELECT hotel_id
            FROM discovered_hotels
            WHERE source_name = ? AND external_place_id = ?
            """,
            (source_name, place.place_id),
        ).fetchone()
        normalized_name = _normalize(place.name)
        rating = min(max(place.rating or 0, 0), 5)

        if source_row is not None:
            hotel_id = source_row["hotel_id"]
            connection.execute(
                """
                UPDATE discovered_hotels
                SET canonical_name = ?, normalized_name = ?,
                    formatted_address = ?, rating = ?, last_seen_at = ?
                WHERE hotel_id = ?
                """,
                (
                    place.name.strip(),
                    normalized_name,
                    place.formatted_address.strip(),
                    rating,
                    now,
                    hotel_id,
                ),
            )
            return hotel_id

        curated_row = connection.execute(
            "SELECT hotel_id FROM hotels WHERE normalized_name = ?",
            (normalized_name,),
        ).fetchone()
        if curated_row is not None:
            return str(curated_row["hotel_id"])

        hotel_id = _discovered_hotel_id(place)
        connection.execute(
            """
            INSERT INTO discovered_hotels (
                hotel_id, source_name, external_place_id, canonical_name,
                normalized_name, formatted_address, rating,
                first_seen_at, last_seen_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                hotel_id,
                source_name,
                place.place_id,
                place.name.strip(),
                normalized_name,
                place.formatted_address.strip(),
                rating,
                now,
                now,
            ),
        )
        return hotel_id

    def _load_hotels(
        self,
        existing_connection: sqlite3.Connection | None = None,
    ) -> tuple[HotelRecord, ...]:
        if existing_connection is not None:
            return self._read_hotels(existing_connection)
        with self._connect() as connection:
            return self._read_hotels(connection)

    def _read_hotels(
        self,
        connection: sqlite3.Connection,
    ) -> tuple[HotelRecord, ...]:
        hotel_rows = connection.execute(
            """
            SELECT hotel_id, canonical_name, street_address, city, state,
                   rating
            FROM hotels
            ORDER BY canonical_name ASC
            """
        ).fetchall()
        alias_rows = connection.execute(
            """
            SELECT hotel_id, normalized_alias
            FROM hotel_aliases
            ORDER BY hotel_id, normalized_alias
            """
        ).fetchall()
        tag_rows = connection.execute(
            """
            SELECT hotel_id, tag
            FROM hotel_tags
            ORDER BY hotel_id, tag
            """
        ).fetchall()
        discovered_rows = connection.execute(
            """
            SELECT hotel_id, canonical_name, formatted_address, rating
            FROM discovered_hotels
            ORDER BY canonical_name ASC
            """
        ).fetchall()

        aliases: dict[str, list[str]] = {}
        for row in alias_rows:
            aliases.setdefault(row["hotel_id"], []).append(row["normalized_alias"])

        tags: dict[str, list[str]] = {}
        for row in tag_rows:
            tags.setdefault(row["hotel_id"], []).append(row["tag"])

        curated_hotels = tuple(
            HotelRecord(
                id=row["hotel_id"],
                name=row["canonical_name"],
                address=_join_address(
                    row["street_address"],
                    row["city"],
                    row["state"],
                ),
                rating=row["rating"],
                tags=tags.get(row["hotel_id"], []),
                search_aliases=aliases.get(row["hotel_id"], []),
            )
            for row in hotel_rows
        )
        discovered_hotels = tuple(
            HotelRecord(
                id=row["hotel_id"],
                name=row["canonical_name"],
                address=row["formatted_address"],
                rating=row["rating"],
                tags=[],
                search_aliases=[],
            )
            for row in discovered_rows
        )
        return curated_hotels + discovered_hotels

    def _ensure_discovery_schema(self) -> None:
        with self._connect(read_only=False) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS discovered_hotels (
                    hotel_id TEXT PRIMARY KEY,
                    source_name TEXT NOT NULL,
                    external_place_id TEXT NOT NULL,
                    canonical_name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    formatted_address TEXT NOT NULL,
                    rating REAL NOT NULL CHECK (rating BETWEEN 0 AND 5),
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE (source_name, external_place_id)
                );

                CREATE TABLE IF NOT EXISTS place_search_cache (
                    normalized_query TEXT NOT NULL,
                    hotel_id TEXT NOT NULL,
                    result_rank INTEGER NOT NULL CHECK (result_rank > 0),
                    query_relevance REAL NOT NULL CHECK (
                        query_relevance BETWEEN 0 AND 1
                    ),
                    cached_at TEXT NOT NULL,
                    PRIMARY KEY (normalized_query, hotel_id),
                    UNIQUE (normalized_query, result_rank)
                );

                CREATE INDEX IF NOT EXISTS idx_discovered_hotels_name
                ON discovered_hotels(normalized_name);

                CREATE INDEX IF NOT EXISTS idx_place_search_cache_query
                ON place_search_cache(normalized_query, result_rank);
                """
            )
            connection.commit()

    @contextmanager
    def _connect(
        self,
        *,
        read_only: bool = True,
    ) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        if read_only:
            connection.execute("PRAGMA query_only = ON")
        try:
            yield connection
        finally:
            connection.close()


def _join_address(*parts: str) -> str:
    unique_parts: list[str] = []
    seen: set[str] = set()
    for part in parts:
        key = part.strip().casefold()
        if key and key not in seen:
            unique_parts.append(part.strip())
            seen.add(key)
    return ", ".join(unique_parts)


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.lower()).strip()


def _discovered_hotel_id(place: PlaceCandidate) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _normalize(place.name)).strip("-")
    digest = hashlib.sha256(place.place_id.encode("utf-8")).hexdigest()[:10]
    return f"google-{slug[:48]}-{digest}"


def _is_cacheable_hotel(place: PlaceCandidate) -> bool:
    lodging_types = {
        "bed_and_breakfast",
        "guest_house",
        "hostel",
        "hotel",
        "lodging",
        "motel",
        "resort_hotel",
    }
    has_valid_identity = bool(
        place.place_id.strip()
        and len(place.name.strip()) >= 2
        and len(place.formatted_address.strip()) >= 4
    )
    has_lodging_type = not place.types or bool(
        lodging_types.intersection(place.types)
    )
    return has_valid_identity and has_lodging_type
