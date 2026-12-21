from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .position_engine import PositionEngine
from .order_lifecycle import OrderLifecycle, OrderStatus, OrderUpdate
from .pending_orders import PendingOrderStore
from .kill_switch import EmergencySafetySystem


class RecoveryPhase(str, Enum):
    IDLE = "IDLE"
    RECONCILING = "RECONCILING"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class RecoveryResult:
    account_id: str
    broker_balances: dict[str, float]
    broker_positions: list[dict[str, Any]]
    broker_open_orders: list[dict[str, Any]]
    confirmed: bool
    reason: str = ""
    broker_executions: list[dict[str, Any]] = field(default_factory=list)


class BrokerRecovery:
    """Rebuild runtime state from broker truth after restart/reconnect."""

    def __init__(self, accounts, portfolio_state, journal, positions: PositionEngine | None = None,
                 lifecycle: OrderLifecycle | None = None,
                 pending_orders: PendingOrderStore | None = None,
                 emergency: EmergencySafetySystem | None = None,
                 execution_coordinator: Any | None = None):
        self.accounts = accounts
        self.portfolio_state = portfolio_state
        self.journal = journal
        self.positions = positions
        self.lifecycle = lifecycle
        self._phase: dict[str, RecoveryPhase] = {}
        self.pending_orders = pending_orders
        self.emergency = emergency
        self.execution_coordinator = execution_coordinator
        self._recovery_locks: dict[str, asyncio.Lock] = {}

    def phase(self, account_id: str) -> RecoveryPhase:
        return self._phase.get(account_id, RecoveryPhase.IDLE)

    async def recover_account(self, account_id: str) -> RecoveryResult:
        # Serialize reconnect/startup/manual recovery per account. Concurrent
        # snapshots must never race pending-order resolution or position hydration.
        lock = self._recovery_locks.setdefault(account_id, asyncio.Lock())
        async with lock:
            return await self._recover_account_locked(account_id)

    async def _recover_account_locked(self, account_id: str) -> RecoveryResult:
        managed = self.accounts.accounts.get(account_id)
        if not managed or not managed.enabled:
            self._phase[account_id] = RecoveryPhase.FAILED
            return RecoveryResult(account_id, {}, [], [], False, "account unavailable")

        adapter = managed.adapter
        self._phase[account_id] = RecoveryPhase.RECONCILING
        if self.execution_coordinator is not None and hasattr(self.execution_coordinator, "begin_recovery"):
            self.execution_coordinator.begin_recovery(account_id)
        try:
            balances = await adapter.get_balance()
            positions = await adapter.get_positions()
            open_orders = await adapter.get_open_orders()

            if self.lifecycle is not None:
                self._hydrate_open_orders(
                    adapter.account.account_id,
                    adapter.account.broker,
                    open_orders,
                )
            if self.pending_orders is not None:
                await self._reconcile_pending_orders(
                    adapter.account.account_id,
                    adapter,
                )
                unresolved = self.pending_orders.list_account(
                    account_id, adapter.account.broker
                )
                if unresolved:
                    reason = (
                        f"{len(unresolved)} pending order outcome(s) remain "
                        "unresolved after broker reconciliation"
                    )
                    self.portfolio_state.mark_unconfirmed(
                        account_id, adapter.account.broker
                    )
                    if self.emergency is not None:
                        await self.emergency.freeze_account(account_id, reason)
                    self._phase[account_id] = RecoveryPhase.FAILED
                    return RecoveryResult(
                        account_id,
                        balances,
                        positions,
                        open_orders,
                        False,
                        reason,
                    )

            executions = await adapter.get_account_trades()
            if executions is not None:
                execution_check = self._validate_order_executions(open_orders, executions)
                if not execution_check[0]:
                    reason = execution_check[1]
                    self.portfolio_state.mark_unconfirmed(account_id, adapter.account.broker)
                    if self.emergency is not None:
                        await self.emergency.freeze_account(account_id, reason)
                    self._phase[account_id] = RecoveryPhase.FAILED
                    return RecoveryResult(account_id, balances, positions, open_orders, False, reason)

            if self.positions is not None:
                positions_reconciled = await adapter.hydrate_positions(
                    self.positions, account_id, positions
                )
                if not positions_reconciled:
                    positions_reconciled = await self._hydrate_positions(adapter, positions)
                if not positions_reconciled:
                    reason = "broker position history is incomplete; position state cannot be proven"
                    self.portfolio_state.mark_unconfirmed(
                        account_id, adapter.account.broker
                    )
                    if self.emergency is not None:
                        await self.emergency.freeze_account(account_id, reason)
                    self._phase[account_id] = RecoveryPhase.FAILED
                    return RecoveryResult(
                        account_id,
                        balances,
                        positions,
                        open_orders,
                        False,
                        reason,
                    )

            # Position hydration above replaces in-memory positions with
            # broker-authoritative quantities. Align every recovered order's
            # durable execution watermark with those already-reflected fills,
            # including fills whose price arrived late or was unavailable.
            if self.lifecycle is not None and self.execution_coordinator is not None:
                ledger = getattr(self.execution_coordinator, "execution_ledger", None)
                if ledger is not None:
                    for recovered_order in self.lifecycle.snapshot():
                        if (
                            recovered_order.account_id == account_id
                            and recovered_order.broker.upper() == adapter.account.broker.upper()
                        ):
                            ledger.synchronize(
                                recovered_order.client_order_id,
                                recovered_order.executed_quantity,
                                account_id=account_id,
                                broker=adapter.account.broker,
                            )
            # PAPER is an in-process simulation and does not have a broker-
            # authoritative OCO order-list to reconcile. Do not apply the
            # TESTNET/LIVE protective-OCO invariant to simulated positions.
            # TESTNET/LIVE must still fail closed when protection cannot be
            # proven from broker truth.
            protective_lists = await adapter.get_protective_order_lists()
            if protective_lists is not None and not adapter.account.is_simulated:
                protection_ok, protection_reason = self._validate_protective_oco_state(
                    positions, protective_lists
                )
                if not protection_ok:
                    reason = protection_reason
                    self.portfolio_state.mark_unconfirmed(account_id, adapter.account.broker)
                    if self.emergency is not None:
                        await self.emergency.freeze_account(account_id, reason)
                    self._phase[account_id] = RecoveryPhase.FAILED
                    return RecoveryResult(
                        account_id, balances, positions, open_orders, False, reason,
                        executions or [],
                    )
            self.portfolio_state.reconcile(
                account_id=account_id,
                broker=adapter.account.broker,
                balances=balances,
                positions=positions,
                open_orders=open_orders,
                executions=executions or [],
            )
            # A previous emergency freeze may have been caused by a transient
            # broker disconnect or unresolved execution. Once broker truth is
            # fully reconciled, clear the account-level freeze so the guarded
            # bot can resume. Global kill-switch state remains untouched.
            if self.emergency is not None:
                await self.emergency.recover_account(
                    account_id,
                    reason="broker balances, positions, orders and executions reconciled",
                )
            self._phase[account_id] = RecoveryPhase.CONFIRMED
            return RecoveryResult(
                account_id,
                balances,
                positions,
                open_orders,
                True,
                "broker balances, positions, orders and executions reconciled",
                executions or [],
            )
        except Exception as exc:
            self.portfolio_state.mark_unconfirmed(
                account_id, adapter.account.broker
            )
            if self.emergency is not None:
                await self.emergency.freeze_account(
                    account_id, f"broker recovery failed: {type(exc).__name__}"
                )
            self._phase[account_id] = RecoveryPhase.FAILED
            detail = str(exc).strip()
            reason = f"recovery failed: {type(exc).__name__}"
            if detail:
                reason += f": {detail}"
            return RecoveryResult(
                account_id,
                {},
                [],
                [],
                False,
                reason,
            )

        finally:
            if self.execution_coordinator is not None and hasattr(self.execution_coordinator, "end_recovery"):
                # Broker events received during the snapshot are still
                # authoritative. Apply them even when the snapshot failed;
                # the account remains unconfirmed/frozen, so new orders stay
                # blocked while lifecycle and fill state are not silently lost.
                await self.execution_coordinator.end_recovery(
                    account_id, flush_deferred=True
                )

    @staticmethod
    def _validate_protective_oco_state(
        positions: list[dict[str, Any]],
        protective_lists: list[dict[str, Any]],
    ) -> tuple[bool, str]:
        """Ensure every positive Spot position has an active GMAI OCO pair."""
        active_by_symbol: dict[str, list[dict[str, Any]]] = {}
        for item in protective_lists:
            status = str(item.get("listStatusType") or "").upper()
            if status not in {"EXEC_STARTED", "EXECUTING"}:
                continue
            orders = item.get("orders") or item.get("orderReports") or []
            symbols = {str(o.get("symbol") or "").upper() for o in orders}
            # Only accept an OCO explicitly owned by GMAI as the bot's
            # protective pair. A manually-created SELL OCO must not silently
            # satisfy the bot's protection invariant.
            list_client_id = str(item.get("listClientOrderId") or "").upper()
            sell_legs = [
                o for o in orders
                if str(o.get("side") or "").upper() == "SELL"
                and (
                    list_client_id.startswith("GMAI-OCO-")
                    or str(o.get("clientOrderId") or "").upper().startswith("GMAI-OCO-")
                )
            ]
            for symbol in symbols:
                if symbol:
                    active_by_symbol.setdefault(symbol, []).append({"list": item, "legs": sell_legs})
        for position in positions:
            asset = str(position.get("asset") or "").upper()
            qty = float(position.get("quantity", 0.0) or 0.0)
            if not asset or qty <= 0:
                continue
            symbol = f"{asset}USDT"
            valid = False
            for candidate in active_by_symbol.get(symbol, []):
                legs = candidate["legs"]
                if len(legs) < 2:
                    continue
                has_tp = any(
                    str(leg.get("type") or "").upper() in {"LIMIT", "LIMIT_MAKER"}
                    and float(leg.get("origQty", leg.get("quantity", 0.0)) or 0.0) >= qty * (1 - 1e-6)
                    for leg in legs
                )
                has_sl = any(
                    str(leg.get("type") or "").upper() in {"STOP_LOSS", "STOP_LOSS_LIMIT"}
                    and float(leg.get("origQty", leg.get("quantity", 0.0)) or 0.0) >= qty * (1 - 1e-6)
                    for leg in legs
                )
                if has_tp and has_sl:
                    valid = True
                    break
            if not valid:
                return False, f"active protective OCO missing for {symbol}"
        return True, ""
    @staticmethod
    def _validate_order_executions(
        orders: list[dict[str, Any]],
        executions: list[dict[str, Any]],
    ) -> tuple[bool, str]:
        """Verify broker order cumulative fills against broker execution facts."""
        totals: dict[tuple[str, str, str], float] = {}
        for execution in executions:
            key = (
                str(execution.get("clientOrderId") or "").strip(),
                str(execution.get("brokerOrderId") or "").strip(),
                str(execution.get("symbol") or "").upper().strip(),
            )
            if not key[0] and not key[1]:
                continue
            totals[key] = totals.get(key, 0.0) + float(execution.get("quantity", 0.0) or 0.0)

        for order in orders:
            try:
                executed = float(order.get("executedQty", order.get("executed_quantity", 0.0)) or 0.0)
            except (TypeError, ValueError):
                return False, "broker order contains invalid executed quantity"
            if executed <= 0:
                continue

            client_id = str(order.get("clientOrderId") or "").strip()
            broker_id = str(order.get("orderId", order.get("broker_order_id")) or "").strip()
            symbol = str(order.get("symbol") or "").upper().strip()
            observed = max(
                totals.get((client_id, broker_id, symbol), 0.0),
                totals.get((client_id, "", symbol), 0.0),
                totals.get(("", broker_id, symbol), 0.0),
            )
            tolerance = max(1e-8, executed * 1e-6)
            if abs(observed - executed) > tolerance:
                return False, (
                    f"broker execution mismatch for {client_id or broker_id or symbol}: "
                    f"order={executed} executions={observed}"
                )
        return True, ""

    async def _hydrate_positions(self, adapter, positions: list[dict[str, Any]]) -> bool:
        reconstructed: dict[str, tuple[float, float, float]] = {}
        expected_symbols = {
            str(p.get("asset", "")).upper()
            for p in positions
            if str(p.get("asset", "")).strip() and float(p.get("quantity", 0.0)) > 0
        }
        for position in positions:
            asset = str(position.get("asset", "")).upper()
            broker_qty = float(position.get("quantity", 0.0))
            if not asset or broker_qty <= 0:
                continue

            symbol = f"{asset}USDT"
            trades = await adapter.get_trade_history(symbol, limit=1000)
            qty = 0.0
            cost = 0.0
            realized = 0.0
            complete = True

            for trade in sorted(trades, key=lambda t: (int(t.get("time", 0)), int(t.get("id", 0)))):
                trade_qty = float(trade.get("qty", 0.0))
                price = float(trade.get("price", 0.0))
                if trade_qty <= 0 or price <= 0:
                    continue

                commission = float(trade.get("commission", 0.0) or 0.0)
                commission_asset = str(trade.get("commissionAsset", "")).upper()
                is_buy = bool(trade.get("isBuyer", str(trade.get("side", "")).upper() == "BUY"))

                if is_buy:
                    received_qty = trade_qty - commission if commission_asset == asset else trade_qty
                    qty += received_qty
                    cost += trade_qty * price
                    if commission_asset == "USDT":
                        cost += commission
                else:
                    if trade_qty > qty + 1e-10:
                        complete = False
                        break
                    avg = cost / qty if qty > 0 else 0.0
                    realized += trade_qty * (price - avg)
                    qty -= trade_qty
                    cost -= trade_qty * avg
                    if commission_asset == asset:
                        qty -= commission
                    elif commission_asset == "USDT":
                        realized -= commission

            tolerance = max(1e-8, broker_qty * 1e-6)
            if complete and abs(qty - broker_qty) <= tolerance and qty > 0 and cost >= 0:
                reconstructed[symbol] = (broker_qty, cost / qty, realized)

        if reconstructed and len(reconstructed) == len(expected_symbols):
            self.positions.clear_account(adapter.account.account_id)
            for symbol, (qty, avg, realized) in reconstructed.items():
                self.positions.hydrate(adapter.account.account_id, symbol, qty, avg, realized)
            return True

        if not expected_symbols:
            self.positions.clear_account(adapter.account.account_id)
            return True

        return False

    def _hydrate_open_orders(self, account_id: str, broker: str, open_orders: list[dict[str, Any]]) -> None:
        for order in open_orders:
            client_order_id = str(order.get("clientOrderId") or "").strip()
            symbol = str(order.get("symbol") or "").upper().strip()
            side = str(order.get("side") or "").upper().strip()
            status_name = str(order.get("status") or "NEW").upper().strip()
            if not client_order_id or not symbol or side not in {"BUY", "SELL"}:
                continue
            try:
                status = OrderStatus(status_name)
            except ValueError:
                status = OrderStatus.UNKNOWN
            if status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}:
                continue
            executed = float(order.get("executedQty", order.get("executed_quantity", 0.0)) or 0.0)
            original = float(order.get("origQty", order.get("original_quantity", 0.0)) or 0.0)
            if original <= 0 or executed < 0 or executed > original + 1e-10:
                continue
            avg = order.get("price")
            avg_price = float(avg) if avg not in (None, "", 0, "0") else None
            broker_order_id = order.get("orderId", order.get("broker_order_id"))
            update = OrderUpdate(
                broker=broker,
                account_id=account_id,
                client_order_id=client_order_id,
                status=status,
                symbol=symbol,
                executed_quantity=executed,
                average_price=avg_price,
                broker_order_id=str(broker_order_id) if broker_order_id is not None else None,
                side=side,
                original_quantity=original,
            )
            self.lifecycle.recover_open_order(update)

    async def _reconcile_pending_orders(self, account_id: str, adapter) -> None:
        if self.pending_orders is None or self.lifecycle is None:
            return
        pending = self.pending_orders.list_account(account_id, adapter.account.broker)
        for item in pending:
            broker_order = await adapter.get_order_by_client_id(
                item.symbol, item.client_order_id
            )
            if not broker_order:
                # Do not delete the pending record when the broker cannot
                # prove an outcome. The next recovery attempt must retry lookup.
                continue

            status_name = str(broker_order.get("status") or "UNKNOWN").upper()
            try:
                status = OrderStatus(status_name)
            except ValueError:
                status = OrderStatus.UNKNOWN

            if status is OrderStatus.UNKNOWN:
                continue

            executed = float(
                broker_order.get("executedQty", broker_order.get("executed_quantity", 0.0))
                or 0.0
            )
            original = float(
                broker_order.get("origQty", broker_order.get("original_quantity", item.quantity))
                or item.quantity
            )
            price = broker_order.get("avgPrice", broker_order.get("average_price"))
            avg_price = float(price) if price not in (None, "", 0, "0") else None

            update = OrderUpdate(
                broker=adapter.account.broker,
                account_id=account_id,
                client_order_id=item.client_order_id,
                status=status,
                symbol=item.symbol,
                executed_quantity=executed,
                average_price=avg_price,
                broker_order_id=(
                    str(broker_order.get("orderId", broker_order.get("broker_order_id")))
                    if broker_order.get("orderId", broker_order.get("broker_order_id")) is not None
                    else None
                ),
                side=item.side,
                original_quantity=original,
            )
            if self.execution_coordinator is not None:
                await self.execution_coordinator.broker_update(update, allow_during_recovery=True)
            else:
                self.lifecycle.apply(update)
            if status in {
                OrderStatus.FILLED,
                OrderStatus.CANCELED,
                OrderStatus.REJECTED,
                OrderStatus.EXPIRED,
            }:
                self.pending_orders.resolve(
                    account_id, item.client_order_id, adapter.account.broker
                )

    async def recover_all(self) -> list[RecoveryResult]:
        return [await self.recover_account(account_id) for account_id in self.accounts.accounts]
