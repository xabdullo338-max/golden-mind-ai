from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from math import sqrt
from statistics import mean, pstdev
from typing import Awaitable, Callable, Sequence

from .strategy_engine import Candle


@dataclass(frozen=True)
class MarketAssessment:
    symbol: str
    last_price: float
    change_24h_pct: float
    trend: str
    sma_20: float
    sma_50: float
    volatility_24h_pct: float
    volume_ratio: float
    high_24h: float
    low_24h: float
    signal: str
    confidence: float
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        result = asdict(self)
        result["reasons"] = list(self.reasons)
        return result


def analyze_candles(symbol: str, candles: Sequence[Candle]) -> MarketAssessment:
    """Create a conservative, read-only market snapshot from completed 1h candles."""
    if len(candles) < 51:
        raise ValueError("at least 51 hourly candles are required")
    rows = list(candles)
    if any(c.close <= 0 or c.high <= 0 or c.low <= 0 or c.volume < 0 for c in rows):
        raise ValueError("candles contain invalid prices or volume")
    if any(c.high < c.low for c in rows):
        raise ValueError("candle high cannot be below low")

    closes = [float(c.close) for c in rows]
    volumes = [float(c.volume) for c in rows]
    last = closes[-1]
    prior_24h = closes[-25]
    change = (last / prior_24h - 1.0) * 100.0
    sma20 = mean(closes[-20:])
    sma50 = mean(closes[-50:])
    returns = [
        (closes[i] / closes[i - 1] - 1.0) * 100.0
        for i in range(len(closes) - 24, len(closes))
        if closes[i - 1] > 0
    ]
    volatility = pstdev(returns) * sqrt(24) if len(returns) > 1 else 0.0
    baseline_volume = mean(volumes[-21:-1])
    volume_ratio = volumes[-1] / baseline_volume if baseline_volume > 0 else 0.0
    high = max(c.high for c in rows[-24:])
    low = min(c.low for c in rows[-24:])

    reasons: list[str] = []
    if sma20 > sma50 and change > 0:
        trend = "UP"
        reasons.append("SMA20 is above SMA50 and 24h return is positive")
    elif sma20 < sma50 and change < 0:
        trend = "DOWN"
        reasons.append("SMA20 is below SMA50 and 24h return is negative")
    else:
        trend = "SIDEWAYS"
        reasons.append("moving averages and 24h return do not confirm one direction")

    if volume_ratio >= 1.5:
        reasons.append("latest hourly volume is at least 1.5x its prior 20-hour average")
    else:
        reasons.append("volume confirmation is weak or neutral")

    # This is a market-context label, not an order instruction.
    if volatility >= 2.5:
        signal = "BLOCK"
        reasons.append("24h realized volatility is elevated; avoid fresh entries")
    elif trend == "UP" and volume_ratio >= 1.2:
        signal = "WATCH_BUY"
    elif trend == "DOWN" and volume_ratio >= 1.2:
        signal = "WATCH_SELL"
    else:
        signal = "WAIT"

    confidence = min(
        0.95,
        0.50
        + min(abs(change) / 10.0, 0.20)
        + min(abs(sma20 - sma50) / last * 10.0, 0.15)
        + (0.10 if volume_ratio >= 1.5 else 0.0),
    )
    return MarketAssessment(
        symbol=symbol.upper(),
        last_price=last,
        change_24h_pct=change,
        trend=trend,
        sma_20=sma20,
        sma_50=sma50,
        volatility_24h_pct=volatility,
        volume_ratio=volume_ratio,
        high_24h=high,
        low_24h=low,
        signal=signal,
        confidence=round(confidence, 4),
        reasons=tuple(reasons),
    )


class MarketIntelligenceService:
    """Read-only multi-symbol market context; never places or routes orders."""

    def __init__(
        self,
        candle_provider: Callable[[str, str, int], Awaitable[list[dict]]],
        symbols: Sequence[str],
        max_concurrency: int = 5,
    ) -> None:
        self.candle_provider = candle_provider
        self.symbols = tuple(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
        self.max_concurrency = max(1, min(int(max_concurrency), 10))

    async def snapshot(self) -> dict:
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def assess(symbol: str) -> tuple[dict | None, dict | None]:
            try:
                # Bound concurrent public requests to avoid a burst against Binance.
                async with semaphore:
                    rows = await self.candle_provider(symbol, "1h", 60)
                candles = [row if isinstance(row, Candle) else Candle(**row) for row in rows]
                return analyze_candles(symbol, candles).to_dict(), None
            except Exception as exc:
                # A missing symbol must not hide healthy results for other markets.
                return None, {"symbol": symbol, "reason": str(exc)[:240]}

        results = await asyncio.gather(*(assess(symbol) for symbol in self.symbols))
        assessments = [assessment for assessment, _ in results if assessment is not None]
        unavailable = [failure for _, failure in results if failure is not None]
        assessments.sort(key=lambda item: abs(item["change_24h_pct"]), reverse=True)
        return {
            "mode": "READ_ONLY",
            "timeframe": "1h",
            "markets": assessments,
            "unavailable": unavailable,
            "macro_news": {
                "status": "NOT_CONNECTED",
                "note": "No verified macro/news feed is configured; do not infer event risk from price data.",
            },
            "execution": "DISABLED_BY_THIS_MODULE",
        }
