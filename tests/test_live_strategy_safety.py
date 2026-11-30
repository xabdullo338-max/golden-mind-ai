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


class FakeRouter:
    pending_orders = None

    def __init__(self):
        self.calls = []

    async def route(self, account_id, order):
        self.calls.append((account_id, order))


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
