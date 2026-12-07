import pytest
from datetime import datetime, timezone

from app.config import Settings
from app.live_strategy import LiveStrategyRunner
from app.market_data import MarketTick
from app.market_data_store import MarketDataStore
from app.portfolio_state import PortfolioStateManager
from app.risk_engine import RiskEngine
from app.strategy_engine import AdaptiveDecision, AdaptiveEnsembleStrategy, MarketRegime, Signal


class FakeAdapter:
    account = type("Account", (), {"account_id": "A", "broker": "BINANCE", "mode": "TESTNET"})()

    def __init__(self, *, oco_error=None):
        self.oco_calls = []
        self.oco_error = oco_error

    async def get_candles(self, symbol, interval, limit):
        rows = []
        for i in range(limit):
            close = 100.0 + i * 0.1
            rows.append({
                "timestamp": 1_000_000 + i * 60_000,
                "open": close - 0.05,
                "high": close + 0.10,
                "low": close - 0.10,
                "close": close,
                "volume": 100.0,
            })
        return rows

    async def place_protective_oco(self, symbol, quantity, *, stop_price, take_profit_price, client_order_id=None, current_price=None):
        self.oco_calls.append({"symbol": symbol, "quantity": quantity, "stop_price": stop_price,
                               "take_profit_price": take_profit_price, "client_order_id": client_order_id, "current_price": current_price})
        if self.oco_error:
            raise RuntimeError(self.oco_error)
        return {"status": "OPEN", "orderListId": "OCO-1"}

    async def get_free_balance(self, asset):
        return 0.499

    async def normalize_order_quantity(self, symbol, quantity, *, order_type="MARKET"):
        return float(quantity)

    async def cancel_protective_ocos_for_symbol(self, symbol):
        self.cancel_calls = getattr(self, "cancel_calls", [])
        self.cancel_calls.append(symbol)
        return ["OCO-OLD"]

    async def get_market_tick(self, symbol):
        return MarketTick(
            broker="BINANCE",
            symbol=symbol,
            price=105.9,
            bid=105.85,
            ask=105.95,
            timestamp=datetime.now(timezone.utc),
        )


class FakeAccounts:
    def __init__(self, adapter):
        self.accounts = {"A": type("Managed", (), {"adapter": adapter, "enabled": True})()}


class FakeEmergency:
    def __init__(self):
        self.frozen = []

    async def freeze_account(self, account_id, reason):
        self.frozen.append((account_id, reason))


class FakeCoordinator:
    def __init__(self):
        self.calls = []

    async def protective_oco_created(self, **payload):
        self.calls.append(payload)


class FakeRouter:
    pending_orders = None

    def __init__(self, result=None, emergency=None, execution_coordinator=None):
        self.calls = []
        self.result = result
        self.emergency = emergency
        self.execution_coordinator = execution_coordinator

    async def route(self, account_id, order):
        self.calls.append((account_id, order))
        return self.result


class BuyStrategy(AdaptiveEnsembleStrategy):
    def evaluate(self, candles):
        return AdaptiveDecision(
            signal=Signal.BUY,
            confidence=0.9,
            stop_price=100.0,
            take_profit_price=110.0,
            regime=MarketRegime.TREND_UP,
            model_score=0.8,
        )


def build_runner():
    adapter = FakeAdapter()
    accounts = FakeAccounts(adapter)
    router = FakeRouter()
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 1000.0}, [])
    runner = LiveStrategyRunner(
        settings=Settings(
            trading_mode="TESTNET",
            allowed_symbols="BTCUSDT",
            binance_account_id="A",
            binance_base_url="https://testnet.binance.vision",
            scalping_max_spread_pct=0.2,
        ),
        accounts=accounts,
        router=router,
        portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0),
        market_data=MarketDataStore(),
        strategy=BuyStrategy(),
    )
    return runner, adapter, router, state


@pytest.mark.asyncio
async def test_strategy_does_not_submit_when_account_is_unconfirmed():
    runner, adapter, router, state = build_runner()
    state.mark_unconfirmed("A", "BINANCE")

    await runner.step(adapter, "A")

    assert router.calls == []
    assert adapter.account.mode == "TESTNET"


@pytest.mark.asyncio
async def test_strategy_processes_a_closed_candle_only_once():
    runner, adapter, router, _ = build_runner()

    await runner.step(adapter, "A")
    await runner.step(adapter, "A")

    assert len(router.calls) == 1


@pytest.mark.asyncio
async def test_strategy_uses_last_closed_candle_not_forming_candle():
    runner, adapter, _, _ = build_runner()

    await runner.step(adapter, "A")

    assert runner.last_candles["BTCUSDT"] == 1_000_000 + 58 * 60_000

