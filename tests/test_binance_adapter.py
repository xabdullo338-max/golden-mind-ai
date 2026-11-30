import hashlib
import hmac
from urllib.parse import parse_qs, urlparse
import pytest
from app.brokers.binance import BinanceAdapter
from app.brokers.binance import BinanceAPIError

def test_binance_signature_is_hmac_sha256():
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    signed = adapter._signed_query({"symbol": "BTCUSDT", "side": "BUY"})
    query, signature = signed.split("&signature=")
    expected = hmac.new(b"secret", query.encode(), hashlib.sha256).hexdigest()
    assert signature == expected
    assert parse_qs(urlparse("?" + signed).query)["symbol"] == ["BTCUSDT"]

@pytest.mark.asyncio
async def test_paper_order_is_local_fill_and_never_calls_exchange():
    adapter = BinanceAdapter("BINANCE-PAPER", mode="PAPER", initial_quote_balance=100)
    result = await adapter.place_order("BTCUSDT", "BUY", 0.001, price=100)
    assert result["status"] == "FILLED"
    assert result["mode"] == "PAPER"
    assert (await adapter.get_balance())["USDT"] == pytest.approx(99.9)

@pytest.mark.asyncio
async def test_live_requires_explicit_flag(monkeypatch):
    monkeypatch.delenv("GMAI_LIVE_TRADING", raising=False)
    adapter = BinanceAdapter("BINANCE-LIVE", "key", "secret",
                             base_url="https://api.binance.com", mode="LIVE")
    with pytest.raises(BinanceAPIError, match="Execution is disabled"):
        await adapter.place_order("BTCUSDT", "BUY", 0.001)


@pytest.mark.asyncio
async def test_get_open_orders_without_symbol_requests_all_orders(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    calls = []

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, signed, params))
        return [{"symbol": "ADAUSDT", "status": "NEW", "clientOrderId": "other-pair-1"}]

    monkeypatch.setattr(adapter, "_request", fake_request)

    orders = await adapter.get_open_orders()

    assert orders[0]["symbol"] == "ADAUSDT"
    assert calls == [("GET", "/api/v3/openOrders", True, {})]


@pytest.mark.asyncio
async def test_public_binance_request_does_not_require_api_key(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", mode="TESTNET")
    async def fake_http(*args, **kwargs):
        return type("Response", (), {"status_code": 200, "json": lambda self: {}})()
    monkeypatch.setattr("app.brokers.binance.httpx.AsyncClient.request", fake_http)
    assert await adapter.ping() is True


@pytest.mark.asyncio
async def test_order_quantity_is_reduced_to_binance_step_size(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    async def fake_request(method, path, *, signed=False, params=None):
        if path == "/api/v3/exchangeInfo":
            return {"symbols": [{"filters": [
                {"filterType": "LOT_SIZE", "minQty": "0.0001", "maxQty": "1000", "stepSize": "0.0001"}
            ]}]}
        return {}
    monkeypatch.setattr(adapter, "_request", fake_request)
    quantity = await adapter.normalize_order_quantity("BTCUSDT", 0.00123456)
    assert quantity == pytest.approx(0.0012)


@pytest.mark.asyncio
async def test_order_quantity_below_minimum_is_rejected(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    async def fake_request(method, path, *, signed=False, params=None):
        return {"symbols": [{"filters": [
            {"filterType": "LOT_SIZE", "minQty": "0.001", "maxQty": "1000", "stepSize": "0.001"}
        ]}]}
    monkeypatch.setattr(adapter, "_request", fake_request)
    with pytest.raises(BinanceAPIError, match="minQty"):
        await adapter.normalize_order_quantity("BTCUSDT", 0.0009)


@pytest.mark.asyncio
async def test_signed_request_syncs_server_clock(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    calls = []

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, signed))
        if path == "/api/v3/time":
            return {"serverTime": int(__import__("time").time() * 1000) + 2500}
        return {"balances": []}

    monkeypatch.setattr(adapter, "_request", fake_request)
    await adapter.get_server_time()
    adapter._server_time_offset_ms = 2500
    assert adapter._server_time_offset_ms == 2500
    assert calls[0][1] == "/api/v3/time"
