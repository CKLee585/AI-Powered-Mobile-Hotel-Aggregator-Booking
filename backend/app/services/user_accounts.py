"""SQLite-backed user accounts, salted PBKDF2 authentication, and per-user library."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3

PBKDF2_ITERATIONS = 200_000
SESSION_TTL_DAYS = 30
MAX_RECENT_PER_USER = 10
MAX_SCANS_PER_USER = 30


class AccountExistsError(ValueError):
    """Raised when registering an email address that already has an account."""


class InvalidCredentialsError(ValueError):
    """Raised when login credentials do not match any stored user."""


class InvalidSessionError(ValueError):
    """Raised when a bearer token is missing, revoked, or expired."""


@dataclass(frozen=True)
class AuthenticatedUser:
    id: int
    name: str
    email: str
    is_guest: bool = False


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _hash_password(password: str, salt_hex: str) -> str:
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        PBKDF2_ITERATIONS,
    )
    return derived.hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class UserAccountStore:
    """Manages SQLite user authentication and strictly isolated per-user libraries."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_guest INTEGER NOT NULL DEFAULT 0,
                    guest_key_hash TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_saved_hotels (
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    hotel_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    address TEXT NOT NULL,
                    rating REAL NOT NULL DEFAULT 0.0,
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, hotel_id)
                );

                CREATE TABLE IF NOT EXISTS user_recent_hotels (
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    hotel_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    address TEXT NOT NULL,
                    rating REAL NOT NULL DEFAULT 0.0,
                    viewed_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, hotel_id)
                );

                CREATE TABLE IF NOT EXISTS user_scan_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    hotel_id TEXT,
                    label TEXT NOT NULL,
                    scanned_at TEXT NOT NULL,
                    matches INTEGER NOT NULL,
                    source TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_saved_user ON user_saved_hotels(user_id, saved_at DESC);
                CREATE INDEX IF NOT EXISTS idx_recent_user ON user_recent_hotels(user_id, viewed_at DESC);
                CREATE INDEX IF NOT EXISTS idx_scans_user ON user_scan_history(user_id, id DESC);
                """
            )
            # Safe idempotent migration for databases created before guest support.
            columns = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "is_guest" not in columns:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN is_guest INTEGER NOT NULL DEFAULT 0"
                )
            if "guest_key_hash" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN guest_key_hash TEXT")
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_users_guest_key
                ON users(guest_key_hash)
                WHERE guest_key_hash IS NOT NULL
                """
            )

    def _issue_session(self, conn: sqlite3.Connection, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        now = _utc_now()
        expires = now + timedelta(days=SESSION_TTL_DAYS)
        conn.execute(
            "INSERT INTO user_sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (_hash_token(token), user_id, _iso(now), _iso(expires)),
        )
        return token

    def create_user(
        self, *, name: str, email: str, password: str
    ) -> tuple[AuthenticatedUser, str]:
        normalized_email = email.strip().lower()
        if normalized_email == "guest@local" or normalized_email.endswith("@guest.local"):
            raise ValueError("Reserved guest address cannot be used.")
        clean_name = name.strip()
        salt_hex = secrets.token_hex(16)
        password_hash = _hash_password(password, salt_hex)
        now = _iso(_utc_now())

        with self._connect() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO users (email, name, password_salt, password_hash, is_guest, guest_key_hash, created_at)
                    VALUES (?, ?, ?, ?, 0, NULL, ?)
                    """,
                    (normalized_email, clean_name, salt_hex, password_hash, now),
                )
            except sqlite3.IntegrityError as exc:
                raise AccountExistsError(
                    "An account with this email address already exists."
                ) from exc
            user_id = int(cursor.lastrowid)
            token = self._issue_session(conn, user_id)
            return (
                AuthenticatedUser(
                    id=user_id,
                    name=clean_name,
                    email=normalized_email,
                    is_guest=False,
                ),
                token,
            )

    def create_or_resume_guest(
        self, *, guest_key: str | None = None
    ) -> tuple[AuthenticatedUser, str, str]:
        """Creates a new isolated guest SQLite account or resumes the caller's own guest account."""
        cleaned_key = guest_key.strip() if guest_key else ""
        with self._connect() as conn:
            if len(cleaned_key) >= 16:
                row = conn.execute(
                    """
                    SELECT id, name, email
                    FROM users
                    WHERE guest_key_hash = ? AND is_guest = 1
                    """,
                    (_hash_token(cleaned_key),),
                ).fetchone()
                if row is not None:
                    user = AuthenticatedUser(
                        id=int(row["id"]),
                        name=str(row["name"]),
                        email=str(row["email"]),
                        is_guest=True,
                    )
                    token = self._issue_session(conn, user.id)
                    return user, token, cleaned_key

            new_guest_key = secrets.token_urlsafe(32)
            guest_key_hash = _hash_token(new_guest_key)
            guest_email = f"guest-{secrets.token_hex(8)}@guest.local"
            salt_hex = secrets.token_hex(16)
            # Store a salted PBKDF2 hash of an unguessable random secret; password login is also blocked.
            password_hash = _hash_password(secrets.token_urlsafe(32), salt_hex)
            now = _iso(_utc_now())
            cursor = conn.execute(
                """
                INSERT INTO users (email, name, password_salt, password_hash, is_guest, guest_key_hash, created_at)
                VALUES (?, 'Guest', ?, ?, 1, ?, ?)
                """,
                (guest_email, salt_hex, password_hash, guest_key_hash, now),
            )
            user_id = int(cursor.lastrowid)
            token = self._issue_session(conn, user_id)
            return (
                AuthenticatedUser(
                    id=user_id,
                    name="Guest",
                    email=guest_email,
                    is_guest=True,
                ),
                token,
                new_guest_key,
            )

    def authenticate(self, *, email: str, password: str) -> tuple[AuthenticatedUser, str]:
        normalized_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, email, password_salt, password_hash, is_guest FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
            if row is None or bool(row["is_guest"]):
                raise InvalidCredentialsError("Invalid email address or password.")
            candidate_hash = _hash_password(password, str(row["password_salt"]))
            if not hmac.compare_digest(candidate_hash, str(row["password_hash"])):
                raise InvalidCredentialsError("Invalid email address or password.")
            user = AuthenticatedUser(
                id=int(row["id"]),
                name=str(row["name"]),
                email=str(row["email"]),
                is_guest=False,
            )
            token = self._issue_session(conn, user.id)
            return user, token

    def resolve_session(self, token: str) -> AuthenticatedUser:
        cleaned = token.strip()
        if not cleaned:
            raise InvalidSessionError("Authentication required.")
        token_hash = _hash_token(cleaned)
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.name, u.email, u.is_guest, s.expires_at
                FROM user_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                raise InvalidSessionError("Session is invalid or signed out.")
            expires_at = datetime.fromisoformat(str(row["expires_at"]))
            if expires_at <= _utc_now():
                conn.execute(
                    "DELETE FROM user_sessions WHERE token_hash = ?",
                    (token_hash,),
                )
                raise InvalidSessionError("Session expired. Please sign in again.")
            return AuthenticatedUser(
                id=int(row["id"]),
                name=str(row["name"]),
                email=str(row["email"]),
                is_guest=bool(row["is_guest"]),
            )

    def revoke_session(self, token: str) -> None:
        cleaned = token.strip()
        if not cleaned:
            return
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM user_sessions WHERE token_hash = ?",
                (_hash_token(cleaned),),
            )

    def get_library(self, user_id: int) -> dict[str, list[dict]]:
        with self._connect() as conn:
            saved_rows = conn.execute(
                """
                SELECT hotel_id, name, address, rating
                FROM user_saved_hotels
                WHERE user_id = ?
                ORDER BY saved_at DESC
                """,
                (user_id,),
            ).fetchall()
            recent_rows = conn.execute(
                """
                SELECT hotel_id, name, address, rating
                FROM user_recent_hotels
                WHERE user_id = ?
                ORDER BY viewed_at DESC
                LIMIT ?
                """,
                (user_id, MAX_RECENT_PER_USER),
            ).fetchall()
            scan_rows = conn.execute(
                """
                SELECT hotel_id, label, scanned_at, matches, source
                FROM user_scan_history
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, MAX_SCANS_PER_USER),
            ).fetchall()

        return {
            "saved": [
                {
                    "id": str(r["hotel_id"]),
                    "name": str(r["name"]),
                    "address": str(r["address"]),
                    "rating": float(r["rating"]),
                }
                for r in saved_rows
            ],
            "recent": [
                {
                    "id": str(r["hotel_id"]),
                    "name": str(r["name"]),
                    "address": str(r["address"]),
                    "rating": float(r["rating"]),
                }
                for r in recent_rows
            ],
            "scans": [
                {
                    "id": str(r["hotel_id"]) if r["hotel_id"] else None,
                    "label": str(r["label"]),
                    "scannedAt": str(r["scanned_at"]),
                    "matches": int(r["matches"]),
                    "source": str(r["source"]),
                }
                for r in scan_rows
            ],
        }

    def save_hotel(
        self, user_id: int, *, hotel_id: str, name: str, address: str, rating: float
    ) -> None:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_saved_hotels (user_id, hotel_id, name, address, rating, saved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, hotel_id) DO UPDATE SET
                    name = excluded.name,
                    address = excluded.address,
                    rating = excluded.rating,
                    saved_at = excluded.saved_at
                """,
                (user_id, hotel_id, name, address, rating, now),
            )

    def remove_saved_hotel(self, user_id: int, hotel_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM user_saved_hotels WHERE user_id = ? AND hotel_id = ?",
                (user_id, hotel_id),
            )

    def add_recent_hotel(
        self, user_id: int, *, hotel_id: str, name: str, address: str, rating: float
    ) -> None:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_recent_hotels (user_id, hotel_id, name, address, rating, viewed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, hotel_id) DO UPDATE SET
                    name = excluded.name,
                    address = excluded.address,
                    rating = excluded.rating,
                    viewed_at = excluded.viewed_at
                """,
                (user_id, hotel_id, name, address, rating, now),
            )
            conn.execute(
                """
                DELETE FROM user_recent_hotels
                WHERE user_id = ?
                  AND hotel_id NOT IN (
                      SELECT hotel_id FROM user_recent_hotels
                      WHERE user_id = ?
                      ORDER BY viewed_at DESC
                      LIMIT ?
                  )
                """,
                (user_id, user_id, MAX_RECENT_PER_USER),
            )

    def add_scan(
        self,
        user_id: int,
        *,
        hotel_id: str | None,
        label: str,
        scanned_at: str,
        matches: int,
        source: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_scan_history (user_id, hotel_id, label, scanned_at, matches, source)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, hotel_id, label, scanned_at, matches, source),
            )
            conn.execute(
                """
                DELETE FROM user_scan_history
                WHERE user_id = ?
                  AND id NOT IN (
                      SELECT id FROM user_scan_history
                      WHERE user_id = ?
                      ORDER BY id DESC
                      LIMIT ?
                  )
                """,
                (user_id, user_id, MAX_SCANS_PER_USER),
            )

    def clear_history(self, user_id: int) -> None:
        """Clears recent comparisons and scan history for one user; keeps saved hotels."""
        with self._connect() as conn:
            conn.execute("DELETE FROM user_recent_hotels WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM user_scan_history WHERE user_id = ?", (user_id,))
