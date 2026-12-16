from __future__ import annotations

import json
import re
from dataclasses import dataclass
from uuid import UUID

from .tenant_db import TenantContext, TenantDatabase


class TenantTradingError(ValueError):
    pass


@dataclass(frozen=True)
class StrategyMetadata:
    strategy_id: str
    tenant_id: str
    name: str
    strategy_key: str
    enabled: bool


@dataclass(frozen=True)
class BotMetadata:
    bot_id: str
    tenant_id: str
    broker_account_id: str
    strategy_id: str | None
    mode: str
    state: str


class TenantTradingService:
    """Tenant-isolated strategy and bot domain operations; no broker execution."""

    def __init__(self, database: TenantDatabase):
        self.database = database

    @staticmethod
    def _uuid(value: str, field: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError) as exc:
            raise TenantTradingError(f"Invalid {field}") from exc

    @staticmethod
    def _tenant(context: TenantContext) -> TenantContext:
        validated = context.validated()
        if validated.platform_admin:
            raise TenantTradingError("Tenant context is required")
        return validated

    async def create_strategy(
        self, *, context: TenantContext, actor_user_id: str,
        name: str, strategy_key: str, config: dict,
    ) -> StrategyMetadata:
        tenant = self._tenant(context)
        actor = self._uuid(actor_user_id, "actor id")
        clean_name = name.strip() if isinstance(name, str) else ""
        key = strategy_key.strip().lower() if isinstance(strategy_key, str) else ""
        if not 1 <= len(clean_name) <= 80:
            raise TenantTradingError("Strategy name must contain 1 to 80 characters")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,63}", key):
            raise TenantTradingError("Invalid strategy key")
        if not isinstance(config, dict) or len(json.dumps(config)) > 16384:
            raise TenantTradingError("Strategy config must be a JSON object up to 16 KB")
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO strategy_configs
                    (tenant_id, name, strategy_key, config, enabled, created_by)
                VALUES ($1::uuid, $2, $3, $4::jsonb, FALSE, $5::uuid)
                RETURNING id, tenant_id, name, strategy_key, enabled
                """,
                tenant.tenant_id, clean_name, key, json.dumps(config), actor,
            )
        return StrategyMetadata(
            strategy_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            name=row["name"], strategy_key=row["strategy_key"],
            enabled=row["enabled"],
        )

    async def list_strategies(self, *, context: TenantContext) -> list[StrategyMetadata]:
        tenant = self._tenant(context)
        async with self.database.tenant_transaction(tenant) as conn:
            rows = await conn.fetch(
                """
                SELECT id, tenant_id, name, strategy_key, enabled
                FROM strategy_configs ORDER BY created_at DESC
                """
            )
        return [StrategyMetadata(
            strategy_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            name=row["name"], strategy_key=row["strategy_key"],
            enabled=row["enabled"],
        ) for row in rows]

    async def create_bot(
        self, *, context: TenantContext, broker_account_id: str,
        strategy_id: str | None, mode: str,
    ) -> BotMetadata:
        tenant = self._tenant(context)
        account = self._uuid(broker_account_id, "broker account id")
        strategy = self._uuid(strategy_id, "strategy id") if strategy_id else None
        runtime_mode = mode.upper() if isinstance(mode, str) else ""
        if runtime_mode not in {"PAPER", "TESTNET"}:
            raise TenantTradingError("Only PAPER and TESTNET bot modes are permitted")
        async with self.database.tenant_transaction(tenant) as conn:
            account_row = await conn.fetchrow(
                """
                SELECT id, environment, status FROM broker_accounts
                WHERE id=$1::uuid AND status='verified'
                  AND environment=$2 AND broker='BINANCE_SPOT'
                """,
                account, runtime_mode,
            )
            if account_row is None:
                raise TenantTradingError("Verified broker account for this mode is unavailable")
            if strategy:
                strategy_row = await conn.fetchrow(
                    "SELECT id FROM strategy_configs WHERE id=$1::uuid",
                    strategy,
                )
                if strategy_row is None:
                    raise TenantTradingError("Strategy is unavailable")
            row = await conn.fetchrow(
                """
                INSERT INTO bot_instances
                    (tenant_id, broker_account_id, strategy_config_id, mode, state)
                VALUES ($1::uuid, $2::uuid, $3::uuid, $4, 'stopped')
                RETURNING id, tenant_id, broker_account_id, strategy_config_id, mode, state
                """,
                tenant.tenant_id, account, strategy, runtime_mode,
            )
        return BotMetadata(
            bot_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            broker_account_id=str(row["broker_account_id"]),
            strategy_id=str(row["strategy_config_id"]) if row["strategy_config_id"] else None,
            mode=row["mode"], state=row["state"],
        )

    async def list_bots(self, *, context: TenantContext) -> list[BotMetadata]:
        tenant = self._tenant(context)
        async with self.database.tenant_transaction(tenant) as conn:
            rows = await conn.fetch(
                """
                SELECT id, tenant_id, broker_account_id, strategy_config_id, mode, state
                FROM bot_instances ORDER BY created_at DESC
                """
            )
        return [BotMetadata(
            bot_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            broker_account_id=str(row["broker_account_id"]),
            strategy_id=str(row["strategy_config_id"]) if row["strategy_config_id"] else None,
            mode=row["mode"], state=row["state"],
        ) for row in rows]
