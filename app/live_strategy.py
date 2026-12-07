from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from .account_manager import AccountManager
from .brokers.binance import BinanceAdapter
from .config import Settings
from .market_data_store import MarketDataStore
from .order_models import OrderRequest, OrderSide
from .order_router import OrderRouter
from .portfolio_state import PortfolioStateManager
from .risk_engine import RiskEngine
from .strategy_engine import AdaptiveEnsembleStrategy, Candle, Signal
from .trade_rate_limiter import TradeRateLimiter
from .scalping_filter import ScalpingFilter, ScalpingFilterConfig

log = logging.getLogger(__name__)


@dataclass
class LiveStrategyRunner:
    """Conservative 1-minute Binance Spot strategy runner.

    Production execution requires both explicit LIVE flags in Settings and
    a Binance account configured as LIVE. TESTNET remains available for
    end-to-end validation.
    """

    settings: Settings
    accounts: AccountManager
    router: OrderRouter
    portfolio_state: PortfolioStateManager
    risk_engine: RiskEngine
    market_data: MarketDataStore
    strategy: AdaptiveEnsembleStrategy
    last_candles: dict[str, int] | None = None
    enabled: bool = False
    trade_limiter: TradeRateLimiter | None = None
    scalping_filter: ScalpingFilter | None = None

    def __post_init__(self) -> None:
        if self.last_candles is None:
            self.last_candles = {}
        if self.trade_limiter is None:
            self.trade_limiter = TradeRateLimiter(
                max_trades_per_hour=self.settings.scalping_max_trades_per_hour,
                cooldown_seconds=self.settings.scalping_cooldown_seconds,
            )
        if self.scalping_filter is None:
            self.scalping_filter = ScalpingFilter(
                ScalpingFilterConfig(
                    min_move_pct=self.settings.scalping_min_move_pct,
                    max_spread_pct=self.settings.scalping_max_spread_pct,
                )
            )

    async def run_forever(self) -> None:
        account_id = self.settings.binance_account_id
        managed = self.accounts.accounts.get(account_id)
        if managed is None or managed.adapter.account.mode not in {"TESTNET", "LIVE"}:
            raise RuntimeError("strategy requires a TESTNET or LIVE Binance account")
        if managed.adapter.account.mode == "LIVE" and (
            not self.settings.live_trading_enabled
            or not self.settings.live_trading_authorized
        ):
            raise RuntimeError("live strategy is not explicitly authorized")
        adapter = managed.adapter
        if not isinstance(adapter, BinanceAdapter):
            raise RuntimeError("live strategy requires BinanceAdapter")

        while True:
            if not self.enabled or not self.settings.scalping_enabled:
                await asyncio.sleep(1)
                continue
            try:
                await self.step(adapter, account_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("live strategy iteration failed")
            await asyncio.sleep(15)

    async def step(self, adapter: BinanceAdapter, account_id: str) -> None:
        for symbol in sorted(self.settings.symbols):
            rows = await adapter.get_candles(symbol, "1m", 60)
            if len(rows) < 46:
                continue

            # Evaluate the last fully closed 1m candle. The newest Binance
            # candle can still be forming and must not drive an order.
            closed_rows = rows[:-1]
            candle_timestamp = int(closed_rows[-1]["timestamp"])
            if self.last_candles.get(symbol) == candle_timestamp:
                continue

            # If a previous broker request timed out, its outcome is unknown.
            # Do not create a new order until reconciliation resolves it.
            if self.router.pending_orders is not None:
                pending = self.router.pending_orders.list_account(
                    account_id,
                    adapter.account.broker,
                )
                if any(item.symbol.upper() == symbol.upper() for item in pending):
                    continue

            candles = [Candle(**row) for row in closed_rows]
            decision = self.strategy.evaluate(candles)
            tick = await adapter.get_market_tick(symbol)
            if tick is None:
                continue

            state = self.portfolio_state.get(account_id)
            if state is None or not state.confirmed:
                continue

            base = symbol.removesuffix("USDT")
            held = float(state.positions.get(base, 0.0))
            if held <= 0:
                held = float(state.positions.get(symbol, 0.0))

            if decision.signal == Signal.HOLD:
                self.last_candles[symbol] = candle_timestamp
                continue

            # Independent market-quality gate: do not trade merely because the
            # strategy produced a signal. The latest price must have moved
            # enough from the closed candle and the current spread must be safe.
            reference_price = float(closed_rows[-1]["close"])
            if not self.scalping_filter.accept(
                tick.price,
                reference_price,
                tick.bid,
                tick.ask,
            ):
                self.last_candles[symbol] = candle_timestamp
                continue

            # Hard account-level frequency limit. This limits execution rate;
            # it does not force the strategy to reach the configured target.
            rate_decision = self.trade_limiter.check()
            if not rate_decision.allowed:
                # Do not execute an old signal after the rolling limit clears.
                self.last_candles[symbol] = candle_timestamp
                continue

            if decision.signal == Signal.BUY and held <= 1e-12:
                balance = float(state.balances.get("USDT", 0.0))
                if balance <= 0:
                    continue
                stop = decision.stop_price
                if stop is None:
                    continue
                quantity = self.risk_engine.position_size(
                    equity=balance,
                    entry_price=tick.price,
                    stop_price=stop,
                    risk_pct=self.risk_engine.max_risk_per_trade_pct,
                    max_notional_pct=(
                        self.settings.live_max_order_notional_usdt / balance * 100
                    ),
                )
                if quantity <= 0:
                    continue
                order = OrderRequest(
                    client_order_id=f"GMAI-{symbol}-{int(datetime.now(timezone.utc).timestamp()*1000)}",
                    symbol=symbol,
                    side=OrderSide.BUY,
                    quantity=quantity,
                    metadata={
                        "current_price": tick.price,
                        "stop_price": stop,
                        "take_profit_price": decision.take_profit_price,
                        "strategy": "adaptive_ensemble_1m",
                        "regime": decision.regime.value,
                        "model_score": decision.model_score,
                        "ai_probability": decision.ai_probability,
                        "confidence": decision.confidence,
                    },
                )
                result = await self.router.route(account_id, order)
                self.trade_limiter.record()
                # Test/dry-run routers may return no payload. Treat that as
                # an unfilled/unknown result rather than dereferencing None.
                result = result or {}
                executed_qty = float(result.get("executedQty") or result.get("executed_qty") or 0.0)
                status = str(result.get("status") or "").upper()
                if executed_qty > 0 and status == "FILLED":
                    target = decision.take_profit_price
                    if target is None:
                        raise RuntimeError("filled BUY has no take-profit price")
                    if not hasattr(adapter, "place_protective_oco"):
                        raise RuntimeError("broker does not support protective exits")
                    try:
                        # Binance may charge commission in the base asset. Protect
                        # only the amount the account can actually sell, not gross
                        # executedQty, and normalize it to the broker's market lot.
                        base_asset = symbol.removesuffix("USDT")
                        free_balance = await adapter.get_free_balance(base_asset)
                        sellable_qty = min(executed_qty, float(free_balance))
                        if sellable_qty <= 0:
                            raise RuntimeError(
                                f"BUY filled but no free {base_asset} balance is available"
                            )
                        sellable_qty = await adapter.normalize_order_quantity(
                            symbol, sellable_qty, order_type="MARKET"
                        )
                        if sellable_qty <= 0:
                            raise RuntimeError(
                                f"BUY filled but sellable {base_asset} quantity is below market lot minimum"
                            )

                        # Re-read the market after the fill. Never submit a
                        # protective bracket using a stale pre-BUY quote.
                        protection_tick = await adapter.get_market_tick(symbol)
                        if protection_tick is None or protection_tick.price <= 0:
                            raise RuntimeError("fresh market price unavailable after BUY")
                        if not (stop < protection_tick.price < target):
                            raise RuntimeError(
                                "BUY filled but strategy protection levels no longer bracket current market price"
                            )

                        oco_client_id = f"GMAI-OCO-{symbol}-{candle_timestamp}"
                        oco_result = await adapter.place_protective_oco(
                            symbol,
                            sellable_qty,
                            stop_price=stop,
                            take_profit_price=target,
                            client_order_id=oco_client_id,
                            current_price=protection_tick.price,
                        )
                        broker_order_list_id = None
                        if isinstance(oco_result, dict):
                            raw_order_list_id = oco_result.get("orderListId")
                            if raw_order_list_id not in (None, "", -1):
                                broker_order_list_id = str(raw_order_list_id)
                        if broker_order_list_id is None:
                            raise RuntimeError("Binance did not confirm a protective OCO order-list ID")
                        execution_coordinator = getattr(
                            self.router, "execution_coordinator", None
                        )
                        if execution_coordinator is not None:
                            await execution_coordinator.protective_oco_created(
                                account_id=account_id,
                                broker=adapter.account.broker,
                                symbol=symbol,
                                quantity=sellable_qty,
                                stop_price=stop,
                                take_profit_price=target,
                                client_order_id=oco_client_id,
                                broker_order_list_id=broker_order_list_id,
                            )
                    except Exception as exc:
                        if self.router.emergency is not None:
                            await self.router.emergency.freeze_account(
                                account_id,
                                f"protective OCO placement failed after BUY: {exc}",
                            )
                        raise RuntimeError(
                            "BUY filled but protective OCO was not established; account frozen"
                        ) from exc
                elif executed_qty > 0:
                    # A partial/unknown market execution is not considered
                    # protected until reconciliation establishes the final fill.
                    if self.router.emergency is not None:
                        await self.router.emergency.freeze_account(
                            account_id,
                            f"BUY execution status requires reconciliation: {status or 'UNKNOWN'}",
                        )
                    raise RuntimeError("BUY execution requires reconciliation before trading continues")
                self.last_candles[symbol] = candle_timestamp

            elif decision.signal == Signal.SELL and held > 1e-12:
                # Never cancel full-position protection for a capped partial
                # exit. A partial SELL would require immediate OCO replacement;
                # until that lifecycle is implemented atomically, preserve the
                # existing protective order and wait for a signal the account
                # can close within the configured per-order notional cap.
                if held * tick.price > self.settings.live_max_order_notional_usdt + 1e-9:
                    self.last_candles[symbol] = candle_timestamp
                    continue
                try:
                    # Release bot-managed OCO-locked Spot balance first. The
                    # adapter refuses to cancel user-created OCO lists and
                    # verifies that all symbol OCOs are gone before SELL.
                    if not hasattr(adapter, "cancel_protective_ocos_for_symbol"):
                        raise RuntimeError("broker cannot safely release protective OCO orders")
                    await adapter.cancel_protective_ocos_for_symbol(symbol)

                    base_asset = symbol.removesuffix("USDT")
                    free_balance = await adapter.get_free_balance(base_asset)
                    sellable_qty = min(
                        held,
                        float(free_balance),
                        self.settings.live_max_order_notional_usdt / tick.price,
                    )
                    if sellable_qty <= 0:
                        raise RuntimeError(
                            f"no free {base_asset} balance is available after OCO cancellation"
                        )
                    quantity = await adapter.normalize_order_quantity(
                        symbol, sellable_qty, order_type="MARKET"
                    )
                    if quantity <= 0:
                        raise RuntimeError(
                            f"sellable {base_asset} quantity is below Binance market lot minimum"
                        )

                    order = OrderRequest(
                        client_order_id=f"GMAI-{symbol}-SELL-{int(datetime.now(timezone.utc).timestamp()*1000)}",
                        symbol=symbol,
                        side=OrderSide.SELL,
                        quantity=quantity,
                        metadata={
                            "current_price": tick.price,
                            "strategy": "adaptive_ensemble_1m_exit",
                            "regime": decision.regime.value,
                            "model_score": decision.model_score,
                            "confidence": decision.confidence,
                        },
                    )
                    result = await self.router.route(account_id, order) or {}
                    executed_qty = float(
                        result.get("executedQty") or result.get("executed_qty") or 0.0
                    )
                    status = str(result.get("status") or "").upper()
                    if status != "FILLED" or executed_qty + 1e-12 < quantity:
                        raise RuntimeError(
                            f"SELL requires reconciliation: status={status or 'UNKNOWN'} "
                            f"executedQty={executed_qty} requestedQty={quantity}"
                        )
                    self.trade_limiter.record()
                    self.last_candles[symbol] = candle_timestamp
                except Exception as exc:
                    if self.router.emergency is not None:
                        await self.router.emergency.freeze_account(
                            account_id,
                            f"SELL/OCO lifecycle failed for {symbol}: {exc}",
                        )
                    raise RuntimeError(
                        f"SELL/OCO lifecycle failed for {symbol}; account frozen"
                    ) from exc
