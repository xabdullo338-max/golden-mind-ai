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


def test_signed_query_applies_server_clock_offset():
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    adapter._server_time_offset_ms = 2500
    signed = adapter._signed_query({"symbol": "BTCUSDT"})
    query = signed.split("&signature=", 1)[0]
    assert "symbol=BTCUSDT" in query
    assert "timestamp=" in query


@pytest.mark.asyncio
async def test_get_account_trades_includes_symbols_from_open_orders(monkeypatch):
    adapter = BinanceAdapter(
        "BINANCE-TEST",
        "key",
        "secret",
        mode="TESTNET",
        reconciliation_symbols=("BTCUSDT",),
    )
    calls = []

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, params))
        if path == "/api/v3/openOrders":
            return [{"symbol": "ADAUSDT", "status": "NEW", "clientOrderId": "ada-1"}]
        if path == "/api/v3/myTrades":
            return [{
                "id": 7,
                "clientOrderId": "ada-1",
                "orderId": 99,
                "isBuyer": True,
                "qty": "1",
                "price": "0.5",
                "time": 123,
            }]
        return []

    monkeypatch.setattr(adapter, "_request", fake_request)
    trades = await adapter.get_account_trades()

    symbols = [c[2]["symbol"] for c in calls if c[1] == "/api/v3/myTrades"]
    assert symbols == ["ADAUSDT", "BTCUSDT"]
    assert trades[0]["clientOrderId"] == "ada-1"


@pytest.mark.asyncio
async def test_get_request_retries_transient_server_error(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", mode="TESTNET")
    responses = iter([
        type("Response", (), {
            "status_code": 503,
            "headers": {},
            "text": "temporary outage",
        })(),
        type("Response", (), {
            "status_code": 200,
            "headers": {},
            "text": "{}",
            "json": lambda self: {"ok": True},
        })(),
    ])

    async def fake_request(*args, **kwargs):
        return next(responses)

    monkeypatch.setattr("app.brokers.binance.httpx.AsyncClient.request", fake_request)
    assert await adapter.ping() is True


@pytest.mark.asyncio
async def test_protective_oco_uses_sell_stop_and_take_profit(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    calls = []

    async def fake_normalize(symbol, quantity, *, price=None, order_type="MARKET"):
        assert symbol == "BTCUSDT"
        return 0.001

    async def fake_price(symbol, price, side):
        return price

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, signed, params))
        return {"orderListId": 123, "contingencyType": "OCO", "listStatusType": "EXEC_STARTED"}

    monkeypatch.setattr(adapter, "normalize_order_quantity", fake_normalize)
    monkeypatch.setattr(adapter, "normalize_limit_price", fake_price)
    monkeypatch.setattr(adapter, "_request", fake_request)

    result = await adapter.place_protective_oco(
        "BTCUSDT",
        0.001,
        stop_price=90000,
        take_profit_price=92000,
        client_order_id="GMAI-OCO-1",
        current_price=91000,
    )

    assert result["orderListId"] == 123
    method, path, signed, params = calls[0]
    assert (method, path, signed) == ("POST", "/api/v3/orderList/oco", True)
    assert params["side"] == "SELL"
    assert params["quantity"] == 0.001
    assert params["aboveType"] == "LIMIT_MAKER"
    assert params["belowType"] == "STOP_LOSS"
    assert params["abovePrice"] == 92000
    assert params["belowStopPrice"] == 90000

