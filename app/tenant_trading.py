from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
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


@dataclass(frozen=True)
class OrderIntentMetadata:
    intent_id: str
    tenant_id: str
    bot_id: str
    client_order_id: str
    symbol: str
    side: str
    order_type: str
    quantity: str
    limit_price: str | None
    status: str
    replayed: bool = False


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

    async def set_strategy_enabled(
        self, *, context: TenantContext, strategy_id: str, enabled: bool,
        actor_user_id: str,
    ) -> StrategyMetadata:
        tenant = self._tenant(context)
        strategy = self._uuid(strategy_id, "strategy id")
        actor = self._uuid(actor_user_id, "actor id")
        if not isinstance(enabled, bool):
            raise TenantTradingError("Strategy enabled must be a boolean")
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                UPDATE strategy_configs
                SET enabled=$2, updated_at=now()
                WHERE id=$1::uuid
                RETURNING id, tenant_id, name, strategy_key, enabled
                """,
                strategy, enabled,
            )
            if row is None:
                raise TenantTradingError("Strategy not found")
            if not enabled:
                await conn.execute(
                    """
                    UPDATE bot_instances SET state='stopped', updated_at=now()
                    WHERE strategy_config_id=$1::uuid
                    """,
                    strategy,
                )
                await conn.execute(
                    """
                    DELETE FROM worker_leases
                    WHERE bot_id IN (
                      SELECT id FROM bot_instances WHERE strategy_config_id=$1::uuid
                    )
                    """,
                    strategy,
                )
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, $3, 'strategy', $4,
                        jsonb_build_object('enabled',$5))
                """,
                tenant.tenant_id, actor,
                "strategy.enabled" if enabled else "strategy.disabled",
                strategy, enabled,
            )
        return StrategyMetadata(
            strategy_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            name=row["name"], strategy_key=row["strategy_key"],
            enabled=row["enabled"],
        )

    async def create_bot(
        self, *, context: TenantContext, broker_account_id: str,
        strategy_id: str | None, mode: str,
    ) -> BotMetadata:
        tenant = self._tenant(context)
        account = self._uuid(broker_account_id, "broker account id")
        runtime_mode = mode.upper() if isinstance(mode, str) else ""
        if runtime_mode not in {"PAPER", "TESTNET"}:
            raise TenantTradingError("Only PAPER and TESTNET bot modes are permitted")
        if not strategy_id:
            raise TenantTradingError("A strategy is required for every bot")
        strategy = self._uuid(strategy_id, "strategy id")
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

    async def start_bot(self, *, context: TenantContext, bot_id: str) -> BotMetadata:
        tenant = self._tenant(context)
        bot = self._uuid(bot_id, "bot id")
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                UPDATE bot_instances b
                SET state='starting', updated_at=now()
                WHERE b.id=$1::uuid AND b.state='stopped'
                  AND b.mode IN ('PAPER','TESTNET')
                  AND EXISTS (
                    SELECT 1 FROM broker_accounts a
                    WHERE a.tenant_id=b.tenant_id AND a.id=b.broker_account_id
                      AND a.status='verified' AND a.environment=b.mode
                      AND a.broker='BINANCE_SPOT'
                  )
                  AND EXISTS (
                    SELECT 1 FROM strategy_configs s
                    WHERE s.tenant_id=b.tenant_id AND s.id=b.strategy_config_id
                      AND s.enabled=TRUE
                  )
                RETURNING b.id, b.tenant_id, b.broker_account_id,
                          b.strategy_config_id, b.mode, b.state
                """,
                bot,
            )
            if row is None:
                raise TenantTradingError(
                    "Bot cannot start: it must be stopped with a verified account and enabled strategy"
                )
            await conn.execute(
                """
                INSERT INTO outbox_events
                    (tenant_id, aggregate_type, aggregate_id, event_type, payload)
                VALUES ($1::uuid, 'bot', $2, 'bot.start_requested',
                        jsonb_build_object('mode',$3))
                """,
                tenant.tenant_id, bot, row["mode"],
            )
        return BotMetadata(
            bot_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            broker_account_id=str(row["broker_account_id"]),
            strategy_id=str(row["strategy_config_id"]) if row["strategy_config_id"] else None,
            mode=row["mode"], state=row["state"],
        )

    async def stop_bot(self, *, context: TenantContext, bot_id: str) -> BotMetadata:
        tenant = self._tenant(context)
        bot = self._uuid(bot_id, "bot id")
        async with self.database.tenant_transaction(tenant) as conn:
            row = await conn.fetchrow(
                """
                UPDATE bot_instances
                SET state='stopped', updated_at=now()
                WHERE id=$1::uuid AND state <> 'stopped'
                RETURNING id, tenant_id, broker_account_id,
                          strategy_config_id, mode, state
                """,
                bot,
            )
            if row is None:
                raise TenantTradingError("Bot not found or already stopped")
            await conn.execute("DELETE FROM worker_leases WHERE bot_id=$1::uuid", bot)
            await conn.execute(
                """
                INSERT INTO outbox_events
                    (tenant_id, aggregate_type, aggregate_id, event_type, payload)
                VALUES ($1::uuid, 'bot', $2, 'bot.stop_requested', '{}'::jsonb)
                """,
                tenant.tenant_id, bot,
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

    async def create_paper_order_intent(
        self, *, context: TenantContext, bot_id: str,
        idempotency_key: str, client_order_id: str, symbol: str,
        side: str, order_type: str, quantity: str,
        limit_price: str | None = None,
    ) -> OrderIntentMetadata:
        """Queue a tenant-scoped PAPER intent only; this method never calls an exchange."""
        tenant = self._tenant(context)
        bot = self._uuid(bot_id, "bot id")
        if not isinstance(idempotency_key, str) or not 8 <= len(idempotency_key) <= 128:
            raise TenantTradingError("Idempotency key must contain 8 to 128 characters")
        if not isinstance(client_order_id, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", client_order_id):
            raise TenantTradingError("Invalid client order id")
        clean_symbol = symbol.upper() if isinstance(symbol, str) else ""
        if not re.fullmatch(r"[A-Z0-9]{5,20}", clean_symbol):
            raise TenantTradingError("Invalid Spot symbol")
        clean_side = side.upper() if isinstance(side, str) else ""
        clean_type = order_type.upper() if isinstance(order_type, str) else ""
        if clean_side not in {"BUY", "SELL"}:
            raise TenantTradingError("Order side must be BUY or SELL")
        if clean_type not in {"MARKET", "LIMIT"}:
            raise TenantTradingError("Order type must be MARKET or LIMIT")
        try:
            qty = Decimal(str(quantity))
            price = Decimal(str(limit_price)) if limit_price is not None else None
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise TenantTradingError("Invalid order quantity or limit price") from exc
        if not qty.is_finite() or qty <= 0 or qty > Decimal("1000000000000"):
            raise TenantTradingError("Order quantity must be finite and positive")
        if clean_type == "LIMIT" and (price is None or not price.is_finite() or price <= 0):
            raise TenantTradingError("LIMIT orders require a positive finite limit price")
        if clean_type == "MARKET" and price is not None:
            raise TenantTradingError("MARKET orders must not include a limit price")
        async with self.database.tenant_transaction(tenant) as conn:
            eligible = await conn.fetchrow(
                """
                SELECT b.id, b.mode
                FROM bot_instances b
                JOIN broker_accounts a
                  ON a.tenant_id=b.tenant_id AND a.id=b.broker_account_id
                JOIN strategy_configs s
                  ON s.tenant_id=b.tenant_id AND s.id=b.strategy_config_id
                WHERE b.id=$1::uuid
                  AND b.state IN ('starting','running')
                  AND b.mode='PAPER'
                  AND a.status='verified' AND a.environment='PAPER'
                  AND a.broker='BINANCE_SPOT' AND s.enabled=TRUE
                """,
                bot,
            )
            if eligible is None:
                raise TenantTradingError("PAPER bot is not eligible to accept order intents")
            payload = {
                "symbol": clean_symbol, "side": clean_side,
                "order_type": clean_type, "quantity": format(qty, "f"),
                "limit_price": format(price, "f") if price is not None else None,
            }
            row = await conn.fetchrow(
                """
                INSERT INTO order_intents
                    (tenant_id, bot_id, idempotency_key, client_order_id,
                     symbol, side, order_type, quantity, limit_price,
                     status, request_payload)
                VALUES ($1::uuid, $2::uuid, $3, $4, $5, $6, $7,
                        $8::numeric, $9::numeric, 'queued', $10::jsonb)
                ON CONFLICT (tenant_id, bot_id, idempotency_key) DO NOTHING
                RETURNING id, tenant_id, bot_id, client_order_id, symbol,
                          side, order_type, quantity, limit_price, status
                """,
                tenant.tenant_id, bot, idempotency_key, client_order_id,
                clean_symbol, clean_side, clean_type, format(qty, "f"),
                format(price, "f") if price is not None else None,
                json.dumps(payload),
            )
            replayed = False
            if row is None:
                row = await conn.fetchrow(
                    """
                    SELECT id, tenant_id, bot_id, client_order_id, symbol,
                           side, order_type, quantity, limit_price, status
                    FROM order_intents
                    WHERE bot_id=$1::uuid AND idempotency_key=$2
                    """,
                    bot, idempotency_key,
                )
                if row is None:
                    raise TenantTradingError("Order intent conflict could not be resolved")
                if (
                    row["client_order_id"] != client_order_id
                    or row["symbol"] != clean_symbol
                    or row["side"] != clean_side
                    or row["order_type"] != clean_type
                    or Decimal(str(row["quantity"])) != qty
                    or (Decimal(str(row["limit_price"])) if row["limit_price"] is not None else None) != price
                ):
                    raise TenantTradingError("Idempotency key was already used for a different order")
                replayed = True
            else:
                await conn.execute(
                    """
                    INSERT INTO outbox_events
                        (tenant_id, aggregate_type, aggregate_id, event_type, payload)
                    VALUES ($1::uuid, 'order_intent', $2, 'paper.order_intent_queued',
                            jsonb_build_object('bot_id',$3,'symbol',$4))
                    """,
                    tenant.tenant_id, str(row["id"]), bot, clean_symbol,
                )
        return OrderIntentMetadata(
            intent_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            bot_id=str(row["bot_id"]), client_order_id=row["client_order_id"],
            symbol=row["symbol"], side=row["side"], order_type=row["order_type"],
            quantity=str(row["quantity"]),
            limit_price=str(row["limit_price"]) if row["limit_price"] is not None else None,
            status=row["status"], replayed=replayed,
        )