@pytest.mark.asyncio
async def test_filled_buy_establishes_protective_oco():
    adapter = FakeAdapter()
    emergency = FakeEmergency()
    coordinator = FakeCoordinator()
    router = FakeRouter(
        result={"status": "FILLED", "executedQty": 0.5},
        emergency=emergency,
        execution_coordinator=coordinator,
    )
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 1000.0}, [])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=BuyStrategy(),
    )
    await runner.step(adapter, "A")
    assert len(adapter.oco_calls) == 1
    assert adapter.oco_calls[0]["quantity"] == pytest.approx(0.499)
    assert adapter.oco_calls[0]["current_price"] == pytest.approx(105.9)
    assert adapter.oco_calls[0]["stop_price"] == pytest.approx(100.0)
    assert adapter.oco_calls[0]["take_profit_price"] == pytest.approx(110.0)
    assert coordinator.calls[0]["client_order_id"].startswith("GMAI-OCO-BTCUSDT-")
    assert coordinator.calls[0]["broker_order_list_id"] == "OCO-1"
    assert emergency.frozen == []


@pytest.mark.asyncio
async def test_filled_buy_freezes_account_when_protective_oco_fails():
    adapter = FakeAdapter(oco_error="exchange rejected OCO")
    emergency = FakeEmergency()
    router = FakeRouter(result={"status": "FILLED", "executedQty": 0.5}, emergency=emergency)
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 1000.0}, [])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=BuyStrategy(),
    )
    with pytest.raises(RuntimeError, match="protective OCO was not established"):
        await runner.step(adapter, "A")
    assert len(emergency.frozen) == 1
    assert emergency.frozen[0][0] == "A"
    assert "OCO placement failed" in emergency.frozen[0][1]


class SellStrategy(AdaptiveEnsembleStrategy):
    def evaluate(self, candles):
        return AdaptiveDecision(
            signal=Signal.SELL,
            confidence=0.9,
            stop_price=100.0,
            take_profit_price=110.0,
            regime=MarketRegime.TREND_UP,
            model_score=0.8,
        )


@pytest.mark.asyncio
async def test_sell_cancels_bot_oco_then_uses_free_balance_and_confirms_fill():
    adapter = FakeAdapter()
    emergency = FakeEmergency()
    router = FakeRouter(
        result={"status": "FILLED", "executedQty": 0.499},
        emergency=emergency,
    )
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 900.0}, [{"asset": "BTC", "quantity": 0.5}])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2, live_max_order_notional_usdt=1000.0),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=SellStrategy(),
    )

    await runner.step(adapter, "A")

    assert adapter.cancel_calls == ["BTCUSDT"]
    assert len(router.calls) == 1
    assert router.calls[0][1].side.value == "SELL"
    assert router.calls[0][1].quantity == pytest.approx(0.499)
    assert emergency.frozen == []


@pytest.mark.asyncio
async def test_sell_freezes_account_when_oco_cancel_or_verification_fails():
    class UnsafeAdapter(FakeAdapter):
        async def cancel_protective_ocos_for_symbol(self, symbol):
            raise RuntimeError("OCO still active")

    adapter = UnsafeAdapter()
    emergency = FakeEmergency()
    router = FakeRouter(
        result={"status": "FILLED", "executedQty": 0.5},
        emergency=emergency,
    )
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 900.0}, [{"asset": "BTC", "quantity": 0.5}])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2, live_max_order_notional_usdt=1000.0),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=SellStrategy(),
    )

    with pytest.raises(RuntimeError, match="account frozen"):
        await runner.step(adapter, "A")

    assert router.calls == []
    assert len(emergency.frozen) == 1


@pytest.mark.asyncio
async def test_sell_freezes_account_when_broker_reports_partial_fill():
    adapter = FakeAdapter()
    emergency = FakeEmergency()
    router = FakeRouter(
        result={"status": "PARTIALLY_FILLED", "executedQty": 0.2},
        emergency=emergency,
    )
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 900.0}, [{"asset": "BTC", "quantity": 0.5}])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2, live_max_order_notional_usdt=1000.0),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=SellStrategy(),
    )

    with pytest.raises(RuntimeError, match="account frozen"):
        await runner.step(adapter, "A")

    assert len(router.calls) == 1
    assert len(emergency.frozen) == 1


@pytest.mark.asyncio
async def test_sell_preserves_oco_when_full_position_exceeds_order_notional_cap():
    adapter = FakeAdapter()
    emergency = FakeEmergency()
    router = FakeRouter(
        result={"status": "FILLED", "executedQty": 0.1},
        emergency=emergency,
    )
    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 900.0}, [{"asset": "BTC", "quantity": 0.5}])
    runner = LiveStrategyRunner(
        settings=Settings(trading_mode="TESTNET", allowed_symbols="BTCUSDT",
                          binance_account_id="A", binance_base_url="https://testnet.binance.vision",
                          scalping_max_spread_pct=0.2, live_max_order_notional_usdt=20.0),
        accounts=FakeAccounts(adapter), router=router, portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0), market_data=MarketDataStore(),
        strategy=SellStrategy(),
    )

    await runner.step(adapter, "A")

    # The active OCO is not canceled, and no partial unprotected SELL is sent.
    assert getattr(adapter, "cancel_calls", []) == []
    assert router.calls == []
    assert emergency.frozen == []
