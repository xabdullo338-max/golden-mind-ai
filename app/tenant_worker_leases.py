from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from uuid import UUID

from .tenant_db import TenantContext, TenantDatabase


class WorkerLeaseError(ValueError):
    pass


@dataclass(frozen=True)
class WorkerLease:
    bot_id: str
    executor_id: str
    runtime_mode: str
    lease_token: str
    lease_expires_at: object


class TenantWorkerLeaseService:
    """Single-executor lease boundary. Only token hashes are persisted."""

    def __init__(self, database: TenantDatabase):
        self.database = database

    @staticmethod
    def _uuid(value: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError) as exc:
            raise WorkerLeaseError("Invalid bot id") from exc

    @staticmethod
    def _validate_executor(executor_id: str) -> str:
        value = executor_id.strip() if isinstance(executor_id, str) else ""
        if not 1 <= len(value) <= 128 or not re.fullmatch(r"[A-Za-z0-9._:-]+", value):
            raise WorkerLeaseError("Invalid executor id")
        return value

    async def claim(
        self, *, context: TenantContext, bot_id: str, executor_id: str,
        runtime_mode: str, ttl_seconds: int = 30,
    ) -> WorkerLease:
        tenant = context.validated()
        if tenant.platform_admin:
            raise WorkerLeaseError("Tenant context is required")
        bot = self._uuid(bot_id)
        executor = self._validate_executor(executor_id)
        mode = runtime_mode.upper() if isinstance(runtime_mode, str) else ""
        if mode not in {"LOCAL", "SERVER"}:
            raise WorkerLeaseError("Runtime mode must be LOCAL or SERVER")
        if not 10 <= ttl_seconds <= 120:
            raise WorkerLeaseError("Lease TTL must be between 10 and 120 seconds")

        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        async with self.database.tenant_transaction(tenant) as conn:
            eligible = await conn.fetchrow(
                """
                SELECT b.id, b.mode
                FROM bot_instances b
                JOIN broker_accounts a
                  ON a.tenant_id=b.tenant_id AND a.id=b.broker_account_id
                WHERE b.id=$1::uuid
                  AND b.state IN ('starting','running')
                  AND a.status='verified'
                  AND a.environment=b.mode
                  AND b.mode IN ('PAPER','TESTNET')
                """,
                bot,
            )
            if eligible is None:
                raise WorkerLeaseError("Bot is not eligible for worker execution")
            row = await conn.fetchrow(
                """
                INSERT INTO worker_leases
                    (tenant_id, bot_id, executor_id, runtime_mode,
                     lease_token_hash, lease_expires_at, heartbeat_at)
                VALUES ($1::uuid, $2::uuid, $3, $4, $5, now() + make_interval(secs => $6), now())
                ON CONFLICT (tenant_id, bot_id) DO UPDATE
                SET executor_id=EXCLUDED.executor_id,
                    runtime_mode=EXCLUDED.runtime_mode,
                    lease_token_hash=EXCLUDED.lease_token_hash,
                    lease_expires_at=EXCLUDED.lease_expires_at,
                    heartbeat_at=now()
                WHERE worker_leases.lease_expires_at <= now()
                   OR worker_leases.executor_id=EXCLUDED.executor_id
                RETURNING bot_id, executor_id, runtime_mode, lease_expires_at
                """,
                tenant.tenant_id, bot, executor, mode, token_hash, ttl_seconds,
            )
            if row is None:
                raise WorkerLeaseError("Bot already has an active executor lease")
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, 'worker.lease_claimed', 'bot', $2,
                        jsonb_build_object('executor_id',$3,'runtime_mode',$4))
                """,
                tenant.tenant_id, bot, executor, mode,
            )
        return WorkerLease(
            bot_id=str(row["bot_id"]), executor_id=row["executor_id"],
            runtime_mode=row["runtime_mode"], lease_token=token,
            lease_expires_at=row["lease_expires_at"],
        )

    async def heartbeat(
        self, *, context: TenantContext, bot_id: str, executor_id: str,
        lease_token: str, ttl_seconds: int = 30,
    ) -> bool:
        tenant = context.validated()
        if tenant.platform_admin:
            raise WorkerLeaseError("Tenant context is required")
        bot = self._uuid(bot_id)
        executor = self._validate_executor(executor_id)
        if not isinstance(lease_token, str) or len(lease_token) < 32:
            raise WorkerLeaseError("Invalid lease token")
        if not 10 <= ttl_seconds <= 120:
            raise WorkerLeaseError("Lease TTL must be between 10 and 120 seconds")
        token_hash = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                UPDATE worker_leases
                SET heartbeat_at=now(), lease_expires_at=now() + make_interval(secs => $5)
                WHERE bot_id=$1::uuid AND executor_id=$2
                  AND lease_token_hash=$3 AND lease_expires_at > now()
                  AND tenant_id=$4::uuid
                RETURNING bot_id
                """,
                bot, executor, token_hash, tenant.tenant_id, ttl_seconds,
            )
        return row is not None

    async def release(
        self, *, context: TenantContext, bot_id: str, executor_id: str,
        lease_token: str,
    ) -> bool:
        tenant = context.validated()
        if tenant.platform_admin:
            raise WorkerLeaseError("Tenant context is required")
        bot = self._uuid(bot_id)
        executor = self._validate_executor(executor_id)
        if not isinstance(lease_token, str) or len(lease_token) < 32:
            raise WorkerLeaseError("Invalid lease token")
        token_hash = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                DELETE FROM worker_leases
                WHERE bot_id=$1::uuid AND executor_id=$2
                  AND lease_token_hash=$3 AND tenant_id=$4::uuid
                RETURNING bot_id
                """,
                bot, executor, token_hash, tenant.tenant_id,
            )
            if row is not None:
                await conn.execute(
                    """
                    INSERT INTO tenant_audit_events
                        (tenant_id, event_type, resource_type, resource_id, metadata)
                    VALUES ($1::uuid, 'worker.lease_released', 'bot', $2,
                            jsonb_build_object('executor_id',$3))
                    """,
                    tenant.tenant_id, bot, executor,
                )
        return row is not None
