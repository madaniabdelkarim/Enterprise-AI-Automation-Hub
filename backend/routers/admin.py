"""Admin endpoints: user management."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from backend.models import Role, UserOut
from backend.repositories.audit import AuditRepository
from backend.repositories.users import UserRepository
from backend.security import CurrentUser, DbDep, require_roles

router = APIRouter(prefix="/api/admin", tags=["admin"])

AdminOnly = require_roles(Role.admin)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[a-z0-9._-]+$")
    display_name: str = Field(min_length=2, max_length=100)
    role: Role
    team: str = "service_desk"
    password: str = Field(min_length=10, max_length=128)


@router.get("/users", response_model=list[UserOut])
def list_users(conn: DbDep, user: CurrentUser) -> list[UserOut]:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return UserRepository(conn).list_all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, conn: DbDep, user: CurrentUser) -> UserOut:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    try:
        created = UserRepository(conn).create(body.username, body.display_name, body.role, body.team, body.password)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    AuditRepository(conn).log(user.username, "user.created", "user", created.id, {"role": body.role.value})
    return created
