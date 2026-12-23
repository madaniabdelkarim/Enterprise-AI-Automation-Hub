"""User persistence and demo account seeding."""
from __future__ import annotations

import sqlite3
import uuid

from backend.models import Role, UserOut
from backend.security import hash_password, utcnow


class UserRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(self, username: str, display_name: str, role: Role, team: str, password: str) -> UserOut:
        if self.conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise ValueError(f"Username already exists: {username}")
        pw_hash, salt = hash_password(password)
        user_id = f"USR-{uuid.uuid4().hex[:8].upper()}"
        self.conn.execute(
            """INSERT INTO users (id, username, display_name, role, team, password_hash, salt, is_active, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
            (user_id, username, display_name, role.value, team, pw_hash, salt, utcnow().isoformat()),
        )
        self.conn.commit()
        return UserOut(id=user_id, username=username, display_name=display_name, role=role, team=team, is_active=True)

    def by_username(self, username: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def by_id(self, user_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def list_all(self) -> list[UserOut]:
        rows = self.conn.execute("SELECT * FROM users ORDER BY username").fetchall()
        return [
            UserOut(id=r["id"], username=r["username"], display_name=r["display_name"],
                    role=Role(r["role"]), team=r["team"], is_active=bool(r["is_active"]))
            for r in rows
        ]

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"])
