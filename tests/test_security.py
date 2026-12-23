"""Tests for password hashing, sessions and rate limiting."""
from __future__ import annotations

from datetime import timedelta

from backend.security import (
    RateLimiter,
    create_session,
    hash_password,
    token_fingerprint,
    user_for_token,
    utcnow,
    verify_password,
)


def test_password_hash_roundtrip():
    pw_hash, salt = hash_password("S3cure#Password")
    assert pw_hash != "S3cure#Password"
    assert len(salt) == 32
    assert verify_password("S3cure#Password", pw_hash, salt)
    assert not verify_password("wrong", pw_hash, salt)


def test_hashes_are_salted():
    h1, s1 = hash_password("same-password")
    h2, s2 = hash_password("same-password")
    assert s1 != s2
    assert h1 != h2


def test_session_lifecycle(app, users):
    conn = app.state.db
    token = create_session(conn, users["admin"].id, ttl_hours=1)
    user = user_for_token(conn, token)
    assert user is not None and user.username == "admin"
    # Token is stored hashed, never in plaintext.
    row = conn.execute("SELECT token_hash FROM sessions").fetchone()
    assert row["token_hash"] == token_fingerprint(token)
    assert row["token_hash"] != token


def test_expired_session_rejected(app, users):
    conn = app.state.db
    token = create_session(conn, users["admin"].id, ttl_hours=1)
    past = (utcnow() - timedelta(hours=2)).isoformat()
    conn.execute("UPDATE sessions SET expires_at = ?", (past,))
    conn.commit()
    assert user_for_token(conn, token) is None


def test_rate_limiter_window():
    limiter = RateLimiter()
    for i in range(5):
        assert limiter.allow("u", 5, now=100.0 + i)
    assert not limiter.allow("u", 5, now=110.0)
    assert limiter.allow("u", 5, now=161.0)  # window slid
    assert limiter.allow("other", 5, now=110.0)  # separate key
