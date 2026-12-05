from __future__ import annotations

import asyncio
import os
import time
import uuid
from decimal import Decimal, ROUND_DOWN
from typing import Any

import httpx

from app.account_manager import AccountManager
from app.config import Settings
from app.event_bus import EventBus
from app.execution_gate import ExecutionGate
from app.journal import TradingJournal
from app.kill_switch import KillSwitch
from app.order_models import OrderRequest, OrderSide
from app.order_router import OrderRouter
from app.portfolio_state import PortfolioStateManager
from app.market_data_store import MarketDataStore
from app.risk_engine import RiskEngine
from app.risk_snapshot import RiskSnapshotProvider
from app.daily_risk_state import DailyRiskStateStore
from app.runtime import build_binance_runtime, start_binance_runtime, stop_binance_runtime


BASE_URL = os.getenv("BINANCE_BASE_URL", "https://testnet.binance.vision").rstrip("/")
API_KEY = os.environ["BINANCE_API_KEY"]
API_SECRET = os.environ["BINANCE_API_SECRET"]
SYMBOL = os.getenv("BINANCE_TEST_SYMBOL", "BTCUSDT").upper()
QUOTE_USDT = Decimal(os.getenv("BINANCE_TEST_QUOTE_USDT", "10"))
TIMEOUT = 15.0


async def rest(client: httpx.AsyncClient, method: str, path: str, *,
               signed: bool = False, params: dict[str, Any] | None = None):
    """Read-only helper for TESTNET market/account metadata.

    Actual orders are deliberately routed through Golden Mind AI's OrderRouter.
    """
    from app.brokers.binance import BinanceAdapter

    adapter = BinanceAdapter(
        account_id="SMOKE-READONLY",
        api_key=API_KEY,
        api_secret=API_SECRET,
        base_url=BASE_URL,
        mode="TESTNET",
    )
    return await adapter._request(method, path, signed=signed, params=params)


