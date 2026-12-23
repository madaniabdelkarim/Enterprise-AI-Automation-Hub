"""Authentication, password hashing, session tokens and RBAC.

Design notes:
- Passwords are hashed with PBKDF2-HMAC-SHA256 (stdlib, 240k iterations) and a
  per-user random salt. Nothing is stored in plaintext.
- Session tokens are random 256-bit values; only their SHA-256 hash is stored.
- Every permission check happens here on the backend. The Streamlit role
  selector is cosmetic only.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from backend.models import Role, UserOut

PBKDF2_ITERATIONS = 240_000


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return digest.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: str, ttl_hours: int) -> str:
    token = new_session_token()
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token_fingerprint(token), user_id, now.isoformat(), (now + timedelta(hours=ttl_hours)).isoformat()),
    )
    conn.commit()
    return token


def user_for_token(conn: sqlite3.Connection, token: str) -> UserOut | None:
    row = conn.execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1""",
        (token_fingerprint(token), utcnow().isoformat()),
    ).fetchone()
    if row is None:
        return None
    return UserOut(
        id=row["id"], username=row["username"], display_name=row["display_name"],
        role=Role(row["role"]), team=row["team"], is_active=bool(row["is_active"]),
    )


def get_db(request: Request) -> sqlite3.Connection:
    return request.app.state.db  # type: ignore[no-any-return]


DbDep = Annotated[sqlite3.Connection, Depends(get_db)]


def get_current_user(request: Request, conn: DbDep) -> UserOut:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    user = user_for_token(conn, auth.removeprefix("Bearer ").strip())
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    return user


CurrentUser = Annotated[UserOut, Depends(get_current_user)]


def require_roles(*roles: Role):
    """Dependency factory enforcing role-based access on an endpoint."""

    def checker(user: CurrentUser) -> UserOut:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot perform this action")
        return user

    return checker


# --- Simple in-memory rate limiting (per user, sliding window) ---
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, limit_per_minute: int, now: float | None = None) -> bool:
        import time

        now = now if now is not None else time.monotonic()
        window = [t for t in self._hits.get(key, []) if now - t < 60.0]
        if len(window) >= limit_per_minute:
            self._hits[key] = window
            return False
        window.append(now)
        self._hits[key] = window
        return True
