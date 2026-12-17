from __future__ import annotations

import os
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.errors import UniqueViolation

from pwdlib import PasswordHash

from .users import ALLOWED_TENANT_ROLES, DuplicateRecordError

password_hash = PasswordHash.recommended()


class PostgresUserStore:
    """Durable PostgreSQL identity and tenant directory for hosted deployments."""

    def __init__(self, dsn: str):
        if not dsn.startswith(("postgres://", "postgresql://")):
            raise ValueError("DATABASE_URL must use PostgreSQL")
        self.dsn = dsn
        self._initialize()

    def _connect(self):
        return psycopg.connect(
            self.dsn,
            row_factory=dict_row,
            connect_timeout=5,
            prepare_threshold=None,  # Supabase transaction pooler does not support prepared statements.
        )

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tenants (
                tenant_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                disabled BOOLEAN NOT NULL DEFAULT FALSE,
                tenant_id TEXT,
                token_version INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS tenant_id TEXT")
            db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0")
            db.execute("""CREATE TABLE IF NOT EXISTS user_audit (
                id BIGSERIAL PRIMARY KEY,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                target_username TEXT NOT NULL,
                tenant_id TEXT,
                created_at TEXT NOT NULL
            )""")
            self._bootstrap_admin(db)

    def _bootstrap_admin(self, db) -> None:
        username = os.getenv("GMAI_ADMIN_USERNAME", "").strip()
        password = os.getenv("GMAI_ADMIN_PASSWORD", "")
        if not username or not password:
            db.execute(
                "UPDATE users SET role='viewer', tenant_id=NULL WHERE role='super_admin'"
            )
            return
        db.execute(
            "UPDATE users SET role='viewer', tenant_id=NULL WHERE role='super_admin' AND username<>%s",
            (username,),
        )
        existing = db.execute(
            "SELECT password_hash FROM users WHERE username=%s",
            (username,),
        ).fetchone()
        if existing:
            try:
                password_unchanged = password_hash.verify(password, existing["password_hash"])
            except Exception:
                password_unchanged = False
            if password_unchanged:
                db.execute(
                    "UPDATE users SET role='super_admin', tenant_id=NULL, disabled=FALSE WHERE username=%s",
                    (username,),
                )
            else:
                db.execute(
                    "UPDATE users SET password_hash=%s, role='super_admin', tenant_id=NULL, disabled=FALSE, token_version=token_version+1 WHERE username=%s",
                    (password_hash.hash(password), username),
                )
        else:
            db.execute(
                "INSERT INTO users(username,password_hash,role,disabled,tenant_id) VALUES(%s,%s,'super_admin',FALSE,NULL)",
                (username, password_hash.hash(password)),
            )

    @staticmethod
    def _tenant_slug(tenant_id: str) -> str:
        tenant = tenant_id.strip().lower()
        if not tenant or len(tenant) > 64 or not tenant[0].isalnum() or any(
            ch not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for ch in tenant
        ):
            raise ValueError("tenant_id must be a lowercase slug of 1-64 characters")
        return tenant

    def create_tenant(self, tenant_id: str, name: str, actor: str) -> None:
        tenant = self._tenant_slug(tenant_id)
        label = name.strip()
        if not label or len(label) > 120:
            raise ValueError("tenant name must contain 1-120 characters")
        now = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as db:
                db.execute(
                    "INSERT INTO tenants(tenant_id,name,status,created_at) VALUES(%s,%s,'active',%s)",
                    (tenant, label, now),
                )
                db.execute(
                    "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(%s,%s,%s,%s,%s)",
                    (actor, "tenant.created", tenant, tenant, now),
                )
        except UniqueViolation as exc:
            raise DuplicateRecordError("tenant already exists") from exc

    def list_tenants(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT tenant_id,name,status,created_at FROM tenants ORDER BY tenant_id"
            ).fetchall()
        return [dict(row) for row in rows]

    def disable_tenant(self, tenant_id: str, actor: str) -> bool:
        tenant = self._tenant_slug(tenant_id)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            row = db.execute(
                "SELECT status FROM tenants WHERE tenant_id=%s FOR UPDATE",
                (tenant,),
            ).fetchone()
            if row is None:
                return False
            if row["status"] == "disabled":
                return True
            db.execute("UPDATE tenants SET status='disabled' WHERE tenant_id=%s", (tenant,))
            db.execute(
                "UPDATE users SET disabled=TRUE, token_version=token_version+1 WHERE tenant_id=%s",
                (tenant,),
            )
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(%s,%s,%s,%s,%s)",
                (actor, "tenant.disabled", tenant, tenant, now),
            )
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
        tenant = self._tenant_slug(tenant_id or "")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            tenant_row = db.execute(
                "SELECT status FROM tenants WHERE tenant_id=%s FOR UPDATE",
                (tenant,),
            ).fetchone()
            if tenant_row is None or tenant_row["status"] != "active":
                raise ValueError("tenant does not exist or is disabled")
            try:
                db.execute(
                    "INSERT INTO users(username,password_hash,role,disabled,tenant_id) VALUES(%s,%s,%s,FALSE,%s)",
                    (normalized, password_hash.hash(password), normalized_role, tenant),
                )
            except UniqueViolation as exc:
                raise DuplicateRecordError("username already exists") from exc
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(%s,%s,%s,%s,%s)",
                (actor, "user.created", normalized, tenant, now),
            )

    def list_users(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT username,role,disabled,tenant_id FROM users ORDER BY username"
            ).fetchall()
        return [dict(row) for row in rows]

    def disable_user(self, username: str, actor: str) -> bool:
        normalized = username.strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            row = db.execute(
                "SELECT role,tenant_id FROM users WHERE username=%s",
                (normalized,),
            ).fetchone()
            if row is None:
                return False
            if row["role"] == "super_admin":
                raise ValueError("platform Super Admin cannot be disabled through tenant user management")
            db.execute(
                "UPDATE users SET disabled=TRUE, token_version=token_version+1 WHERE username=%s",
                (normalized,),
            )
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(%s,%s,%s,%s,%s)",
                (actor, "user.disabled", normalized, row["tenant_id"], now),
            )
        return True

    def reset_password(self, username: str, password: str, actor: str) -> bool:
        normalized = username.strip()
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            row = db.execute(
                "SELECT role,tenant_id FROM users WHERE username=%s",
                (normalized,),
            ).fetchone()
            if row is None:
                return False
            if row["role"] == "super_admin":
                raise ValueError("platform Super Admin password must be changed through deployment secrets")
            db.execute(
                "UPDATE users SET password_hash=%s, token_version=token_version+1 WHERE username=%s",
                (password_hash.hash(password), normalized),
            )
            db.execute(
                "INSERT INTO user_audit(actor,action,target_username,tenant_id,created_at) VALUES(%s,%s,%s,%s,%s)",
                (actor, "user.password_reset", normalized, row["tenant_id"], now),
            )
        return True

    def list_audit(self, limit: int = 100) -> list[dict]:
        bounded_limit = max(1, min(int(limit), 200))
        with self._connect() as db:
            rows = db.execute(
                "SELECT actor,action,target_username,tenant_id,created_at FROM user_audit ORDER BY id DESC LIMIT %s",
                (bounded_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_user(self, username: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT username,role,disabled,tenant_id,token_version FROM users WHERE username=%s",
                (username.strip(),),
            ).fetchone()
        return dict(row) if row else None

    def authenticate(self, username: str, password: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT username,password_hash,role,disabled,tenant_id,token_version FROM users WHERE username=%s",
                (username.strip(),),
            ).fetchone()
        if row is None or row["disabled"]:
            return None
        if not password_hash.verify(password, row["password_hash"]):
            return None
        result = dict(row)
        result.pop("password_hash", None)
        return result
