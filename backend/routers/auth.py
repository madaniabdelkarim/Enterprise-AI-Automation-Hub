"""Authentication endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.models import LoginRequest, UserOut
from backend.repositories.users import UserRepository
from backend.security import CurrentUser, DbDep, create_session, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request, conn: DbDep) -> dict:
    limiter = request.app.state.rate_limiter
    if not limiter.allow(f"login:{body.username}", 10):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts; wait a minute")
    repo = UserRepository(conn)
    row = repo.by_username(body.username)
    # Uniform error message: do not reveal whether the username exists.
    if row is None or not verify_password(body.password, row["password_hash"], row["salt"]) or not row["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    token = create_session(conn, row["id"], request.app.state.settings.session_ttl_hours)
    return {
        "token": token,
        "user": UserOut(id=row["id"], username=row["username"], display_name=row["display_name"],
                        role=row["role"], team=row["team"], is_active=bool(row["is_active"])).model_dump(),
    }


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return user


@router.post("/logout")
def logout(request: Request, conn: DbDep, user: CurrentUser) -> dict:
    from backend.security import token_fingerprint

    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_fingerprint(token),))
    conn.commit()
    return {"ok": True}
