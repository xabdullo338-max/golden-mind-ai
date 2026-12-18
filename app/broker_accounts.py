from __future__ import annotations

import json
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
            db.execute("""CREATE TABLE IF NOT EXISTS broker_account_audit (
                event_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                owner_username TEXT NOT NULL,
                account_ref TEXT NOT NULL,
                broker TEXT NOT NULL,
                mode TEXT NOT NULL,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_broker_account_audit_owner
                ON broker_account_audit(tenant_id, owner_username, created_at)""")
            db.execute("""CREATE TABLE IF NOT EXISTS broker_account_risk_profiles (
                account_ref TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                owner_username TEXT NOT NULL,
                config_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_broker_risk_owner
                ON broker_account_risk_profiles(tenant_id, owner_username)""")
            # Older versions used 'connected' although no broker session was tested.
            # Migrate this metadata to the accurate state; do not activate a connection.
            db.execute("UPDATE broker_accounts SET status='stored' WHERE status='connected'")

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
            audit_values = (str(uuid.uuid4()), tenant, owner, account_ref,
                            broker_name, account_mode, "account.stored", created_at)
            if self.dsn:
                db.execute(
                    """INSERT INTO broker_account_audit
                    (event_id,tenant_id,owner_username,account_ref,broker,mode,action,created_at)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""", audit_values,
                )
            else:
                db.execute(
                    """INSERT INTO broker_account_audit
                    (event_id,tenant_id,owner_username,account_ref,broker,mode,action,created_at)
                    VALUES(?,?,?,?,?,?,?,?)""", audit_values,
                )
            default_profile = json.dumps({
                "risk_per_trade_pct": 0.25, "max_position_pct": 25.0,
                "daily_loss_limit_pct": 1.5, "max_total_exposure_pct": 50.0,
                "max_open_positions": 3, "max_consecutive_losses": 4,
                "max_trades_per_hour": 100,
            }, sort_keys=True, separators=(",", ":"))
            if self.dsn:
                db.execute(
                    """INSERT INTO broker_account_risk_profiles
                    (account_ref,tenant_id,owner_username,config_json,updated_at)
                    VALUES(%s,%s,%s,%s,%s)""",
                    (account_ref, tenant, owner, default_profile, created_at),
                )
            else:
                db.execute(
                    """INSERT INTO broker_account_risk_profiles
                    (account_ref,tenant_id,owner_username,config_json,updated_at)
                    VALUES(?,?,?,?,?)""",
                    (account_ref, tenant, owner, default_profile, created_at),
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

    def get_credentials(
        self, *, account_ref: str, tenant_id: str, owner_username: str,
        identity_store,
    ) -> dict | None:
        """Load secrets only for an active, tenant-scoped trading identity.

        The identity store must expose get_user() and list_tenants(). This
        method is internal runtime plumbing and must never back an API response.
        """
        user = identity_store.get_user(owner_username)
        if (
            user is None
            or user.get("disabled")
            or user.get("tenant_id") != tenant_id
            or user.get("role") not in {"tenant_admin", "trader"}
        ):
            return None
        tenant = next(
            (item for item in identity_store.list_tenants()
             if item.get("tenant_id") == tenant_id),
            None,
        )
        if tenant is None or tenant.get("status") != "active":
            return None

        with self._connect() as db:
            if self.dsn:
                row = db.execute(
                    """SELECT account_ref,broker,mode,api_key_ciphertext,api_secret_ciphertext
                    FROM broker_accounts WHERE account_ref=%s AND tenant_id=%s
                    AND owner_username=%s AND status='stored'""",
                    (account_ref, tenant_id, owner_username),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT account_ref,broker,mode,api_key_ciphertext,api_secret_ciphertext
                    FROM broker_accounts WHERE account_ref=? AND tenant_id=?
                    AND owner_username=? AND status='stored'""",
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
                    AND status='stored'""",
                    (account_ref, tenant_id, owner_username),
                )
            else:
                cursor = db.execute(
                    """UPDATE broker_accounts SET status='revoked'
                    WHERE account_ref=? AND tenant_id=? AND owner_username=?
                    AND status='stored'""",
                    (account_ref, tenant_id, owner_username),
                )
            if cursor.rowcount != 1:
                return False
            audit_values = (
                str(uuid.uuid4()), tenant_id, owner_username, account_ref,
                "", "", "account.revoked_locally",
                datetime.now(timezone.utc).isoformat(),
            )
            if self.dsn:
                db.execute(
                    """INSERT INTO broker_account_audit
                    (event_id,tenant_id,owner_username,account_ref,broker,mode,action,created_at)
                    SELECT %s,%s,%s,%s,broker,mode,%s,%s FROM broker_accounts
                    WHERE account_ref=%s AND tenant_id=%s AND owner_username=%s""",
                    (audit_values[0], tenant_id, owner_username, account_ref,
                     audit_values[6], audit_values[7], account_ref, tenant_id, owner_username),
                )
            else:
                db.execute(
                    """INSERT INTO broker_account_audit
                    (event_id,tenant_id,owner_username,account_ref,broker,mode,action,created_at)
                    SELECT ?,?,?,?,broker,mode,?,? FROM broker_accounts
                    WHERE account_ref=? AND tenant_id=? AND owner_username=?""",
                    (audit_values[0], tenant_id, owner_username, account_ref,
                     audit_values[6], audit_values[7], account_ref, tenant_id, owner_username),
                )
            return True

    @staticmethod
    def _risk_config_payload(config) -> dict:
        from .tenant_runtime import TenantRiskConfig

        if isinstance(config, TenantRiskConfig):
            return {
                "risk_per_trade_pct": config.risk_per_trade_pct,
                "max_position_pct": config.max_position_pct,
                "daily_loss_limit_pct": config.daily_loss_limit_pct,
                "max_total_exposure_pct": config.max_total_exposure_pct,
                "max_open_positions": config.max_open_positions,
                "max_consecutive_losses": config.max_consecutive_losses,
                "max_trades_per_hour": config.max_trades_per_hour,
            }
        if not isinstance(config, dict):
            raise ValueError("risk profile must be a validated TenantRiskConfig")
        try:
            return BrokerAccountStore._risk_config_payload(TenantRiskConfig(**config))
        except (TypeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc

    def get_risk_profile(
        self, *, account_ref: str, tenant_id: str, owner_username: str
    ) -> dict | None:
        """Return a validated, owner-scoped risk profile; never returns credentials."""
        from .tenant_runtime import TenantRiskConfig

        with self._connect() as db:
            if self.dsn:
                row = db.execute(
                    """SELECT r.config_json FROM broker_account_risk_profiles r
                    JOIN broker_accounts a ON a.account_ref=r.account_ref
                    WHERE r.account_ref=%s AND r.tenant_id=%s AND r.owner_username=%s
                    AND a.tenant_id=%s AND a.owner_username=%s AND a.status='stored'""",
                    (account_ref, tenant_id, owner_username, tenant_id, owner_username),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT r.config_json FROM broker_account_risk_profiles r
                    JOIN broker_accounts a ON a.account_ref=r.account_ref
                    WHERE r.account_ref=? AND r.tenant_id=? AND r.owner_username=?
                    AND a.tenant_id=? AND a.owner_username=? AND a.status='stored'""",
                    (account_ref, tenant_id, owner_username, tenant_id, owner_username),
                ).fetchone()
        if row is None:
            return None
        try:
            raw = json.loads(row["config_json"])
            return self._risk_config_payload(TenantRiskConfig(**raw))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("stored broker risk profile is invalid; administrative repair required") from exc

    def save_risk_profile(
        self, *, account_ref: str, tenant_id: str, owner_username: str, config
    ) -> dict | None:
        """Atomically persist a validated risk profile for an active owned account."""
        payload = self._risk_config_payload(config)
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        updated_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            if self.dsn:
                account = db.execute(
                    """SELECT account_ref FROM broker_accounts
                    WHERE account_ref=%s AND tenant_id=%s AND owner_username=%s
                    AND status='stored' FOR UPDATE""",
                    (account_ref, tenant_id, owner_username),
                ).fetchone()
                if account is None:
                    return None
                db.execute(
                    """INSERT INTO broker_account_risk_profiles
                    (account_ref,tenant_id,owner_username,config_json,updated_at)
                    VALUES(%s,%s,%s,%s,%s)
                    ON CONFLICT(account_ref) DO UPDATE SET
                    config_json=EXCLUDED.config_json,updated_at=EXCLUDED.updated_at
                    WHERE broker_account_risk_profiles.tenant_id=EXCLUDED.tenant_id
                    AND broker_account_risk_profiles.owner_username=EXCLUDED.owner_username""",
                    (account_ref, tenant_id, owner_username, encoded, updated_at),
                )
            else:
                account = db.execute(
                    """SELECT account_ref FROM broker_accounts
                    WHERE account_ref=? AND tenant_id=? AND owner_username=?
                    AND status='stored'""",
                    (account_ref, tenant_id, owner_username),
                ).fetchone()
                if account is None:
                    return None
                db.execute(
                    """INSERT INTO broker_account_risk_profiles
                    (account_ref,tenant_id,owner_username,config_json,updated_at)
                    VALUES(?,?,?,?,?)
                    ON CONFLICT(account_ref) DO UPDATE SET
                    config_json=excluded.config_json,updated_at=excluded.updated_at
                    WHERE broker_account_risk_profiles.tenant_id=excluded.tenant_id
                    AND broker_account_risk_profiles.owner_username=excluded.owner_username""",
                    (account_ref, tenant_id, owner_username, encoded, updated_at),
                )
        return payload

    def list_audit(self, *, tenant_id: str, owner_username: str, limit: int = 100) -> list[dict]:
        """Return owner-scoped metadata events; never include credential material."""
        tenant, owner = tenant_id.strip(), owner_username.strip()
        bounded_limit = max(1, min(int(limit), 200))
        with self._connect() as db:
            if self.dsn:
                rows = db.execute(
                    """SELECT account_ref,broker,mode,action,created_at
                    FROM broker_account_audit WHERE tenant_id=%s AND owner_username=%s
                    ORDER BY created_at DESC,event_id DESC LIMIT %s""",
                    (tenant, owner, bounded_limit),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT account_ref,broker,mode,action,created_at
                    FROM broker_account_audit WHERE tenant_id=? AND owner_username=?
                    ORDER BY created_at DESC,event_id DESC LIMIT ?""",
                    (tenant, owner, bounded_limit),
                ).fetchall()
        return [dict(row) for row in rows]
