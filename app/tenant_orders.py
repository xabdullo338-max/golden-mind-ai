from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

from .tenant_db import TenantContext, TenantDatabase


class TenantOrderError(ValueError):
    pass


@dataclass(frozen=True)
class OrderIntent:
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
    idempotent_replay: bool = False


class TenantOrderService:
    """Accepts tenant-scoped PAPER intents only; never submits broker orders."""

    def __init__(self, database: TenantDatabase):
        self.database = database

    @staticmethod
    def _uuid(value: str, field: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError) as exc:
            raise TenantOrderError(f"Invalid {field}") from exc

    @staticmethod
    def _decimal(value, field: str) -> Decimal:
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise TenantOrderError(f"Invalid {field}") from exc
        if not number.is_finite() or number <= 0:
            raise TenantOrderError(f"{field} must be a finite positive number")
        if number.adjusted() > 15 or number.as_tuple().exponent < -12:
            raise TenantOrderError(f"{field} precision or magnitude is out of range")
        return number

    async def create_paper_intent(
        self, *, context: TenantContext, bot_id: str, idempotency_key: str,
        client_order_id: str, symbol: str, side: str, order_type: str,
        quantity, limit_price=None,
    ) -> OrderIntent:
        tenant = context.validated()
        if tenant.platform_admin:
            raise TenantOrderError("Tenant context is required")
        bot = self._uuid(bot_id, "bot id")
        key = idempotency_key.strip() if isinstance(idempotency_key, str) else ""
        client_id = client_order_id.strip() if isinstance(client_order_id, str) else ""
        ticker = symbol.strip().upper() if isinstance(symbol, str) else ""
        direction = side.upper() if isinstance(side, str) else ""
        kind = order_type.upper() if isinstance(order_type, str) else ""
        if not 8 <= len(key) <= 128 or not re.fullmatch(r"[A-Za-z0-9._:-]+", key):
            raise TenantOrderError("Invalid idempotency key")
        if not 1 <= len(client_id) <= 64 or not re.fullmatch(r"[A-Za-z0-9._:-]+", client_id):
            raise TenantOrderError("Invalid client order id")
        if not re.fullmatch(r"[A-Z0-9]{5,20}", ticker):
            raise TenantOrderError("Invalid Spot symbol")
        if direction not in {"BUY", "SELL"}:
            raise TenantOrderError("Side must be BUY or SELL")
        if kind not in {"MARKET", "LIMIT"}:
            raise TenantOrderError("Order type must be MARKET or LIMIT")
        amount = self._decimal(quantity, "quantity")
        price = self._decimal(limit_price, "limit price") if limit_price is not None else None
        if kind == "LIMIT" and price is None:
            raise TenantOrderError("Limit price is required for LIMIT orders")
        if kind == "MARKET" and price is not None:
            raise TenantOrderError("Limit price is not allowed for MARKET orders")

        async with self.database.tenant_transaction(tenant) as conn:
            eligible = await conn.fetchrow(
                """
                SELECT b.id
                FROM bot_instances b
                JOIN broker_accounts a
                  ON a.tenant_id=b.tenant_id AND a.id=b.broker_account_id
                JOIN strategy_configs s
                  ON s.tenant_id=b.tenant_id AND s.id=b.strategy_config_id
                WHERE b.id=$1::uuid AND b.mode='PAPER' AND b.state='running'
                  AND a.broker='BINANCE_SPOT' AND a.environment='PAPER'
                  AND a.status='verified' AND s.enabled=TRUE
                FOR UPDATE OF b
                """,
                bot,
            )
            if eligible is None:
                raise TenantOrderError("Only running PAPER bots with verified account and enabled strategy can accept intents")

            row = await conn.fetchrow(
                """
                INSERT INTO order_intents
                    (tenant_id, bot_id, idempotency_key, client_order_id,
                     symbol, side, order_type, quantity, limit_price, status)
                VALUES ($1::uuid, $2::uuid, $3, $4, $5, $6, $7, $8, $9, 'accepted')
                ON CONFLICT (tenant_id, bot_id, idempotency_key) DO NOTHING
                RETURNING id, tenant_id, bot_id, client_order_id, symbol, side,
                          order_type, quantity, limit_price, status
                """,
                tenant.tenant_id, bot, key, client_id, ticker, direction, kind,
                amount, price,
            )
            replay = False
            if row is None:
                row = await conn.fetchrow(
                    """
                    SELECT id, tenant_id, bot_id, client_order_id, symbol, side,
                           order_type, quantity, limit_price, status
                    FROM order_intents
                    WHERE bot_id=$1::uuid AND idempotency_key=$2
                    """,
                    bot, key,
                )
                if row is None:
                    raise TenantOrderError("Idempotency conflict could not be resolved")
                same = (
                    row["client_order_id"] == client_id
                    and row["symbol"] == ticker and row["side"] == direction
                    and row["order_type"] == kind
                    and Decimal(str(row["quantity"])) == amount
                    and (Decimal(str(row["limit_price"])) if row["limit_price"] is not None else None) == price
                )
                if not same:
                    raise TenantOrderError("Idempotency key was already used for a different order")
                replay = True
            else:
                await conn.execute(
                    """
                    INSERT INTO outbox_events
                        (tenant_id, aggregate_type, aggregate_id, event_type, payload)
                    VALUES ($1::uuid, 'order_intent', $2, 'paper.order_intent_accepted',
                            jsonb_build_object('bot_id',$3,'symbol',$4,'side',$5))
                    """,
                    tenant.tenant_id, str(row["id"]), bot, ticker, direction,
                )

        return OrderIntent(
            intent_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            bot_id=str(row["bot_id"]), client_order_id=row["client_order_id"],
            symbol=row["symbol"], side=row["side"], order_type=row["order_type"],
            quantity=str(row["quantity"]),
            limit_price=str(row["limit_price"]) if row["limit_price"] is not None else None,
            status=row["status"], idempotent_replay=replay,
        )
