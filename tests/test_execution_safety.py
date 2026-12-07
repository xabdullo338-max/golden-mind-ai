import pytest
from datetime import datetime, timezone

from app.market_data import MarketTick
from app.risk_engine import RiskEngine
from app.risk_snapshot import RiskSnapshotProvider
from app.portfolio import AccountSnapshot
from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.execution_gate import ExecutionGate
from app.order_models import OrderRequest, OrderSide
from app.order_router import OrderRouter
from app.portfolio_state import PortfolioStateManager
from app.execution_ledger import ExecutionLedger
from app.idempotency import OrderIdempotencyGuard


class FakeAdapter(BrokerAdapter):
    def __init__(self, mode: str):
        self.account = BrokerAccount("A", "TEST", mode)

    async def get_balance(self):
        return {"USDT": 1000.0}

    async def get_positions(self):
        return []

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        return {"status": "FILLED", "symbol": symbol, "side": side, "executedQty": quantity}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


def test_execution_delta_uses_cumulative_quantity():
    ledger = ExecutionLedger()
    assert ledger.delta("1", 2.0) == 2.0
    assert ledger.delta("1", 2.0) == 0.0
    assert ledger.delta("1", 3.5) == 1.5


def test_idempotency_guard_rejects_duplicate():
    guard = OrderIdempotencyGuard()
    assert guard.check_and_mark("gmai-1").allowed
    assert not guard.check_and_mark("gmai-1").allowed


@pytest.mark.asyncio
async def test_testnet_order_requires_reconciled_state():
    manager = AccountManager()
    manager.register(FakeAdapter("TESTNET"))
    state = PortfolioStateManager()
    router = OrderRouter(manager, execution_gate=ExecutionGate(), portfolio_state=state)

    with pytest.raises(RuntimeError, match="Broker state is not reconciled"):
        await router.route("A", OrderRequest("t1", "BTCUSDT", OrderSide.BUY, 0.001))


@pytest.mark.asyncio
async def test_successful_submission_is_recorded_by_execution_coordinator():
    manager = AccountManager()
    manager.register(FakeAdapter("TESTNET"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])

    class SubmissionRecorder:
        def __init__(self):
            self.calls = []

        async def submitted(self, **kwargs):
            self.calls.append(kwargs)

    coordinator = SubmissionRecorder()
    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(),
        portfolio_state=state,
        execution_coordinator=coordinator,
    )

    order = OrderRequest("submit-1", "BTCUSDT", OrderSide.BUY, 0.001)
    result = await router.route("A", order)

    assert result["status"] == "FILLED"
    assert coordinator.calls == [{
        "account_id": "A",
        "broker": "TEST",
        "client_order_id": "submit-1",
        "symbol": "BTCUSDT",
        "side": "BUY",
        "quantity": 0.001,
    }]


@pytest.mark.asyncio
async def test_testnet_order_allowed_after_reconciliation():
    manager = AccountManager()
    manager.register(FakeAdapter("TESTNET"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])
    router = OrderRouter(manager, execution_gate=ExecutionGate(), portfolio_state=state)

    result = await router.route("A", OrderRequest("t2", "BTCUSDT", OrderSide.BUY, 0.001))
    assert result["status"] == "FILLED"


@pytest.mark.asyncio
async def test_live_order_is_blocked_by_default_even_if_adapter_exists(monkeypatch):
    monkeypatch.setenv("GMAI_LIVE_TRADING", "true")
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])
    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(),
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
    )

    with pytest.raises(RuntimeError, match="Live execution is not enabled"):
        await router.route("A", OrderRequest("live1", "BTCUSDT", OrderSide.BUY, 0.001))


@pytest.mark.asyncio
async def test_live_order_requires_both_explicit_gate_flags():
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])

    gate = ExecutionGate(
        live_trading_enabled=True,
        live_trading_authorized=False,
    )
    router = OrderRouter(
        manager,
        execution_gate=gate,
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
    )

    with pytest.raises(RuntimeError, match="explicitly authorized"):
        await router.route(
            "A", OrderRequest("live2", "BTCUSDT", OrderSide.BUY, 0.001)
        )


@pytest.mark.asyncio
async def test_live_order_allowed_only_with_both_explicit_gate_flags():
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])

    gate = ExecutionGate(
        live_trading_enabled=True,
        live_trading_authorized=True,
    )
    async def fresh_tick(account_id, symbol):
        return MarketTick(
            "BINANCE", symbol, 100.0, datetime.now(timezone.utc)
        )

    router = OrderRouter(
        manager,
        execution_gate=gate,
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
        risk_engine=RiskEngine(),
        risk_snapshot_provider=RiskSnapshotProvider(
            daily_start_equity={"A": 1000.0}
        ),
        market_tick_provider=fresh_tick,
    )

    result = await router.route(
        "A",
        OrderRequest(
            "live2-authorized",
            "BTCUSDT",
            OrderSide.BUY,
            0.001,
            metadata={"current_price": 100.0, "stop_price": 95.0, "take_profit_price": 110.0},
        ),
    )
    assert result["status"] == "FILLED"


@pytest.mark.asyncio
async def test_live_order_remains_blocked_when_gate_flag_is_false():
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])
    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(live_trading_enabled=False),
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
    )

    with pytest.raises(RuntimeError, match="Live execution is not enabled"):
        await router.route("A", OrderRequest("live3", "BTCUSDT", OrderSide.BUY, 0.001))


@pytest.mark.asyncio
async def test_live_order_fails_closed_without_complete_risk_stack():
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])
    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(live_trading_enabled=True, live_trading_authorized=True),
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
    )
    with pytest.raises(RuntimeError, match="complete gate"):
        await router.route("A", OrderRequest("live-no-risk-stack", "BTCUSDT", OrderSide.BUY, 0.001))


@pytest.mark.asyncio
async def test_live_buy_requires_stop_loss_and_take_profit_levels():
    manager = AccountManager()
    manager.register(FakeAdapter("LIVE"))
    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])

    async def fresh_tick(account_id, symbol):
        return MarketTick("BINANCE", symbol, 100.0, datetime.now(timezone.utc))

    router = OrderRouter(
        manager,
        execution_gate=ExecutionGate(live_trading_enabled=True, live_trading_authorized=True),
        portfolio_state=state,
        snapshot_provider=lambda account_id: AccountSnapshot(
            account_id=account_id,
            equity=1000.0,
            cash=1000.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            daily_start_equity=1000.0,
            open_positions=0,
        ),
        risk_engine=RiskEngine(),
        risk_snapshot_provider=RiskSnapshotProvider(daily_start_equity={"A": 1000.0}),
        market_tick_provider=fresh_tick,
    )

    with pytest.raises(RuntimeError, match="requires both stop-loss and take-profit"):
        await router.route(
            "A",
            OrderRequest("live-unprotected-buy", "BTCUSDT", OrderSide.BUY, 0.001),
        )
