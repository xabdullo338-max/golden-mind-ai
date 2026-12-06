from __future__ import annotations

import asyncio

import pytest

from app.market_intelligence import MarketIntelligenceService, analyze_candles
from app.strategy_engine import Candle


def candles_for(closes: list[float], volume: float = 100.0) -> list[Candle]:
    return [
        Candle(
            timestamp=i * 3_600_000,
            open=price,
            high=price * 1.01,
            low=price * 0.99,
            close=price,
            volume=volume,
        )
        for i, price in enumerate(closes)
    ]


def test_uptrend_requires_volume_for_watch_buy() -> None:
    closes = [100.0 + i for i in range(60)]
    rows = candles_for(closes, 100.0)
    rows[-1] = Candle(**{**rows[-1].__dict__, "volume": 200.0})
    result = analyze_candles("btcusdt", rows)
    assert result.symbol == "BTCUSDT"
    assert result.trend == "UP"
    assert result.signal == "WATCH_BUY"
    assert result.change_24h_pct > 0


def test_insufficient_candles_rejected() -> None:
    with pytest.raises(ValueError, match="51 hourly candles"):
        analyze_candles("BTCUSDT", candles_for([100.0] * 50))


def test_high_volatility_blocks_new_entry() -> None:
    prices = [100.0]
    for i in range(1, 60):
        prices.append(prices[-1] * (1.04 if i % 2 else 0.96))
    result = analyze_candles("BTCUSDT", candles_for(prices))
    assert result.signal == "BLOCK"


def test_service_isolates_symbol_failure() -> None:
    async def provider(symbol: str, interval: str, limit: int):
        assert interval == "1h"
        assert limit == 60
        if symbol == "BADUSDT":
            raise RuntimeError("feed unavailable")
        return [c.__dict__ for c in candles_for([100.0 + i for i in range(60)])]

    service = MarketIntelligenceService(provider, ["BTCUSDT", "BADUSDT"])
    result = asyncio.run(service.snapshot())
    assert len(result["markets"]) == 1
    assert result["unavailable"][0]["symbol"] == "BADUSDT"
    assert result["macro_news"]["status"] == "NOT_CONNECTED"
    assert result["execution"] == "DISABLED_BY_THIS_MODULE"
