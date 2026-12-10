from datetime import datetime, timezone

import pytest

from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.execution_gate import ExecutionGate
from app.market_data import MarketTick
from app.order_models import OrderRequest, OrderSide
from app.order_router import OrderRouter
from app.portfolio import AccountSnapshot
from app.portfolio_state import PortfolioStateManager
from app.risk_engine import RiskEngine
from app.risk_snapshot import RiskSnapshotProvider


class ProtectionAdapter(BrokerAdapter):
    def __init__(self):
        self.account = BrokerAccount("A", "BINANCE", "LIVE")
        self.place_calls = 0

    async def get_balance(self):
        return {"USDT": 1000.0}

    async def get_positions(self):
        return []

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        self.place_calls += 1
        return {"status": "FILLED", "executedQty": quantity}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


def make_live_router():
    manager = AccountManager()
    adapter = ProtectionAdapter()
    manager.register(adapter)
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 1000.0}, [])

    async def fresh_tick(account_id, symbol):
        return MarketTick("BINANCE", symbol, 100.0, datetime.now(timezone.utc))

    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(
            live_trading_enabled=True,
            live_trading_authorized=True,
        ),
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id, 1000.0, 1000.0, 0.0, 0.0, 1000.0, 0
        ),
        risk_engine=RiskEngine(),
        risk_snapshot_provider=RiskSnapshotProvider(
            daily_start_equity={"A": 1000.0}
        ),
        market_tick_provider=fresh_tick,
    )
    return router, adapter


@pytest.mark.asyncio
async def test_live_buy_rejects_take_profit_below_fresh_market_price():
    router, adapter = make_live_router()

    with pytest.raises(RuntimeError, match="stop-loss < current price < take-profit"):
        await router.route(
            "A",
            OrderRequest(
                "bad-tp-1",
                "BTCUSDT",
                OrderSide.BUY,
                0.001,
                metadata={
                    "current_price": 100.0,
                    "stop_price": 95.0,
                    "take_profit_price": 99.0,
                },
            ),
        )

    assert adapter.place_calls == 0


@pytest.mark.asyncio
async def test_live_buy_rejects_stop_loss_above_fresh_market_price():
    router, adapter = make_live_router()

    with pytest.raises(RuntimeError, match="stop-loss < current price < take-profit"):
        await router.route(
            "A",
            OrderRequest(
                "bad-stop-1",
                "BTCUSDT",
                OrderSide.BUY,
                0.001,
                metadata={
                    "current_price": 100.0,
                    "stop_price": 101.0,
                    "take_profit_price": 110.0,
                },
            ),
        )

    assert adapter.place_calls == 0


def test_risk_engine_rejects_buy_stop_on_wrong_side_of_market():
    engine = RiskEngine()
    snapshot = AccountSnapshot("A", 1000.0, 1000.0, 0.0, 0.0, 1000.0, 0)
    order = OrderRequest("bad-risk-stop", "BTCUSDT", OrderSide.BUY, 0.01)

    decision = engine.check(
        order,
        snapshot,
        current_price=100.0,
        stop_price=101.0,
    )

    assert decision.allowed is False
    assert "BUY stop price must be below" in decision.reason