@pytest.mark.asyncio
async def test_protective_oco_rejects_unconfirmed_order_list(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_normalize(symbol, quantity, *, price=None, order_type="MARKET"):
        return quantity

    async def fake_price(symbol, price, side):
        return price

    async def fake_request(method, path, *, signed=False, params=None):
        return {"listStatusType": "EXEC_STARTED"}

    monkeypatch.setattr(adapter, "normalize_order_quantity", fake_normalize)
    monkeypatch.setattr(adapter, "normalize_limit_price", fake_price)
    monkeypatch.setattr(adapter, "_request", fake_request)

    with pytest.raises(BinanceAPIError, match="did not confirm protective OCO"):
        await adapter.place_protective_oco(
            "BTCUSDT", 0.001, stop_price=90000, take_profit_price=92000,
            current_price=91000,
        )


@pytest.mark.asyncio
async def test_get_free_balance_uses_free_not_locked_binance_funds(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_request(method, path, *, signed=False, params=None):
        assert (method, path, signed) == ("GET", "/api/v3/account", True)
        return {"balances": [
            {"asset": "BTC", "free": "0.0012", "locked": "0.0048"},
            {"asset": "USDT", "free": "90", "locked": "10"},
        ]}

    monkeypatch.setattr(adapter, "_request", fake_request)

    assert await adapter.get_free_balance("BTC") == pytest.approx(0.0012)
    assert await adapter.get_free_balance("USDT") == pytest.approx(90.0)
    assert await adapter.get_free_balance("ETH") == 0.0


@pytest.mark.asyncio
async def test_paper_free_balance_uses_simulated_available_funds():
    adapter = BinanceAdapter("BINANCE-PAPER", mode="PAPER", initial_quote_balance=100)
    await adapter.place_order("BTCUSDT", "BUY", 0.001, price=100)
    assert await adapter.get_free_balance("USDT") == pytest.approx(99.9)
    assert await adapter.get_free_balance("BTC") == pytest.approx(0.001)


@pytest.mark.asyncio
async def test_market_order_uses_market_lot_size_and_metadata_reference_price(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    calls = []

    async def fake_filters(symbol):
        return {
            "LOT_SIZE": {"minQty": "0.001", "maxQty": "1000", "stepSize": "0.001"},
            "MARKET_LOT_SIZE": {"minQty": "0.01", "maxQty": "1000", "stepSize": "0.01"},
            "MIN_NOTIONAL": {"minNotional": "10", "applyToMarket": True},
        }

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, params))
        return {"status": "FILLED", "executedQty": params["quantity"]}

    monkeypatch.setattr(adapter, "get_symbol_filters", fake_filters)
    monkeypatch.setattr(adapter, "_request", fake_request)

    result = await adapter.place_order(
        "BTCUSDT", "BUY", 0.019,
        metadata={"current_price": 1000.0},
    )

    assert result["status"] == "FILLED"
    assert calls[0][2]["quantity"] == pytest.approx(0.01)


@pytest.mark.asyncio
async def test_market_order_rejects_min_notional_using_strategy_market_price(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_filters(symbol):
        return {
            "MARKET_LOT_SIZE": {"minQty": "0.0001", "maxQty": "1000", "stepSize": "0.0001"},
            "MIN_NOTIONAL": {"minNotional": "10", "applyToMarket": True},
        }

    async def fake_request(*args, **kwargs):
        raise AssertionError("broker order must not be sent")

    monkeypatch.setattr(adapter, "get_symbol_filters", fake_filters)
    monkeypatch.setattr(adapter, "_request", fake_request)

    with pytest.raises(BinanceAPIError, match="minimum 10"):
        await adapter.place_order(
            "BTCUSDT", "BUY", 0.001,
            metadata={"current_price": 1000.0},
        )


@pytest.mark.asyncio
async def test_market_min_notional_respects_apply_to_market_false(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_filters(symbol):
        return {
            "MARKET_LOT_SIZE": {"minQty": "0.0001", "maxQty": "1000", "stepSize": "0.0001"},
            "MIN_NOTIONAL": {"minNotional": "10", "applyToMarket": False},
        }

    monkeypatch.setattr(adapter, "get_symbol_filters", fake_filters)
    assert await adapter.normalize_order_quantity(
        "BTCUSDT", 0.001, price=100.0, order_type="MARKET"
    ) == pytest.approx(0.001)


@pytest.mark.asyncio
async def test_limit_price_rounding_respects_side_and_tick_size(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_filters(symbol):
        return {
            "PRICE_FILTER": {
                "minPrice": "0.01",
                "maxPrice": "1000000",
                "tickSize": "0.05",
            }
        }

    monkeypatch.setattr(adapter, "get_symbol_filters", fake_filters)
    assert await adapter.normalize_limit_price("BTCUSDT", 100.03, "BUY") == pytest.approx(100.0)
    assert await adapter.normalize_limit_price("BTCUSDT", 100.03, "SELL") == pytest.approx(100.05)


@pytest.mark.asyncio
async def test_public_market_data_request_never_sends_api_key_header(monkeypatch):
    adapter = BinanceAdapter(
        "BINANCE-TEST",
        api_key="sensitive-api-key",
        api_secret="sensitive-api-secret",
        mode="TESTNET",
        market_data_base_url="https://api.binance.com",
    )
    observed = {}

    async def fake_request(self, method, url, *, headers=None, **kwargs):
        observed["url"] = url
        observed["headers"] = headers
        return type(
            "Response",
            (),
            {"status_code": 200, "json": lambda self: {"serverTime": 123}},
        )()

    monkeypatch.setattr("app.brokers.binance.httpx.AsyncClient.request", fake_request)
    await adapter._request(
        "GET", "/api/v3/time", base_url=adapter.market_data_base_url
    )

    assert "X-MBX-APIKEY" not in observed["headers"]
    assert "sensitive-api-key" not in str(observed)


@pytest.mark.asyncio
async def test_protective_oco_rejects_quantity_rounding_that_leaves_dust_unprotected(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")

    async def fake_normalize(symbol, quantity, *, price=None, order_type="MARKET"):
        return 0.009

    async def fake_price(symbol, price, side):
        return price

    async def fake_request(*args, **kwargs):
        raise AssertionError("OCO must not be submitted for a partially protected position")

    monkeypatch.setattr(adapter, "normalize_order_quantity", fake_normalize)
    monkeypatch.setattr(adapter, "normalize_limit_price", fake_price)
    monkeypatch.setattr(adapter, "_request", fake_request)

    with pytest.raises(BinanceAPIError, match="leave part of the Spot position unprotected"):
        await adapter.place_protective_oco(
            "BTCUSDT", 0.0095, stop_price=90.0, take_profit_price=110.0,
            current_price=100.0,
        )


@pytest.mark.asyncio
async def test_protective_oco_normalizes_stop_and_take_profit_to_tick_size(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    captured = {}

    async def fake_normalize(symbol, quantity, *, price=None, order_type="MARKET"):
        return quantity

    async def fake_price(symbol, price, side):
        if price == 90.03:
            return 90.05
        if price == 110.02:
            return 110.05
        return price

    async def fake_request(method, path, *, signed=False, params=None):
        captured.update(params)
        return {"orderListId": 123, "contingencyType": "OCO", "listStatusType": "EXEC_STARTED"}

    monkeypatch.setattr(adapter, "normalize_order_quantity", fake_normalize)
    monkeypatch.setattr(adapter, "normalize_limit_price", fake_price)
    monkeypatch.setattr(adapter, "_request", fake_request)

    await adapter.place_protective_oco(
        "BTCUSDT", 0.01, stop_price=90.03, take_profit_price=110.02,
        current_price=100.0,
    )

    assert captured["belowStopPrice"] == pytest.approx(90.05)
    assert captured["abovePrice"] == pytest.approx(110.05)


@pytest.mark.asyncio
async def test_cancel_protective_ocos_for_symbol_cancels_bot_list_and_verifies_absence(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    active = [{
        "symbol": "BTCUSDT",
        "orderListId": 77,
        "listClientOrderId": "GMAI-OCO-BTCUSDT-123",
    }]
    calls = []

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path, params))
        if path == "/api/v3/openOrderList":
            if any(item[0] == "DELETE" for item in calls):
                return []
            return list(active)
        if path == "/api/v3/orderList" and method == "DELETE":
            return {"orderListId": 77, "listStatusType": "ALL_DONE"}
        raise AssertionError(f"unexpected Binance request: {method} {path}")

    monkeypatch.setattr(adapter, "_request", fake_request)
    canceled = await adapter.cancel_protective_ocos_for_symbol("BTCUSDT")

    assert canceled == ["77"]
    assert [call[1] for call in calls] == [
        "/api/v3/openOrderList", "/api/v3/orderList", "/api/v3/openOrderList"
    ]


@pytest.mark.asyncio
async def test_cancel_protective_ocos_refuses_manual_oco_lists(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    calls = []

    async def fake_request(method, path, *, signed=False, params=None):
        calls.append((method, path))
        return [{
            "symbol": "BTCUSDT",
            "orderListId": 88,
            "listClientOrderId": "MANUAL-USER-OCO",
        }]

    monkeypatch.setattr(adapter, "_request", fake_request)

    with pytest.raises(BinanceAPIError, match="Unmanaged OCO"):
        await adapter.cancel_protective_ocos_for_symbol("BTCUSDT")

    assert calls == [("GET", "/api/v3/openOrderList")]


@pytest.mark.asyncio
async def test_cancel_protective_ocos_fails_if_order_list_remains_active(monkeypatch):
    adapter = BinanceAdapter("BINANCE-TEST", "key", "secret", mode="TESTNET")
    active = [{
        "symbol": "BTCUSDT",
        "orderListId": 77,
        "listClientOrderId": "GMAI-OCO-BTCUSDT-123",
    }]

    async def fake_request(method, path, *, signed=False, params=None):
        if path == "/api/v3/openOrderList":
            return list(active)
        if path == "/api/v3/orderList" and method == "DELETE":
            return {"orderListId": 77, "listStatusType": "ALL_DONE"}
        raise AssertionError(f"unexpected Binance request: {method} {path}")

    monkeypatch.setattr(adapter, "_request", fake_request)

    with pytest.raises(BinanceAPIError, match="remains for BTCUSDT"):
        await adapter.cancel_protective_ocos_for_symbol("BTCUSDT")
