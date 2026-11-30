import pytest

from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.live_strategy import LiveStrategyRunner
from app.market_data import MarketTick
from app.market_data_store import MarketDataStore
from app.order_models import OrderSide
from app.order_router import OrderRouter
from app.portfolio_state import PortfolioStateManager
from app.risk_engine import RiskEngine
from app.strategy_engine import AdaptiveEnsembleStrategy


class StrategyAdapter(BrokerAdapter):
    def __init__(self):
        self.account = BrokerAccount("A", "BINANCE", "TESTNET")
        self.place_calls = 0

    async def get_balance(self):
        return {"USDT": 1000.0}

    async def get_positions(self):
        return []

    async def get_open_orders(self):
        return []

    async def get_candles(self, symbol, interval, limit):
        # 59 closed candles + 1 currently forming candle.
        rows = []
        base = 100.0
        for i in range(limit):
            close = base + i * 0.1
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
            bid=105.8,
            ask=106.0,
            spread_pct=0.19,
            volume=1000.0,
            timestamp=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        )

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        self.place_calls += 1
        return {
            "status": "FILLED",
            "symbol": symbol,
            "side": side,
            "executedQty": quantity,
        }

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


class FixedStrategy(AdaptiveEnsembleStrategy):
    def __init__(self, signal):
        super().__init__()
        self._signal = signal

    def evaluate(self, candles):
        from app.strategy_engine import AdaptiveDecision, MarketRegime
        if self._signal == "BUY":
            return AdaptiveDecision(
                signal=__import__("app.strategy_engine", fromlist=["Signal"]).Signal.BUY,
                confidence=0.9,
                stop_price=100.0,
                take_profit_price=110.0,
                regime=MarketRegime.TREND_UP,
                model_score=0.8,
            )
        return AdaptiveDecision(
            signal=__import__("app.strategy_engine", fromlist=["Signal"]).Signal.HOLD,
            confidence=0.5,
            regime=MarketRegime.UNCERTAIN,
            model_score=0.0,
        )


def build_runner():
    manager = AccountManager()
    adapter = StrategyAdapter()
    manager.register(adapter)

    state = PortfolioStateManager()
    state.reconcile("A", "BINANCE", {"USDT": 1000.0}, [])

    router = OrderRouter(
        manager,
        portfolio_state=state,
        risk_engine=RiskEngine(max_spread_pct=1.0),
        market_data_store=MarketDataStore(),
    )
    runner = LiveStrategyRunner(
        settings=__import__("app.config", fromlist=["Settings"]).Settings(
            trading_mode="TESTNET",
            allowed_symbols="BTCUSDT",
            binance_account_id="A",
            binance_base_url="https://testnet.binance.vision",
        ),
        accounts=manager,
        router=router,
        portfolio_state=state,
        risk_engine=router.risk_engine,
        market_data=router.market_data_store,
        strategy=FixedStrategy("BUY"),
    )
    return runner, adapter, state


@pytest.mark.asyncio
async def test_strategy_does_not_submit_when_account_is_unconfirmed():
    runner, adapter, state = build_runner()
    state.mark_unconfirmed("A", "test disconnect")

    await runner.step(adapter, "A")

    assert adapter.place_calls == 0


@pytest.mark.asyncio
async def test_strategy_marks_processed_closed_candle_only_after_order_acceptance():
    runner, adapter, _ = build_runner()

    await runner.step(adapter, "A")
    assert adapter.place_calls == 1

    # Same closed candle must not trigger a second order.
    await runner.step(adapter, "A")
    assert adapter.place_calls == 1


@pytest.mark.asyncio
async def test_strategy_never_uses_currently_forming_candle_timestamp():
    runner, adapter, _ = build_runner()

    await runner.step(adapter, "A")

    # The forming candle is the final row; runner stores rows[-2] timestamp.
    assert runner.last_candles["BTCUSDT"] == 1_000_000 + 58 * 60_000
