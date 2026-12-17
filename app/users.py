from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from functools import lru_cache

from pwdlib import PasswordHash
from dotenv import load_dotenv

load_dotenv(override=False)

from .storage import data_path

password_hash = PasswordHash.recommended()
ALLOWED_TENANT_ROLES = {"tenant_admin", "trader", "viewer"}


class DuplicateRecordError(RuntimeError):
    pass


class UserStore:
    """Local user directory.

    SQLite is suitable only for the single-host desktop/single-process phase.
    Production multi-instance deployments must replace this store with
    PostgreSQL before onboarding external tenants.
    """

    def __init__(self, path: str | None = None):
        self.path = Path(path or data_path("golden_mind_users.db"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                disabled INTEGER NOT NULL DEFAULT 0,
                tenant_id TEXT,
                token_version INTEGER NOT NULL DEFAULT 0
            )""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
            if "tenant_id" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN tenant_id TEXT")
            if "token_version" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
            db.execute("""CREATE TABLE IF NOT EXISTS tenants (
                tenant_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS user_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                target_username TEXT NOT NULL,
                tenant_id TEXT,
                created_at TEXT NOT NULL
            )""")
            self._bootstrap_admin(db)
            db.commit()

    def _bootstrap_admin(self, db: sqlite3.Connection) -> None:
        username = os.getenv("GMAI_ADMIN_USERNAME", "").strip()
        password = os.getenv("GMAI_ADMIN_PASSWORD", "")
        if not username or not password:
            # Without an explicit bootstrap identity, fail closed: no stored
            # account may retain platform Super Admin privileges.
            db.execute(
                "UPDATE users SET role='viewer', tenant_id=NULL WHERE role='super_admin'"
            )
            return
        db.execute(
            "UPDATE users SET role='viewer', tenant_id=NULL WHERE role='super_admin' AND username<>?",
            (username,),
        )
        existing = db.execute(
            "SELECT password_hash FROM users WHERE username=?",
            (username,),
        ).fetchone()
        if existing:
            # Rotate the stored verifier and token version when the deployment
            # password changes; existing JWTs are then rejected immediately.
            try:
                password_unchanged = password_hash.verify(password, existing[0])
            except Exception:
                password_unchanged = False
            if password_unchanged:
                db.execute(
                    "UPDATE users SET role='super_admin', tenant_id=NULL, disabled=0 WHERE username=?",
                    (username,),
                )
            else:
                db.execute(
                    "UPDATE users SET password_hash=?, role='super_admin', tenant_id=NULL, disabled=0, token_version=token_version+1 WHERE username=?",
                    (password_hash.hash(password), username),
                )
            return
        db.execute(
            "INSERT INTO users(username,password_hash,role,disabled,tenant_id) VALUES(?,?,?,0,NULL)",
            (username, password_hash.hash(password), "super_admin"),
        )

    def create_tenant(self, tenant_id: str, name: str, actor: str) -> None:
        tenant = tenant_id.strip().lower()
        label = name.strip()
        if not tenant or len(tenant) > 64 or not tenant[0].isalnum() or any(
            ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in tenant
        ):
            raise ValueError("tenant_id must be a lowercase slug of 1-64 characters")
        if not label or len(label) > 120:
            raise ValueError("tenant name must contain 1-120 characters")
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            try:
                db.execute(
                    "INSERT INTO tenants(tenant_id,name,status,created_at) VALUES(?,?,?,?)",
                    (tenant, label, "active", now),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateRecordError("tenant already exists") from exc
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(?,?,?,?,?)",
                (actor, "tenant.created", tenant, tenant, now),
            )
            db.commit()

    def list_tenants(self) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT tenant_id,name,status,created_at FROM tenants ORDER BY tenant_id"
            ).fetchall()
        return [
            {"tenant_id": row[0], "name": row[1], "status": row[2], "created_at": row[3]}
            for row in rows
        ]

    def disable_tenant(self, tenant_id: str, actor: str) -> bool:
        tenant = tenant_id.strip().lower()
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT status FROM tenants WHERE tenant_id=?",
                (tenant,),
            ).fetchone()
            if row is None:
                return False
            if row[0] == "disabled":
                return True
            db.execute("UPDATE tenants SET status='disabled' WHERE tenant_id=?", (tenant,))
            db.execute(
                "UPDATE users SET disabled=1, token_version=token_version+1 WHERE tenant_id=?",
                (tenant,),
            )
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(?,?,?,?,?)",
                (actor, "tenant.disabled", tenant, tenant, now),
            )
            db.commit()
        return True

    def create_user(
        self,
        username: str,
        password: str,
        role: str = "viewer",
        tenant_id: str | None = None,
        actor: str = "system",
    ) -> None:
        normalized = username.strip()
        normalized_role = role.strip().lower()
        if not normalized or len(normalized) > 80:
            raise ValueError("username must contain 1-80 characters")
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        if normalized_role not in ALLOWED_TENANT_ROLES:
            raise ValueError("role must be tenant_admin, trader, or viewer")
        tenant = (tenant_id or "").strip()
        if not tenant or len(tenant) > 100:
            raise ValueError("tenant_id is required and must contain at most 100 characters")
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            tenant_row = db.execute(
                "SELECT status FROM tenants WHERE tenant_id=?",
                (tenant,),
            ).fetchone()
            if tenant_row is None or tenant_row[0] != "active":
                raise ValueError("tenant does not exist or is disabled")
            try:
                db.execute(
                    "INSERT INTO users(username,password_hash,role,disabled,tenant_id) VALUES(?,?,?,0,?)",
                    (normalized, password_hash.hash(password), normalized_role, tenant),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateRecordError("username already exists") from exc
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(?,?,?,?,?)",
                (actor, "user.created", normalized, tenant, datetime.now(timezone.utc).isoformat()),
            )
            db.commit()

    def list_users(self) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT username,role,disabled,tenant_id FROM users ORDER BY username"
            ).fetchall()
        return [
            {"username": row[0], "role": row[1], "disabled": bool(row[2]), "tenant_id": row[3]}
            for row in rows
        ]

    def disable_user(self, username: str, actor: str) -> bool:
        normalized = username.strip()
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT role,tenant_id FROM users WHERE username=?",
                (normalized,),
            ).fetchone()
            if row is None:
                return False
            if row[0] == "super_admin":
                raise ValueError("platform Super Admin cannot be disabled through tenant user management")
            db.execute("UPDATE users SET disabled=1, token_version=token_version+1 WHERE username=?", (normalized,))
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(?,?,?,?,?)",
                (actor, "user.disabled", normalized, row[1], datetime.now(timezone.utc).isoformat()),
            )
            db.commit()
        return True

    def reset_password(self, username: str, password: str, actor: str) -> bool:
        normalized = username.strip()
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT role,tenant_id FROM users WHERE username=?",
                (normalized,),
            ).fetchone()
            if row is None:
                return False
            if row[0] == "super_admin":
                raise ValueError("platform Super Admin password must be changed through deployment secrets")
            db.execute(
                "UPDATE users SET password_hash=?, token_version=token_version+1 WHERE username=?",
                (password_hash.hash(password), normalized),
            )
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(?,?,?,?,?)",
                (actor, "user.password_reset", normalized, row[1], datetime.now(timezone.utc).isoformat()),
            )
            db.commit()
        return True

    def list_audit(self, limit: int = 100) -> list[dict]:
        bounded_limit = max(1, min(int(limit), 200))
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT actor,action,target_username,tenant_id,created_at FROM user_audit ORDER BY id DESC LIMIT ?",
                (bounded_limit,),
            ).fetchall()
        return [
            {
                "actor": row[0],
                "action": row[1],
                "target_username": row[2],
                "tenant_id": row[3],
                "created_at": row[4],
            }
            for row in rows
        ]

    def get_user(self, username: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT username,role,disabled,tenant_id,token_version FROM users WHERE username=?",
                (username.strip(),),
            ).fetchone()
        if row is None:
            return None
        return {
            "username": row[0],
            "role": row[1],
            "disabled": bool(row[2]),
            "tenant_id": row[3],
            "token_version": row[4],
        }

    def authenticate(self, username: str, password: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT username,password_hash,role,disabled,tenant_id,token_version FROM users WHERE username=?",
                (username.strip(),),
            ).fetchone()
        if not row or row[3]:
            return None
        if not password_hash.verify(password, row[1]):
            return None
        return {
            "username": row[0],
            "role": row[2],
            "disabled": bool(row[3]),
            "tenant_id": row[4],
            "token_version": row[5],
        }


@lru_cache(maxsize=4)
def _postgres_store(dsn: str):
    from .postgres_users import PostgresUserStore
    return PostgresUserStore(dsn)


@lru_cache(maxsize=4)
def _sqlite_store(path: str):
    return UserStore(path)


def get_user_store():
    """Select durable PostgreSQL when DATABASE_URL is configured, else local SQLite."""
    dsn = os.getenv("DATABASE_URL", "").strip()
    if dsn:
        return _postgres_store(dsn)
    return _sqlite_store(data_path("golden_mind_users.db"))
