import sqlite3

from fastapi.testclient import TestClient

from app.api.v1.router import get_account_store
from app.main import app
from app.services.user_accounts import UserAccountStore


def _client(tmp_path):
    db_path = tmp_path / "accounts.db"
    store = UserAccountStore(db_path)
    app.dependency_overrides[get_account_store] = lambda: store
    return TestClient(app), db_path


def test_signup_login_password_hashing_and_logout(tmp_path):
    client, db_path = _client(tmp_path)
    try:
        signup = client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Alice Tan",
                "email": "Alice@Example.com",
                "password": "secret-password-1",
            },
        )
        assert signup.status_code == 201
        assert "no-store" in signup.headers.get("cache-control", "")
        body = signup.json()
        assert body["user"]["name"] == "Alice Tan"
        assert body["user"]["email"] == "alice@example.com"
        token = body["token"]
        assert len(token) >= 32

        # Verify password and raw session token are NEVER stored in plaintext in SQLite.
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT password_salt, password_hash FROM users WHERE email = ?",
            ("alice@example.com",),
        ).fetchone()
        assert row is not None
        assert "secret-password-1" not in row[0]
        assert "secret-password-1" not in row[1]
        token_row = conn.execute("SELECT token_hash FROM user_sessions").fetchone()
        assert token_row is not None
        assert token_row[0] != token
        conn.close()

        # Duplicate email rejected with 409.
        dup = client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Alice Clone",
                "email": "alice@example.com",
                "password": "another-password",
            },
        )
        assert dup.status_code == 409

        # Extra fields rejected with 422 (extra=forbid).
        extra = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "secret-password-1",
                "admin": True,
            },
        )
        assert extra.status_code == 422

        # Wrong password rejected with 401.
        wrong = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "wrong-password"},
        )
        assert wrong.status_code == 401

        # Correct login succeeds.
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "secret-password-1"},
        )
        assert login.status_code == 200
        assert login.json()["user"]["name"] == "Alice Tan"
        login_token = login.json()["token"]

        # Logout revokes token.
        logout = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {login_token}"},
        )
        assert logout.status_code == 200
        after_logout = client.get(
            "/api/v1/library",
            headers={"Authorization": f"Bearer {login_token}"},
        )
        assert after_logout.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_separate_accounts_keep_saved_recent_and_scan_history_isolated(tmp_path):
    client, _ = _client(tmp_path)
    try:
        alice = client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "alice-password-1",
            },
        ).json()
        bob = client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Bob",
                "email": "bob@example.com",
                "password": "bob-password-1",
            },
        ).json()
        alice_hdr = {"Authorization": f"Bearer {alice['token']}"}
        bob_hdr = {"Authorization": f"Bearer {bob['token']}"}

        hotel_sunway = {
            "id": "sunway-resort",
            "name": "Sunway Resort Hotel",
            "address": "Bandar Sunway",
            "rating": 4.8,
        }
        hotel_hilton = {
            "id": "hilton-kl",
            "name": "Hilton Kuala Lumpur",
            "address": "KL Sentral",
            "rating": 4.7,
        }

        # Alice saves Sunway, views Sunway, and records a scan.
        assert (
            client.put(
                "/api/v1/library/saved/sunway-resort",
                json=hotel_sunway,
                headers=alice_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/library/recent",
                json=hotel_sunway,
                headers=alice_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/library/scans",
                json={
                    "id": "sunway-resort",
                    "label": "Sunway Resort Hotel",
                    "scannedAt": "2026-12-05T08:00:00Z",
                    "matches": 3,
                    "source": "camera",
                },
                headers=alice_hdr,
            ).status_code
            == 200
        )

        # Bob starts completely empty.
        bob_empty = client.get("/api/v1/library", headers=bob_hdr).json()
        assert bob_empty == {"saved": [], "recent": [], "scans": []}

        # Bob saves & views Hilton only.
        assert (
            client.put(
                "/api/v1/library/saved/hilton-kl",
                json=hotel_hilton,
                headers=bob_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/library/recent",
                json=hotel_hilton,
                headers=bob_hdr,
            ).status_code
            == 200
        )

        # Alice still sees ONLY Sunway; Bob sees ONLY Hilton.
        alice_lib = client.get("/api/v1/library", headers=alice_hdr).json()
        bob_lib = client.get("/api/v1/library", headers=bob_hdr).json()
        assert [h["id"] for h in alice_lib["saved"]] == ["sunway-resort"]
        assert [h["id"] for h in alice_lib["recent"]] == ["sunway-resort"]
        assert [s["label"] for s in alice_lib["scans"]] == ["Sunway Resort Hotel"]
        assert [h["id"] for h in bob_lib["saved"]] == ["hilton-kl"]
        assert [h["id"] for h in bob_lib["recent"]] == ["hilton-kl"]
        assert bob_lib["scans"] == []

        # Clearing Alice's history keeps Alice's saved hotels AND never touches Bob's history.
        cleared = client.delete("/api/v1/library/history", headers=alice_hdr).json()
        assert [h["id"] for h in cleared["saved"]] == ["sunway-resort"]
        assert cleared["recent"] == []
        assert cleared["scans"] == []

        bob_after = client.get("/api/v1/library", headers=bob_hdr).json()
        assert [h["id"] for h in bob_after["saved"]] == ["hilton-kl"]
        assert [h["id"] for h in bob_after["recent"]] == ["hilton-kl"]

        # Unauthenticated request rejected with 401.
        assert client.get("/api/v1/library").status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_guest_accounts_are_independent_from_users_and_each_other(tmp_path):
    client, db_path = _client(tmp_path)
    try:
        # Guest 1 (no body) and Guest 2 ({}) receive completely separate SQLite accounts.
        g1_resp = client.post("/api/v1/auth/guest")
        assert g1_resp.status_code == 200
        assert "no-store" in g1_resp.headers.get("cache-control", "")
        g1 = g1_resp.json()
        assert g1["user"]["is_guest"] is True
        assert g1["user"]["name"] == "Guest"
        assert g1["user"]["email"].endswith("@guest.local")
        assert len(g1["guest_key"]) >= 32

        g2_resp = client.post("/api/v1/auth/guest", json={})
        assert g2_resp.status_code == 200
        g2 = g2_resp.json()
        assert g2["user"]["id"] != g1["user"]["id"]
        assert g2["user"]["email"] != g1["user"]["email"]
        assert g2["guest_key"] != g1["guest_key"]

        # Extra fields rejected (extra=forbid).
        assert client.post("/api/v1/auth/guest", json={"admin": True}).status_code == 422

        # Reserved @guest.local addresses cannot register or password-login.
        assert (
            client.post(
                "/api/v1/auth/signup",
                json={
                    "name": "Fake Guest",
                    "email": "fake@guest.local",
                    "password": "secret-password-1",
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={
                    "email": g1["user"]["email"],
                    "password": "any-password",
                },
            ).status_code
            == 422
        )

        # Raw guest_key and session token are never stored in plaintext in SQLite.
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT is_guest, guest_key_hash FROM users WHERE id = ?",
            (g1["user"]["id"],),
        ).fetchone()
        assert row is not None
        assert row[0] == 1
        assert row[1] is not None and row[1] != g1["guest_key"]
        conn.close()

        # Registered account Alice is also independent.
        alice = client.post(
            "/api/v1/auth/signup",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "alice-password-1",
            },
        ).json()
        assert alice["user"]["is_guest"] is False

        g1_hdr = {"Authorization": f"Bearer {g1['token']}"}
        g2_hdr = {"Authorization": f"Bearer {g2['token']}"}
        alice_hdr = {"Authorization": f"Bearer {alice['token']}"}

        hotel_g1 = {
            "id": "grand-hyatt-kl",
            "name": "Grand Hyatt Kuala Lumpur",
            "address": "12 Jalan Pinang",
            "rating": 4.7,
        }
        hotel_alice = {
            "id": "sunway-resort",
            "name": "Sunway Resort Hotel",
            "address": "Bandar Sunway",
            "rating": 4.8,
        }

        assert (
            client.put(
                "/api/v1/library/saved/grand-hyatt-kl",
                json=hotel_g1,
                headers=g1_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/library/recent",
                json=hotel_g1,
                headers=g1_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/library/scans",
                json={
                    "id": "grand-hyatt-kl",
                    "label": "Grand Hyatt Kuala Lumpur",
                    "scannedAt": "2026-12-07T02:00:00Z",
                    "matches": 1,
                    "source": "camera",
                },
                headers=g1_hdr,
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/v1/library/saved/sunway-resort",
                json=hotel_alice,
                headers=alice_hdr,
            ).status_code
            == 200
        )

        # Guest 2 sees neither Guest 1 nor Alice; Alice sees only Sunway.
        assert client.get("/api/v1/library", headers=g2_hdr).json() == {
            "saved": [],
            "recent": [],
            "scans": [],
        }
        assert [
            h["id"]
            for h in client.get("/api/v1/library", headers=alice_hdr).json()["saved"]
        ] == ["sunway-resort"]

        # Signing out revokes Guest 1's active bearer token immediately.
        assert client.post("/api/v1/auth/logout", headers=g1_hdr).status_code == 200
        assert client.get("/api/v1/library", headers=g1_hdr).status_code == 401

        # Resuming with Guest 1's guest_key restores ONLY Guest 1's account & library.
        resumed = client.post(
            "/api/v1/auth/guest", json={"guest_key": g1["guest_key"]}
        ).json()
        assert resumed["user"]["id"] == g1["user"]["id"]
        assert resumed["token"] != g1["token"]
        resumed_lib = client.get(
            "/api/v1/library",
            headers={"Authorization": f"Bearer {resumed['token']}"},
        ).json()
        assert [h["id"] for h in resumed_lib["saved"]] == ["grand-hyatt-kl"]
        assert [h["id"] for h in resumed_lib["recent"]] == ["grand-hyatt-kl"]
        assert [s["label"] for s in resumed_lib["scans"]] == ["Grand Hyatt Kuala Lumpur"]

        # Unrecognized guest_key creates a fresh isolated guest account.
        unknown = client.post(
            "/api/v1/auth/guest",
            json={"guest_key": "unknown-guest-key-that-does-not-exist-1234"},
        ).json()
        assert unknown["user"]["id"] not in {g1["user"]["id"], g2["user"]["id"], alice["user"]["id"]}
        assert client.get(
            "/api/v1/library",
            headers={"Authorization": f"Bearer {unknown['token']}"},
        ).json() == {"saved": [], "recent": [], "scans": []}
    finally:
        app.dependency_overrides.clear()


def test_legacy_accounts_db_migrates_safely_for_guest_columns(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO users (email, name, password_salt, password_hash, created_at)
        VALUES ('existing@example.com', 'Existing User', '00' , '11', '2026-12-05T00:00:00+00:00')
        """
    )
    conn.commit()
    conn.close()

    store = UserAccountStore(db_path)
    guest, token, guest_key = store.create_or_resume_guest()
    assert guest.is_guest is True
    assert len(guest_key) >= 32
    resolved = store.resolve_session(token)
    assert resolved.id == guest.id and resolved.is_guest is True

    # Existing user row remains intact with is_guest = 0.
    conn = sqlite3.connect(db_path)
    existing = conn.execute(
        "SELECT email, is_guest, guest_key_hash FROM users WHERE email = 'existing@example.com'"
    ).fetchone()
    conn.close()
    assert existing == ("existing@example.com", 0, None)
