"""Short-lived real quotes and validated property tokens, separate from fixtures."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path


class RateCache:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path, timeout=3)) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS serpapi_rate_cache (
                cache_key TEXT PRIMARY KEY, expires_at REAL NOT NULL, payload TEXT NOT NULL
            )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS serpapi_property_tokens (
                identity_key TEXT PRIMARY KEY, expires_at REAL NOT NULL, token TEXT NOT NULL
            )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS provider_property_links (
                identity_key TEXT PRIMARY KEY, expires_at REAL NOT NULL, url TEXT
            )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS price_lookup_identities (
                place_id TEXT PRIMARY KEY, expires_at REAL NOT NULL, payload TEXT NOT NULL
            )"""
            )

    def identity(self, place_id: str, now: float) -> dict | None:
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(
                "DELETE FROM price_lookup_identities WHERE expires_at<=?", (now,)
            )
            row = db.execute(
                "SELECT payload FROM price_lookup_identities WHERE place_id=? AND expires_at>?",
                (place_id, now),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def save_identity(self, place_id: str, payload: dict, now: float):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(
                "DELETE FROM price_lookup_identities WHERE expires_at<=?", (now,)
            )
            db.execute(
                "INSERT OR REPLACE INTO price_lookup_identities VALUES (?,?,?)",
                (place_id, now + 86400, json.dumps(payload, allow_nan=False)),
            )

    def property_link(self, identity: str, now: float):
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            return db.execute(
                "SELECT url FROM provider_property_links WHERE identity_key=? AND expires_at>?",
                (identity, now),
            ).fetchone()

    def save_property_link(self, identity: str, url: str | None, now: float):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(
                "DELETE FROM provider_property_links WHERE expires_at<=?", (now,)
            )
            db.execute(
                "INSERT OR REPLACE INTO provider_property_links VALUES (?,?,?)",
                (identity, now + (30 * 86400 if url else 3600), url),
            )

    def get(self, key: str, now: float) -> list[dict] | None:
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            row = db.execute(
                "SELECT payload FROM serpapi_rate_cache WHERE cache_key=? AND expires_at>?",
                (key, now),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, expires: float, rows: list[dict], now: float):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("DELETE FROM serpapi_rate_cache WHERE expires_at<=?", (now,))
            db.execute(
                "INSERT OR REPLACE INTO serpapi_rate_cache VALUES (?,?,?)",
                (key, expires, json.dumps(rows, allow_nan=False)),
            )

    def token(self, identity: str, now: float) -> str | None:
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            row = db.execute(
                "SELECT token FROM serpapi_property_tokens WHERE identity_key=? AND expires_at>?",
                (identity, now),
            ).fetchone()
        return row[0] if row else None

    def save_token(self, identity: str, token: str, now: float):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(
                "DELETE FROM serpapi_property_tokens WHERE expires_at<=?", (now,)
            )
            db.execute(
                "INSERT OR REPLACE INTO serpapi_property_tokens VALUES (?,?,?)",
                (identity, now + 30 * 86400, token),
            )

    def forget_token(self, identity: str):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute(
                "DELETE FROM serpapi_property_tokens WHERE identity_key=?", (identity,)
            )
