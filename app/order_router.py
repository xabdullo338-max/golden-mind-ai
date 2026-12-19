from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from .account_manager import AccountManager
from .idempotency import OrderIdempotencyGuard
from .kill_switch import KillSwitch
from .order_models import OrderRequest
from .execution_gate import ExecutionGate
from .portfolio_state import PortfolioStateManager
from .portfolio import AccountSnapshot, DailyLossGuard
from .order_lifecycle import OrderLifecycle
from .risk_engine import RiskEngine
from .risk_snapshot import RiskSnapshotProvider
from .market_data import MarketTick
from .market_data_store import MarketDataStore
from .kill_switch import EmergencySafetySystem
from .pending_orders import PendingOrder, PendingOrderStore
from .account_freezes import AccountFreezeStore
from .circuit_breaker import CircuitBreaker
from .execution_coordinator import ExecutionCoordinator


class OrderRouter:
    def __init__(
        self,
        accounts: AccountManager,
        kill_switch: KillSwitch | None = None,
        idempotency: OrderIdempotencyGuard | None = None,
        execution_gate: ExecutionGate | None = None,
        portfolio_state: PortfolioStateManager | None = None,
        daily_loss_guard: DailyLossGuard | None = None,
        snapshot_provider: Callable[[str], AccountSnapshot | None] | None = None,
        lifecycle: OrderLifecycle | None = None,
        risk_engine: RiskEngine | None = None,
        risk_snapshot_provider: RiskSnapshotProvider | None = None,
        market_tick_provider: Callable[[str, str], Awaitable[Any | None]] | None = None,
        market_data_store: MarketDataStore | None = None,
        emergency: EmergencySafetySystem | None = None,
        pending_orders: PendingOrderStore | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        execution_coordinator: ExecutionCoordinator | None = None,
        account_freezes: AccountFreezeStore | None = None,
    ):
        self.accounts = accounts
        self.kill_switch = kill_switch or KillSwitch()
        self.idempotency = idempotency or OrderIdempotencyGuard()
        self.execution_gate = execution_gate
        self.portfolio_state = portfolio_state
        self.daily_loss_guard = daily_loss_guard or DailyLossGuard()
        self.snapshot_provider = snapshot_provider
        self.lifecycle = lifecycle
        self.risk_engine = risk_engine
        self.risk_snapshot_provider = risk_snapshot_provider
        self.market_tick_provider = market_tick_provider
        self.market_data_store = market_data_store
        self.emergency = emergency
        self.pending_orders = pending_orders
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.execution_coordinator = execution_coordinator
        self.account_freezes = account_freezes

    def _daily_loss_ok(self, account_id: str, *, live: bool) -> bool:
        # Simulated/testnet execution can proceed without a live account
        # snapshot. LIVE execution must have an actual risk snapshot.
        if not live:
            return True
        if self.snapshot_provider is None:
            return False
        snapshot = self.snapshot_provider(account_id)
        return snapshot is not None and self.daily_loss_guard.allowed(snapshot)

    async def _call_market_tick_provider(self, account_id: str, symbol: str) -> Any | None:
        """Support both account-aware and legacy symbol-only providers."""
        provider = self.market_tick_provider
        if provider is None:
            return None

        import inspect

        try:
            signature = inspect.signature(provider)
        except (TypeError, ValueError):
            # Some extension/callable objects do not expose a signature.
            # Prefer the current account-aware contract, then fall back to
            # the legacy symbol-only contract without swallowing provider
            # exceptions from either call.
            try:
                return await provider(account_id, symbol)
            except TypeError:
                return await provider(symbol)

        positional = [
            parameter
            for parameter in signature.parameters.values()
            if parameter.kind
            in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(
            parameter.kind == parameter.VAR_POSITIONAL
            for parameter in signature.parameters.values()
        )
        if has_varargs or len(positional) >= 2:
            return await provider(account_id, symbol)
        return await provider(symbol)

    async def _fresh_market_tick(self, account_id: str, symbol: str) -> MarketTick | None:
        """Read cached market data first; the broker provider is acquisition only.

        Once a tick is acquired it is stored and every risk decision uses the
        store as the source of truth. Stale or missing data never gets silently
        substituted with an older quote.
        """
        broker = "BINANCE"
        max_age = (
            self.risk_engine.max_market_data_age_seconds
            if self.risk_engine is not None
            else 2.0
        )

        if self.market_data_store is not None:
            cached = self.market_data_store.get(broker, symbol)
            if cached is not None:
                age = self.market_data_store.age_seconds(broker, symbol)
                if age is not None and age <= max_age:
                    return cached

        if self.market_tick_provider is None:
            if self.market_data_store is not None:
                return self.market_data_store.require_fresh(
                    broker, symbol, max_age
                )
            return None

        tick = await self._call_market_tick_provider(account_id, symbol)
        if tick is None:
            if self.market_data_store is not None:
                return self.market_data_store.require_fresh(
                    broker, symbol, max_age
                )
            return None

        if self.market_data_store is not None:
            self.market_data_store.update(tick)
            return self.market_data_store.require_fresh(
                broker, symbol, max_age
            )
        return tick

    @staticmethod
    def _is_broker_failure(exc: Exception) -> bool:
        text = str(exc).lower()
        return any(
            marker in text
            for marker in (
                "timeout",
                "timed out",
                "network",
                "connection",
                "binance api 5",
                "binance api 429",
                "service unavailable",
            )
        )

    async def route(
        self, account_id: str, order: OrderRequest, *,
        tenant_id: str | None = None, owner_username: str | None = None,
    ) -> dict[str, Any]:
        managed = self.accounts.accounts.get(account_id)
        if managed is None:
            raise RuntimeError(f"Unknown account {account_id}")
        # Authorize the tenant principal before risk work, market-data calls,
        # idempotency changes, or any broker interaction.
        self.accounts.assert_order_owner(
            account_id, tenant_id=tenant_id, owner_username=owner_username
        )
        # Validate local request/account state before entering the broker
        # submission exception path. Local validation failures are not broker
        # rejections and must not contribute to the broker rejection breaker.
        order.validate()
        if not managed.enabled:
            raise RuntimeError(f"Account {account_id} is disabled")
        if self.risk_engine is not None and managed.risk_config is not None:
            self.risk_engine.configure_account_profile(account_id, managed.risk_config)
        if self.account_freezes is not None and self.account_freezes.is_frozen(account_id):
            reason = self.account_freezes.get_reason(account_id) or "manual safety freeze"
            raise RuntimeError(f"Account {account_id} is durably frozen: {reason}")
        self.kill_switch.assert_allowed(account_id)
        if not self.circuit_breaker.allow():
            state = self.circuit_breaker.state
            raise RuntimeError(f"execution circuit is open: {state.reason or 'broker failure'}")

        live = managed.adapter.account.mode.upper() == "LIVE"

        if self.execution_gate is not None:
            confirmed = (
                self.portfolio_state.is_confirmed(account_id)
                if self.portfolio_state is not None
                else False
            )
            live = managed.adapter.account.mode.upper() == "LIVE"
            self.execution_gate.assert_ready(
                account_enabled=managed.enabled,
                state_confirmed=confirmed,
                daily_loss_ok=self._daily_loss_ok(account_id, live=live),
                # TESTNET/DEMO/PAPER are allowed by the normal gate. LIVE
                # additionally requires the explicit server-side feature flag.
                live_enabled=(not live) or self.execution_gate.live_trading_enabled,
                # LIVE requires the second, independent authorization gate too.
                live_authorized=(
                    (not live) or self.execution_gate.live_trading_authorized
                ),
            )

        if live and (
            self.execution_gate is None
            or self.portfolio_state is None
            or self.risk_engine is None
            or self.risk_snapshot_provider is None
            or self.market_tick_provider is None
        ):
            raise RuntimeError(
                "LIVE execution requires the complete gate, reconciled portfolio, "
                "risk engine, risk snapshot and fresh market-data stack"
            )
        if live and order.side.value == "BUY":
            metadata = order.metadata or {}
            stop_price = metadata.get("stop_price")
            take_profit_price = metadata.get("take_profit_price")
            if stop_price is None or take_profit_price is None:
                raise RuntimeError(
                    "LIVE BUY requires both stop-loss and take-profit protection levels"
                )
            if float(stop_price) <= 0 or float(take_profit_price) <= 0:
                raise RuntimeError("LIVE BUY protection levels must be positive")

        if self.risk_engine is not None:
            metadata = order.metadata or {}
            tick = await self._fresh_market_tick(account_id, order.symbol)

            current_price = metadata.get("current_price") or metadata.get("price")
            spread_pct = metadata.get("spread_pct")
            market_age = metadata.get("market_data_age_seconds")

            if tick is not None:
                current_price = tick.price
                spread_pct = tick.spread_pct
                timestamp = tick.timestamp
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                market_age = max(
                    0.0,
                    (datetime.now(timezone.utc) - timestamp).total_seconds(),
                )

            if live and order.side.value == "BUY":
                # The protective bracket must be valid against the fresh broker
                # quote, not merely present in caller-supplied metadata.
                stop_price = float((order.metadata or {}).get("stop_price") or 0)
                take_profit_price = float((order.metadata or {}).get("take_profit_price") or 0)
                if current_price is None or current_price <= 0:
                    raise RuntimeError("LIVE BUY requires a fresh positive market price")
                if not (0 < stop_price < current_price < take_profit_price):
                    raise RuntimeError(
                        "LIVE BUY protection must satisfy stop-loss < current price < take-profit"
                    )

            if (
                market_age is not None
                and self.risk_engine is not None
                and market_age > self.risk_engine.max_market_data_age_seconds
            ):
                raise RuntimeError("market data is stale")

            snapshot = None
            total_exposure = 0.0
            symbol_exposure = 0.0
            managed_state = (
                self.portfolio_state.get(account_id)
                if self.portfolio_state is not None
                else None
            )

            if (
                self.risk_snapshot_provider is not None
                and managed_state is not None
                and current_price is not None
            ):
                prices = {order.symbol.upper(): float(current_price)}
                for asset, quantity in managed_state.positions.items():
                    if float(quantity) <= 0:
                        continue
                    symbol = str(asset).upper()
                    if not symbol.endswith("USDT"):
                        symbol = f"{symbol}USDT"
                    if symbol not in prices:
                        position_tick = await self._fresh_market_tick(
                            account_id, symbol
                        )
                        if position_tick is None:
                            raise RuntimeError(
                                f"market data unavailable for {symbol}"
                            )
                        prices[symbol] = position_tick.price

                total_exposure, exposures = self.risk_snapshot_provider.exposures(
                    managed_state, prices=prices
                )
                symbol_exposure = exposures.get(order.symbol.upper(), 0.0)
                snapshot = self.risk_snapshot_provider.build(
                    managed_state, prices=prices
                )

            if snapshot is None:
                raise RuntimeError("risk snapshot is unavailable")

            self.risk_engine.assert_allowed(
                order,
                snapshot,
                current_price=current_price,
                stop_price=metadata.get("stop_price"),
                spread_pct=spread_pct,
                expected_fill_price=metadata.get("expected_fill_price"),
                market_data_age_seconds=market_age,
                current_total_exposure=total_exposure,
                current_symbol_exposure=symbol_exposure,
            )

        key = f"{account_id}:{order.client_order_id}"
        # Check unresolved broker outcomes first so the caller receives the
        # actionable reconciliation state rather than a generic lifecycle
        # duplicate. Both stores are independent safety barriers.
        if self.pending_orders is not None:
            pending = self.pending_orders.list_account(
                account_id, managed.adapter.account.broker
            )
            if any(item.client_order_id == order.client_order_id for item in pending):
                raise RuntimeError(
                    "duplicate client order id: broker outcome is pending reconciliation"
                )
        # After a restart, broker recovery may already have hydrated this client
        # order into the lifecycle. Never submit it again just because the
        # in-memory idempotency window was lost.
        if self.lifecycle is not None:
            recovered = self.lifecycle.get(
                order.client_order_id,
                account_id,
                managed.adapter.account.broker,
            )
            if recovered is not None:
                raise RuntimeError(
                    "duplicate client order id: order already known to lifecycle"
                )
        decision = self.idempotency.check_and_mark(key)
        if not decision.allowed:
            raise RuntimeError(decision.reason)

        reservation_token = None
        if self.risk_engine is not None:
            reservation_token = self.risk_engine.reserve_order_slot(account_id)
            if reservation_token is None:
                self.idempotency.forget(key)
                raise RuntimeError("per-account hourly trade limit reached")

        broker_accepted = False
        try:
            result = await self.accounts.order_to(
                account_id, order, tenant_id=tenant_id, owner_username=owner_username
            )
            broker_accepted = True
            if self.risk_engine is not None:
                self.risk_engine.record_order_accepted(account_id)
            # Persist the submission through the same coordinator used by
            # broker execution updates. This keeps journal/event history
            # complete even if the websocket update arrives later.
            if self.execution_coordinator is not None:
                await self.execution_coordinator.submitted(
                    account_id=account_id,
                    broker=managed.adapter.account.broker,
                    client_order_id=order.client_order_id,
                    symbol=order.symbol,
                    side=order.side.value,
                    quantity=order.quantity,
                )
            self.circuit_breaker.record_success()
            return result
        except Exception as exc:
            uncertain_outcome = broker_accepted or self._is_broker_failure(exc)
            # Keep idempotency state for uncertain outcomes. A retry must not
            # submit a second order while broker reconciliation is outstanding.
            if not uncertain_outcome:
                self.idempotency.forget(key)
            # Keep the slot for broker/network uncertainty: the order may have
            # reached the exchange. Release only on a definitive rejection.
            if (
                self.risk_engine is not None
                and not uncertain_outcome
            ):
                self.risk_engine.release_order_slot(account_id, reservation_token or "")
            # Only broker/network uncertainty should trip the execution circuit.
            # Risk, validation, duplicate and authorization rejections are local
            # deterministic decisions and must not disable the broker for later orders.
            if self._is_broker_failure(exc):
                self.circuit_breaker.record_failure(type(exc).__name__)
            # A timeout is not equivalent to a broker rejection: the request may
            # have reached Binance and the response may simply have been lost.
            # Persist the identity so recovery can ask the broker for truth.
            if uncertain_outcome:
                persistence_error = None
                if self.pending_orders is not None:
                    try:
                        self.pending_orders.mark(PendingOrder(
                            broker=managed.adapter.account.broker,
                            account_id=account_id,
                            client_order_id=order.client_order_id,
                            symbol=order.symbol,
                            side=order.side.value,
                            quantity=order.quantity,
                        ))
                    except Exception as store_exc:
                        persistence_error = store_exc
                if self.lifecycle is not None:
                    from .order_lifecycle import OrderStatus, OrderUpdate
                    try:
                        self.lifecycle.apply(OrderUpdate(
                            broker=managed.adapter.account.broker,
                            account_id=account_id,
                            client_order_id=order.client_order_id,
                            status=OrderStatus.UNKNOWN,
                            symbol=order.symbol,
                            side=order.side.value,
                            original_quantity=order.quantity,
                        ))
                    except Exception as lifecycle_exc:
                        if persistence_error is None:
                            persistence_error = lifecycle_exc
                if persistence_error is not None:
                    # The broker may have accepted the order but durable
                    # reconciliation state could not be recorded. Block every
                    # further order on this account in the current process.
                    # Never attempt an automatic retry or cancel-all here.
                    self.kill_switch.disable_account(account_id)
                    durable_freeze_error = None
                    if self.account_freezes is not None:
                        try:
                            self.account_freezes.freeze(
                                account_id,
                                "broker outcome unknown; pending reconciliation state could not be persisted",
                                manual_clear_required=True,
                            )
                        except Exception as freeze_exc:
                            durable_freeze_error = freeze_exc
                    message = (
                        "broker order outcome is unknown; reconciliation required; "
                        "account disabled because pending state could not be persisted"
                    )
                    if durable_freeze_error is not None:
                        message += "; durable freeze journal also unavailable"
                    raise RuntimeError(message) from (durable_freeze_error or persistence_error)
                raise RuntimeError(
                    "broker order outcome is unknown; reconciliation required"
                ) from exc
            if (
                self.emergency is not None
                and not broker_accepted
                and not self._is_broker_failure(exc)
            ):
                # Count only definitive broker-side rejections. Persistence
                # failures after acceptance and ambiguous network failures
                # must never be misreported as exchange rejections.
                await self.emergency.record_rejection(account_id, str(exc))
            raise

    async def broadcast(self, order: OrderRequest) -> list[dict[str, Any]]:
        """Fail closed: a signal must never fan out to unrelated broker accounts.

        Account registration is not proof of account-owner consent. Call
        route(account_id, order) only after a future tenant-scoped authorization
        layer has selected and authorized exactly one account.
        """
        raise RuntimeError(
            "Broadcast orders are disabled; select and authorize one account explicitly"
        )
