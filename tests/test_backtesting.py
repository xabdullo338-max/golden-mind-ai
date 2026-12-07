from __future__ import annotations

import pytest
from dataclasses import replace

from app.backtesting import run_backtest
from app.strategy_engine import Candle, Signal, StrategyDecision


def bars(prices: list[tuple[float, float, float, float]]) -> list[Candle]:
    return [
        Candle(timestamp=i * 60_000, open=o, high=h, low=l, close=c, volume=100.0)
        for i, (o, h, l, c) in enumerate(prices)
    ]


class OneShotLong:
    def __init__(self):
        self.calls = 0

    def __call__(self, history):
        self.calls += 1
        if self.calls == 1:
            return StrategyDecision(Signal.BUY, 0.9, stop_price=95.0, take_profit_price=110.0)
        return StrategyDecision(Signal.HOLD, 0.5)


def test_backtest_executes_entry_on_next_bar_and_accounts_for_fees():
    candles = bars([
        (100, 101, 99, 100),
        (100, 105, 99, 104),
        (104, 112, 103, 111),
    ])
    result = run_backtest(
        candles,
        OneShotLong(),
        initial_cash=300,
        risk_per_trade_pct=1,
        max_position_pct=50,
        fee_pct=0.1,
        slippage_pct=0,
    )
    assert result.total_trades == 1
    assert result.trades[0].entry_timestamp == 60_000
    assert result.trades[0].exit_reason == "TAKE_PROFIT"
    assert result.final_equity > 300
    assert result.trades[0].fees > 0


def test_backtest_prefers_stop_when_stop_and_target_hit_same_bar():
    candles = bars([
        (100, 101, 99, 100),
        (100, 111, 94, 100),
    ])
    result = run_backtest(
        candles,
        OneShotLong(),
        initial_cash=300,
        risk_per_trade_pct=1,
        max_position_pct=50,
        fee_pct=0,
        slippage_pct=0,
    )
    assert result.total_trades == 1
    assert result.trades[0].exit_reason == "STOP_LOSS"
    assert result.trades[0].exit_price == 95


def test_backtest_rejects_invalid_candles_and_parameters():
    with pytest.raises(ValueError, match="invalid OHLCV"):
        run_backtest(
            bars([(100, 99, 101, 100), (100, 101, 99, 100)]),
            OneShotLong(),
        )
    with pytest.raises(ValueError, match="max_position_pct"):
        run_backtest(
            bars([(100, 101, 99, 100), (100, 101, 99, 100)]),
            OneShotLong(),
            max_position_pct=0,
        )


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_backtest_rejects_non_finite_market_data_and_parameters(bad_value):
    valid = bars([(100, 101, 99, 100), (100, 101, 99, 100)])
    invalid_candle = [valid[0], replace(valid[1], close=bad_value)]
    with pytest.raises(ValueError, match="invalid OHLCV"):
        run_backtest(invalid_candle, OneShotLong())

    with pytest.raises(ValueError, match="parameters must be finite"):
        run_backtest(valid, OneShotLong(), initial_cash=bad_value)


def test_backtest_rejects_non_increasing_candle_timestamps():
    candles = bars([(100, 101, 99, 100), (100, 101, 99, 100)])
    candles[1] = replace(candles[1], timestamp=candles[0].timestamp)
    with pytest.raises(ValueError, match="non-increasing timestamp"):
        run_backtest(candles, OneShotLong())


def test_backtest_rejects_invalid_protective_levels():
    class InvalidStop:
        def __call__(self, history):
            return StrategyDecision(Signal.BUY, 0.9, stop_price=float("nan"), take_profit_price=110.0)

    with pytest.raises(ValueError, match="finite stop_price"):
        run_backtest(
            bars([(100, 101, 99, 100), (100, 101, 99, 100)]),
            InvalidStop(),
        )

    class InvalidTarget:
        def __call__(self, history):
            return StrategyDecision(Signal.BUY, 0.9, stop_price=95.0, take_profit_price=99.0)

    with pytest.raises(ValueError, match="above the entry fill"):
        run_backtest(
            bars([(100, 101, 99, 100), (100, 101, 99, 100)]),
            InvalidTarget(),
        )
