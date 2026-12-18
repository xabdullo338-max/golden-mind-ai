from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .secret_vault import SecretVault
from .storage import data_path


ALLOWED_BROKERS = {"BINANCE", "IBKR"}
SAFE_MODES = {"PAPER", "TESTNET", "DEMO"}


class BrokerAccountStore:
    """Tenant- and owner-scoped encrypted broker credential storage.

    This stores credentials only. It deliberately does not register adapters or
    enable trading; runtime authorization is a separate, explicit step.
    """

    def __init__(self, *, dsn: str | None = None, path: str | None = None):
        self.dsn = (dsn if dsn is not None else os.getenv("DATABASE_URL", "")).strip()
        if self.dsn and not self.dsn.startswith(("postgres://", "postgresql://")):
            raise ValueError("DATABASE_URL must use PostgreSQL")
        self.path = Path(path or data_path("golden_mind_broker_accounts.db"))
        if not self.dsn:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        if self.dsn:
            return psycopg.connect(
                self.dsn, row_factory=dict_row, connect_timeout=5,
                prepare_threshold=None,
            )
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            if self.dsn:
                db.execute("""CREATE TABLE IF NOT EXISTS broker_accounts (
                    account_ref TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    owner_username TEXT NOT NULL,
                    broker TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    api_key_ciphertext TEXT NOT NULL,
                    api_secret_ciphertext TEXT,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'stored'
                )""")
                db.execute("""CREATE INDEX IF NOT EXISTS idx_broker_accounts_owner
                    ON broker_accounts(tenant_id, owner_username, created_at)""")
            # Older versions used 'connected' even though credentials were only stored.
            # Migrate that misleading state without activating any broker connection.
            db.execute("UPDATE broker_accounts SET status='stored' WHERE status='stored'")
            else:
                db.execute("""CREATE TABLE IF NOT EXISTS broker_accounts (
                    account_ref TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    owner_username TEXT NOT NULL,
                    broker TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    api_key_ciphertext TEXT NOT NULL,
                    api_secret_ciphertext TEXT,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'connected'
                )""")
                db.execute("""CREATE INDEX IF NOT EXISTS idx_broker_accounts_owner
                    ON broker_accounts(tenant_id, owner_username, created_at)""")

    @staticmethod
    def _validate(tenant_id: str, owner_username: str, broker: str, mode: str) -> tuple[str, str, str, str]:
        tenant = tenant_id.strip()
        owner = owner_username.strip()
        broker_name = broker.strip().upper()
        account_mode = mode.strip().upper()
        if not tenant or len(tenant) > 100 or not owner or len(owner) > 80:
            raise ValueError("authenticated tenant and account owner are required")
        if broker_name not in ALLOWED_BROKERS:
            raise ValueError("broker must be BINANCE or IBKR")
        if account_mode not in SAFE_MODES:
            raise ValueError("broker accounts may only be PAPER, TESTNET, or DEMO")
        return tenant, owner, broker_name, account_mode

    def add_account(
        self, *, tenant_id: str, owner_username: str, broker: str,
        api_key: str, api_secret: str | None, mode: str,
    ) -> dict:
        tenant, owner, broker_name, account_mode = self._validate(
            tenant_id, owner_username, broker, mode
        )
        key = api_key.strip()
        secret = api_secret.strip() if api_secret else None
        if not key or len(key) > 4096 or (secret is not None and len(secret) > 4096):
            raise ValueError("broker credentials are invalid")
        if broker_name == "BINANCE" and not secret:
            raise ValueError("BINANCE accounts require both API key and API secret")
        vault = SecretVault()
        key_ciphertext = vault.encrypt(key)
        secret_ciphertext = vault.encrypt(secret) if secret else None
        account_ref = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            if self.dsn:
                db.execute(
                    """INSERT INTO broker_accounts
                    (account_ref,tenant_id,owner_username,broker,mode,api_key_ciphertext,
                     api_secret_ciphertext,created_at,status)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'stored')""",
                    (account_ref, tenant, owner, broker_name, account_mode,
                     key_ciphertext, secret_ciphertext, created_at),
                )
            else:
                db.execute(
                    """INSERT INTO broker_accounts
                    (account_ref,tenant_id,owner_username,broker,mode,api_key_ciphertext,
                     api_secret_ciphertext,created_at,status)
                    VALUES(?,?,?,?,?,?,?,?, 'stored')""",
                    (account_ref, tenant, owner, broker_name, account_mode,
                     key_ciphertext, secret_ciphertext, created_at),
                )
        return {
            "account_ref": account_ref, "broker": broker_name,
            "mode": account_mode, "status": "stored",
            "created_at": created_at,
        }

    def list_accounts(self, *, tenant_id: str, owner_username: str) -> list[dict]:
        tenant, owner = tenant_id.strip(), owner_username.strip()
        with self._connect() as db:
            if self.dsn:
                rows = db.execute(
                    """SELECT account_ref,broker,mode,status,created_at
                    FROM broker_accounts WHERE tenant_id=%s AND owner_username=%s
                    ORDER BY created_at""", (tenant, owner),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT account_ref,broker,mode,status,created_at
                    FROM broker_accounts WHERE tenant_id=? AND owner_username=?
                    ORDER BY created_at""", (tenant, owner),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_credentials(self, *, account_ref: str, tenant_id: str, owner_username: str) -> dict | None:
        """Internal runtime accessor; never expose this result through an API response."""
        with self._connect() as db:
            if self.dsn:
                row = db.execute(
                    """SELECT account_ref,broker,mode,api_key_ciphertext,api_secret_ciphertext
                    FROM broker_accounts WHERE account_ref=%s AND tenant_id=%s
                    AND owner_username=%s AND status='connected'""",
                    (account_ref, tenant_id, owner_username),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT account_ref,broker,mode,api_key_ciphertext,api_secret_ciphertext
                    FROM broker_accounts WHERE account_ref=? AND tenant_id=?
                    AND owner_username=? AND status='connected'""",
                    (account_ref, tenant_id, owner_username),
                ).fetchone()
        if row is None:
            return None
        vault = SecretVault()
        return {
            "account_ref": row["account_ref"],
            "broker": row["broker"],
            "mode": row["mode"],
            "api_key": vault.decrypt(row["api_key_ciphertext"]),
            "api_secret": vault.decrypt(row["api_secret_ciphertext"])
            if row["api_secret_ciphertext"] else None,
        }

    def delete_account(self, *, account_ref: str, tenant_id: str, owner_username: str) -> bool:
        with self._connect() as db:
            if self.dsn:
                cursor = db.execute(
                    """UPDATE broker_accounts SET status='revoked'
                    WHERE account_ref=%s AND tenant_id=%s AND owner_username=%s
                    AND status='connected'""",
                    (account_ref, tenant_id, owner_username),
                )
            else:
                cursor = db.execute(
                    """UPDATE broker_accounts SET status='revoked'
                    WHERE account_ref=? AND tenant_id=? AND owner_username=?
                    AND status='connected'""",
                    (account_ref, tenant_id, owner_username),
                )
            return cursor.rowcount == 1