def step_down(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


async def wait_lifecycle(runtime, client_order_id: str, timeout: float = 20.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        update = runtime.coordinator.lifecycle.get(
            client_order_id,
            account_id=runtime.account_id,
            broker="BINANCE",
        )
        if update is not None:
            return update
        await asyncio.sleep(0.1)
    raise RuntimeError(f"No Golden Mind execution lifecycle update for {client_order_id}")


async def main():
    if "testnet.binance.vision" not in BASE_URL:
        raise RuntimeError("REFUSING TO RUN: BINANCE_BASE_URL is not Binance TESTNET")
    if not API_KEY.strip() or not API_SECRET.strip():
        raise RuntimeError("BINANCE_API_KEY and BINANCE_API_SECRET are required")

    settings = Settings(
        app_env="ci",
        trading_mode="TESTNET",
        auto_register_accounts=True,
        binance_account_id="BINANCE-TEST-SMOKE",
        binance_api_key=API_KEY,
        binance_api_secret=API_SECRET,
        binance_base_url=BASE_URL,
        allowed_symbols=SYMBOL,
    )

    accounts = AccountManager()
    portfolio_state = PortfolioStateManager()
    event_bus = EventBus()
    journal = TradingJournal("data/golden_mind_ai_smoke.db")

    runtime = build_binance_runtime(
        settings, accounts, portfolio_state, event_bus, journal
    )
    risk_engine = RiskEngine(
        max_risk_per_trade_pct=1.0,
        max_daily_loss_pct=3.0,
        max_open_positions=3,
        max_total_exposure_pct=100.0,
        max_symbol_exposure_pct=100.0,
        max_market_data_age_seconds=5.0,
    )
    risk_snapshot_provider = RiskSnapshotProvider(
        daily_risk_store=DailyRiskStateStore("data/golden_mind_smoke_risk.db"),
        positions=runtime.coordinator.positions,
    )
    router = OrderRouter(
        accounts,
        kill_switch=KillSwitch(),
        execution_gate=ExecutionGate(),
        portfolio_state=portfolio_state,
        lifecycle=runtime.coordinator.lifecycle,
        risk_engine=risk_engine,
        risk_snapshot_provider=risk_snapshot_provider,
        market_tick_provider=lambda account_id, symbol: accounts.accounts[account_id].adapter.get_market_tick(symbol),
        market_data_store=runtime.market_data,
        execution_coordinator=runtime.coordinator,
    )

    try:
        # Run recovery directly so a TESTNET smoke failure preserves the
        # broker-reconciliation reason instead of collapsing it into a generic
        # "not reconciled/confirmed" message. WebSocket startup still follows
        # the same confirmed-state gate used by the runtime.
        recovery_result = await runtime.recovery.recover_account(runtime.account_id)
        if not recovery_result.confirmed:
            reason = recovery_result.reason or "broker state was not reconciled/confirmed"
            if "Binance API 451" in reason and "restricted location" in reason.lower():
                reason += (
                    " | Binance rejected this runner location. "
                    "Use a runner/network permitted by Binance; do not bypass "
                    "regional restrictions."
                )
            raise RuntimeError(f"Golden Mind AI TESTNET recovery failed: {reason}")
        # This destructive integration test is only safe on a clean
        # TESTNET symbol. Never mix the smoke BUY/SELL with an existing
        # position or working order that belongs to a previous/manual test.
        existing_positions = runtime.coordinator.positions.snapshot(runtime.account_id)
        symbol_positions = [
            position for position in existing_positions
            if str(getattr(position, "symbol", "")).upper() == SYMBOL
            and float(getattr(position, "quantity", 0.0) or 0.0) > 0
        ]
        symbol_orders = [
            order for order in recovery_result.broker_open_orders
            if str(order.get("symbol", "")).upper() == SYMBOL
        ]
        if symbol_positions or symbol_orders:
            raise RuntimeError(
                f"Refusing TESTNET smoke on non-clean {SYMBOL}: "
                f"existing_positions={len(symbol_positions)} "
                f"open_orders={len(symbol_orders)}. Reconcile/clear this test "
                "symbol manually before running the smoke test."
            )

        await runtime.websocket.start(
            handler=runtime.bridge.handle,
            api_key=runtime.adapter.api_key,
            api_secret=runtime.adapter.api_secret,
        )

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            info = await rest(
                client, "GET", "/api/v3/exchangeInfo",
                params={"symbol": SYMBOL},
            )
            ticker = await rest(
                client, "GET", "/api/v3/ticker/price",
                params={"symbol": SYMBOL},
            )

            symbol_info = info["symbols"][0]
            filters = {item["filterType"]: item for item in symbol_info["filters"]}
            lot = filters["LOT_SIZE"]
            step = Decimal(lot["stepSize"])
            min_qty = Decimal(lot["minQty"])
            min_notional = Decimal(
                filters.get("NOTIONAL", filters.get("MIN_NOTIONAL", {}))
                .get("minNotional", "0")
            )
            price = Decimal(str(ticker["price"]))
            quantity = step_down(QUOTE_USDT / price, step)

            if quantity < min_qty:
                raise RuntimeError(f"Calculated quantity {quantity} is below minQty {min_qty}")
            if quantity * price < min_notional:
                raise RuntimeError(
                    f"Calculated notional {quantity * price} is below minNotional {min_notional}"
                )

            client_id = f"GMAI-SMOKE-{uuid.uuid4().hex[:16]}"
            buy = await router.route(
                runtime.account_id,
                OrderRequest(
                    client_order_id=client_id,
                    symbol=SYMBOL,
                    side=OrderSide.BUY,
                    quantity=float(quantity),
                ),
            )
            buy_update = await wait_lifecycle(runtime, client_id)

            if buy.get("status") != "FILLED" or buy_update.status.value != "FILLED":
                raise RuntimeError(
                    f"BUY was not fully executed: REST={buy} "
                    f"GMAI={buy_update}"
                )

            executed_qty = Decimal(str(buy.get("executedQty", "0")))
            if executed_qty <= 0:
                raise RuntimeError("BUY executedQty is zero")

            # Binance fees can be charged in the base asset, making the
            # actually sellable free balance slightly smaller than gross
            # executedQty. Use broker truth for protection and final SELL.
            adapter = accounts.accounts[runtime.account_id].adapter
            base_asset = SYMBOL.removesuffix("USDT")
            free_balance = await adapter.get_free_balance(base_asset)
            sellable_qty = Decimal(str(free_balance))
            if sellable_qty <= 0:
                raise RuntimeError(
                    f"BUY filled but broker reports no free {base_asset} balance: "
                    f"executedQty={executed_qty} "
                    f"free_balance={free_balance}"
                )
            if sellable_qty > executed_qty:
                sellable_qty = executed_qty
            sellable_qty = Decimal(str(
                await adapter.normalize_order_quantity(
                    SYMBOL, float(sellable_qty)
                )
            ))
            if sellable_qty <= 0:
                raise RuntimeError(
                    f"Sellable {base_asset} quantity became zero after "
                    "broker lot-size normalization"
                )

            # Verify the broker-specific protective OCO path before closing the position.
            # The smoke test cancels the OCO immediately after Binance confirms it,
            # so the test never leaves an unmanaged test position.
            if not hasattr(adapter, "place_protective_oco"):
                raise RuntimeError("Binance adapter does not implement protective OCO")
            # Re-price the protective bracket from a fresh post-fill market tick.
            # The BUY fill can move the market enough that brackets calculated
            # from the pre-fill ticker are no longer valid at OCO submission time.
            fresh_tick = await adapter.get_market_tick(SYMBOL)
            if fresh_tick is None or fresh_tick.price <= 0:
                raise RuntimeError("Unable to obtain a fresh post-fill market tick for OCO")
            fresh_price = Decimal(str(fresh_tick.price))
            protective_stop = float(fresh_price * Decimal("0.998"))
            protective_target = float(fresh_price * Decimal("1.002"))
            oco = await adapter.place_protective_oco(
                SYMBOL,
                float(sellable_qty),
                stop_price=protective_stop,
                take_profit_price=protective_target,
                client_order_id=f"GMAI-SMOKE-OCO-{uuid.uuid4().hex[:12]}",
                current_price=float(fresh_price),
            )
            oco_id = oco.get("orderListId")
            if oco_id in (None, "", -1):
                raise RuntimeError(f"Binance did not confirm OCO creation: {oco}")
            await runtime.coordinator.protective_oco_created(
                account_id=runtime.account_id,
                broker="BINANCE",
                symbol=SYMBOL,
                quantity=float(sellable_qty),
                stop_price=protective_stop,
                take_profit_price=protective_target,
                client_order_id=str(oco.get("listClientOrderId") or ""),
                broker_order_list_id=str(oco_id),
            )
            cancel_result = await adapter.cancel_protective_oco(str(oco_id))
            cancel_status = str(cancel_result.get("listStatusType") or "").upper()
            if cancel_status != "ALL_DONE":
                raise RuntimeError(
                    f"Binance did not confirm protective OCO cancellation: {cancel_result}"
                )

            # DELETE /orderList returning ALL_DONE is the broker's cancellation
            # acknowledgement, but verify the OCO is also absent from Binance's
            # active order-list view before submitting the closing SELL.
            active_oco_lists = await adapter.get_protective_order_lists()
            if active_oco_lists is None:
                raise RuntimeError("Unable to verify protective OCO cancellation")
            if any(
                str(item.get("orderListId")) == str(oco_id)
                for item in active_oco_lists
            ):
                raise RuntimeError(
                    f"Protective OCO {oco_id} is still active after cancellation"
                )

            sell_qty = sellable_qty
            sell_id = f"GMAI-SMOKE-SELL-{uuid.uuid4().hex[:12]}"
            sell = await router.route(
                runtime.account_id,
                OrderRequest(
                    client_order_id=sell_id,
                    symbol=SYMBOL,
                    side=OrderSide.SELL,
                    quantity=float(sell_qty),
                ),
            )
            sell_update = await wait_lifecycle(runtime, sell_id)

            if sell.get("status") != "FILLED" or sell_update.status.value != "FILLED":
                raise RuntimeError(
                    f"SELL was not fully executed: REST={sell} "
                    f"GMAI={sell_update}"
                )

            account_after = await rest(
                client, "GET", "/api/v3/account", signed=True
            )

        internal_positions = runtime.coordinator.positions.snapshot(runtime.account_id)
        if internal_positions:
            raise RuntimeError(f"Position was not fully closed internally: {internal_positions}")

        print("GMAI TESTNET END-TO-END: PASS")
        print(f"symbol={SYMBOL}")
        print(f"buy_order_id={buy.get('orderId')} executedQty={buy.get('executedQty')}")
        print(f"buy_gmai_status={buy_update.status.value} avgPrice={buy_update.average_price}")
        print(f"protective_oco_order_list_id={oco_id} status=CREATED_AND_CANCELED")
        print(f"sell_order_id={sell.get('orderId')} executedQty={sell.get('executedQty')}")
        print(f"sell_gmai_status={sell_update.status.value} avgPrice={sell_update.average_price}")
        print(f"portfolio_confirmed={portfolio_state.is_confirmed(runtime.account_id)}")
        print("Binance REST order -> Golden Mind router -> Binance WebSocket -> lifecycle -> position engine: VERIFIED")
        print(f"post_trade_account_assets={len(account_after.get('balances', []))}")
    finally:
        await stop_binance_runtime(runtime)


if __name__ == "__main__":
    asyncio.run(main())
