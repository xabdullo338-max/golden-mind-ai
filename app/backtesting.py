from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Callable

from .strategy_engine import Candle, Signal, StrategyDecision


@dataclass(frozen=True)
class BacktestTrade:
    entry_timestamp: int
    exit_timestamp: int
    entry_price: float
    exit_price: float
    quantity: float
    gross_pnl: float
    fees: float
    net_pnl: float
    exit_reason: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class BacktestResult:
    initial_cash: float
    final_equity: float
    net_return_pct: float
    max_drawdown_pct: float
    win_rate_pct: float
    profit_factor: float | None
    total_trades: int
    trades: tuple[BacktestTrade, ...]
    equity_curve: tuple[float, ...]

    def to_dict(self) -> dict:
        result = asdict(self)
        result["trades"] = [trade.to_dict() for trade in self.trades]
        result["equity_curve"] = list(self.equity_curve)
        return result


def run_backtest(
    candles: list[Candle],
    strategy: Callable[[list[Candle]], StrategyDecision],
    *,
    initial_cash: float = 300.0,
    risk_per_trade_pct: float = 0.25,
    max_position_pct: float = 25.0,
    fee_pct: float = 0.1,
    slippage_pct: float = 0.05,
) -> BacktestResult:
    """Long-only, fee/slippage-aware backtest with next-bar execution.

    Signals are calculated using candles ending at the previous bar. Entries
    and signal exits execute at the next bar open. Protective stop/target checks
    use the current bar range; if both levels are touched, stop wins.
    """
    if len(candles) < 2:
        raise ValueError("at least two candles are required")
    numeric_parameters = {
        "initial_cash": initial_cash,
        "risk_per_trade_pct": risk_per_trade_pct,
        "max_position_pct": max_position_pct,
        "fee_pct": fee_pct,
        "slippage_pct": slippage_pct,
    }
    if any(not isfinite(float(value)) for value in numeric_parameters.values()):
        raise ValueError("all backtest parameters must be finite")
    if initial_cash <= 0:
        raise ValueError("initial_cash must be positive")
    if not 0 < risk_per_trade_pct <= 100:
        raise ValueError("risk_per_trade_pct must be in (0, 100]")
    if not 0 < max_position_pct <= 100:
        raise ValueError("max_position_pct must be in (0, 100]")
    if not 0 <= fee_pct < 10 or not 0 <= slippage_pct < 10:
        raise ValueError("fee_pct and slippage_pct must be in [0, 10)")
    previous_timestamp: int | None = None
    for candle in candles:
        values = (candle.open, candle.high, candle.low, candle.close, candle.volume)
        if (
            any(not isfinite(float(value)) for value in values)
            or candle.timestamp < 0
            or (previous_timestamp is not None and candle.timestamp <= previous_timestamp)
            or candle.open <= 0 or candle.high <= 0 or candle.low <= 0
            or candle.close <= 0 or candle.volume < 0
            or candle.high < max(candle.open, candle.close)
            or candle.low > min(candle.open, candle.close)
            or candle.high < candle.low
        ):
            raise ValueError("invalid OHLCV candle or non-increasing timestamp")
        previous_timestamp = candle.timestamp

    cash = float(initial_cash)
    quantity = 0.0
    entry_price = 0.0
    entry_fee = 0.0
    entry_timestamp = 0
    stop_price: float | None = None
    target_price: float | None = None
    trades: list[BacktestTrade] = []
    equity_curve: list[float] = [cash]

    def close_position(raw_exit: float, timestamp: int, reason: str) -> None:
        nonlocal cash, quantity, entry_price, entry_fee, entry_timestamp, stop_price, target_price
        exit_price = raw_exit * (1.0 - slippage_pct / 100.0)
        proceeds = quantity * exit_price
        exit_fee = proceeds * fee_pct / 100.0
        cash += proceeds - exit_fee
        gross = (exit_price - entry_price) * quantity
        fees = entry_fee + exit_fee
        trades.append(BacktestTrade(
            entry_timestamp=entry_timestamp,
            exit_timestamp=timestamp,
            entry_price=entry_price,
            exit_price=exit_price,
            quantity=quantity,
            gross_pnl=gross,
            fees=fees,
            net_pnl=gross - fees,
            exit_reason=reason,
        ))
        quantity = 0.0
        entry_price = 0.0
        entry_fee = 0.0
        entry_timestamp = 0
        stop_price = None
        target_price = None

    for index in range(1, len(candles)):
        bar = candles[index]
        previous = candles[:index]
        if quantity > 0:
            # Conservative OHLC handling: if both barriers are crossed, assume
            # the stop happened first. A gap through the stop fills at the open.
            stop_hit = stop_price is not None and bar.low <= stop_price
            target_hit = target_price is not None and bar.high >= target_price
            if stop_hit:
                stop_fill = min(bar.open, stop_price)
                close_position(stop_fill, bar.timestamp, "STOP_LOSS")
            elif target_hit:
                close_position(target_price, bar.timestamp, "TAKE_PROFIT")
            else:
                decision = strategy(previous)
                if decision.signal == Signal.SELL:
                    close_position(bar.open, bar.timestamp, "STRATEGY_EXIT")
        else:
            decision = strategy(previous)
            if decision.signal == Signal.BUY:
                if decision.stop_price is None or not isfinite(float(decision.stop_price)):
                    raise ValueError("BUY signal requires a finite stop_price")
                if decision.take_profit_price is not None and not isfinite(float(decision.take_profit_price)):
                    raise ValueError("take_profit_price must be finite when provided")
                fill = bar.open * (1.0 + slippage_pct / 100.0)
                if not 0 < decision.stop_price < fill:
                    raise ValueError("BUY stop_price must be positive and below the entry fill")
                if decision.take_profit_price is not None and decision.take_profit_price <= fill:
                    raise ValueError("BUY take_profit_price must be above the entry fill")
                equity = cash
                risk_budget = equity * risk_per_trade_pct / 100.0
                risk_per_unit = fill - decision.stop_price
                risk_quantity = risk_budget / risk_per_unit
                notional_quantity = equity * max_position_pct / 100.0 / fill
                affordable_quantity = cash / (fill * (1.0 + fee_pct / 100.0))
                quantity = min(risk_quantity, notional_quantity, affordable_quantity)
                if quantity > 0:
                    entry_price = fill
                    entry_timestamp = bar.timestamp
                    entry_fee = quantity * fill * fee_pct / 100.0
                    cash -= quantity * fill + entry_fee
                    stop_price = decision.stop_price
                    target_price = decision.take_profit_price
                    # The entry bar can also hit a protective level. Do not
                    # defer this check until the next candle.
                    stop_hit = bar.low <= stop_price
                    target_hit = target_price is not None and bar.high >= target_price
                    if stop_hit:
                        close_position(min(bar.open, stop_price), bar.timestamp, "STOP_LOSS")
                    elif target_hit:
                        close_position(target_price, bar.timestamp, "TAKE_PROFIT")

        mark = bar.close
        equity = cash + quantity * mark
        equity_curve.append(equity)

    if quantity > 0:
        final_bar = candles[-1]
        close_position(final_bar.close, final_bar.timestamp, "END_OF_DATA")
        equity_curve[-1] = cash

    final_equity = cash
    peak = initial_cash
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100.0)
    wins = sum(1 for trade in trades if trade.net_pnl > 0)
    gross_profit = sum(trade.net_pnl for trade in trades if trade.net_pnl > 0)
    gross_loss = abs(sum(trade.net_pnl for trade in trades if trade.net_pnl < 0))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (None if gross_profit > 0 else 0.0)
    return BacktestResult(
        initial_cash=initial_cash,
        final_equity=final_equity,
        net_return_pct=(final_equity / initial_cash - 1.0) * 100.0,
        max_drawdown_pct=max_drawdown,
        win_rate_pct=(wins / len(trades) * 100.0) if trades else 0.0,
        profit_factor=profit_factor,
        total_trades=len(trades),
        trades=tuple(trades),
        equity_curve=tuple(equity_curve),
    )
