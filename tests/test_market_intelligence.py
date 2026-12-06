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



def test_paper_adapter_fetches_public_candles_without_api_credentials() -> None:
    from app.brokers.binance import BinanceAdapter

    adapter = BinanceAdapter(
        account_id="PAPER-TEST",
        mode="PAPER",
        api_key="",
        api_secret="",
        market_data_base_url="https://api.binance.com",
    )
    captured = {}

    async def fake_request(method, path, *, signed=False, params=None, base_url=None):
        captured.update({
            "method": method,
            "path": path,
            "signed": signed,
            "params": params,
            "base_url": base_url,
        })
        return [[
            1, "100", "102", "99", "101", "123",
            2, "0", 0, "0", "0", "0"
        ]]

    adapter._request = fake_request
    result = asyncio.run(adapter.get_candles("btcusdt", "1h", 60))

    assert len(result) == 1
    assert result[0]["close"] == 101.0
    assert captured["method"] == "GET"
    assert captured["path"] == "/api/v3/klines"
    assert captured["signed"] is False
    assert captured["base_url"] == "https://api.binance.com"


def test_market_universe_uses_active_spot_usdt_pairs_ranked_by_quote_volume() -> None:
    from app.brokers.binance import BinanceAdapter

    adapter = BinanceAdapter(account_id="PAPER-TEST", mode="PAPER")
    async def fake_request(method, path, *, signed=False, params=None, base_url=None):
        if path.endswith("exchangeInfo"):
            return {"symbols": [
                {"symbol": "BTCUSDT", "status": "TRADING", "quoteAsset": "USDT", "isSpotTradingAllowed": True},
                {"symbol": "ETHUSDT", "status": "TRADING", "quoteAsset": "USDT", "isSpotTradingAllowed": True},
                {"symbol": "BADUSDT", "status": "BREAK", "quoteAsset": "USDT", "isSpotTradingAllowed": True},
                {"symbol": "BTCFDUSD", "status": "TRADING", "quoteAsset": "FDUSD", "isSpotTradingAllowed": True},
            ]}
        return [
            {"symbol": "BTCUSDT", "quoteVolume": "9000"},
            {"symbol": "ETHUSDT", "quoteVolume": "12000"},
            {"symbol": "BADUSDT", "quoteVolume": "99999"},
            {"symbol": "BTCFDUSD", "quoteVolume": "100000"},
        ]

    adapter._request = fake_request
    symbols = asyncio.run(adapter.get_market_universe(limit=2))
    assert symbols == ["ETHUSDT", "BTCUSDT"]

def test_service_bounds_parallel_candle_requests() -> None:
    async def run_test():
        active = 0
        peak = 0

        async def provider(symbol: str, interval: str, limit: int):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return [c.__dict__ for c in candles_for([100.0 + i for i in range(60)])]

        service = MarketIntelligenceService(
            provider,
            [f"COIN{i}USDT" for i in range(8)],
            max_concurrency=2,
        )
        result = await service.snapshot()
        assert len(result["markets"]) == 8
        assert result["unavailable"] == []
        assert peak == 2

    asyncio.run(run_test())
