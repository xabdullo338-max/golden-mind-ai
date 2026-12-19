from __future__ import annotations

from dataclasses import dataclass
from .event_bus import EventBus, TradingEvent
from .execution_ledger import ExecutionLedger
from .journal import JournalOrder, TradingJournal
from .order_lifecycle import OrderLifecycle, OrderStatus, OrderUpdate
from .position_engine import PositionEngine

@dataclass
class ExecutionCoordinator:
    """Bridges broker updates to lifecycle, journal, positions and events."""

    lifecycle: OrderLifecycle
    journal: TradingJournal
    event_bus: EventBus
    positions: PositionEngine | None = None
    execution_ledger: ExecutionLedger | None = None
    _recovery_accounts: set[str] | None = None
    _deferred_updates: dict[str, list[OrderUpdate]] | None = None

    def __post_init__(self):
        if self.execution_ledger is None:
            self.execution_ledger = ExecutionLedger()
        self._recovery_accounts = set()
        self._deferred_updates = {}

    def begin_recovery(self, account_id: str | None = None) -> None:
        # Isolate recovery event deferral by account so one broker snapshot
        # cannot pause websocket execution updates for unrelated accounts.
        self._recovery_accounts.add(account_id or "*")

    async def end_recovery(
        self, account_id: str | None = None, *, flush_deferred: bool = True
    ) -> None:
        key = account_id or "*"
        self._recovery_accounts.discard(key)
        deferred = list(self._deferred_updates.pop(key, []))
        if key == "*":
            for queued in self._deferred_updates.values():
                deferred.extend(queued)
            self._deferred_updates.clear()
        if not flush_deferred:
            return
        for update in deferred:
            await self.broker_update(update)

    async def submitted(self, account_id: str, broker: str, client_order_id: str,
                        symbol: str, side: str, quantity: float) -> None:
        self.journal.upsert_order(JournalOrder(
            client_order_id=client_order_id, account_id=account_id, broker=broker,
            symbol=symbol, side=side, quantity=quantity, status=OrderStatus.NEW.value,
        ))
        await self.event_bus.publish(TradingEvent.create(
            "ORDER_SUBMITTED", account_id, broker=broker,
            client_order_id=client_order_id, symbol=symbol, side=side, quantity=quantity,
        ))

    async def protective_oco_created(
        self,
        *,
        account_id: str,
        broker: str,
        symbol: str,
        quantity: float,
        stop_price: float,
        take_profit_price: float,
        client_order_id: str,
        broker_order_list_id: str | None = None,
    ) -> None:
        """Publish the authoritative result of a protective OCO placement.

        OCO lists are broker-managed protective controls rather than normal
        execution-lifecycle orders, so they are recorded as a dedicated event
        instead of being forced into OrderLifecycle.
        """
        await self.event_bus.publish(TradingEvent.create(
            "PROTECTIVE_OCO_CREATED",
            account_id,
            broker=broker,
            symbol=symbol,
            quantity=quantity,
            stop_price=stop_price,
            take_profit_price=take_profit_price,
            client_order_id=client_order_id,
            broker_order_list_id=broker_order_list_id,
        ))

    async def broker_update(self, update: OrderUpdate, *, allow_during_recovery: bool = False) -> OrderUpdate:
        if (
            ("*" in self._recovery_accounts or update.account_id in self._recovery_accounts)
            and not allow_during_recovery
        ):
            self._deferred_updates.setdefault(update.account_id, []).append(update)
            existing = self.lifecycle.get(update.client_order_id, update.account_id, update.broker)
            return existing or update
        existing = self.lifecycle.get(
            update.client_order_id,
            update.account_id,
            update.broker,
        )
        # Exact replay of the same broker state is idempotent. Do not emit a
        # second execution event or touch journal/position state.
        if existing == update:
            return existing

        applied = self.lifecycle.apply(update)

        # A delayed/duplicate broker event can be rejected by the lifecycle
        # state machine. Do not re-journal or re-publish the already accepted
        # state as a fresh execution event.
        if applied != update:
            return applied

        saved = self.journal.get_order(applied.client_order_id, applied.account_id, applied.broker) or {}
        side = str(saved.get("side") or applied.side or "").upper()
        is_fill = applied.status in {OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED}
        has_fill_price = applied.last_fill_price is not None or applied.average_price is not None

        # Do not advance the durable cumulative-execution watermark when a
        # position-changing fill has no usable price yet. Binance can deliver
        # status/quantity before its final price fields; a later enrichment
        # event must still produce the missing position delta.
        defer_ledger = bool(
            self.positions
            and side in {"BUY", "SELL"}
            and is_fill
            and applied.executed_quantity > 0
            and not has_fill_price
        )
        delta = 0.0 if defer_ledger else self.execution_ledger.delta(
            applied.client_order_id,
            applied.executed_quantity,
            account_id=applied.account_id,
            broker=applied.broker,
        )

        if self.positions and delta > 0 and is_fill and side in {"BUY", "SELL"}:
            fill_price = applied.last_fill_price or applied.average_price
            if fill_price is not None:
                self.positions.apply_fill(
                    applied.account_id, applied.symbol, side, delta, fill_price
                )

        self.journal.upsert_order(JournalOrder(
            client_order_id=applied.client_order_id,
            account_id=applied.account_id,
            broker=applied.broker,
            symbol=applied.symbol,
            side=str(saved.get("side") or applied.side or "UNKNOWN"),
            quantity=applied.executed_quantity,
            status=applied.status.value,
            broker_order_id=applied.broker_order_id,
        ))
        event_name = {
            OrderStatus.FILLED: "ORDER_FILLED",
            OrderStatus.PARTIALLY_FILLED: "ORDER_PARTIALLY_FILLED",
            OrderStatus.CANCELED: "ORDER_CANCELED",
            OrderStatus.REJECTED: "ORDER_REJECTED",
            OrderStatus.EXPIRED: "ORDER_EXPIRED",
        }.get(applied.status, "ORDER_UPDATE")
        await self.event_bus.publish(TradingEvent.create(
            event_name, applied.account_id, broker=applied.broker,
            client_order_id=applied.client_order_id, symbol=applied.symbol,
            status=applied.status.value, executed_quantity=delta,
            cumulative_executed_quantity=applied.executed_quantity,
            average_price=applied.average_price,
            broker_order_id=applied.broker_order_id,
        ))
        return applied
