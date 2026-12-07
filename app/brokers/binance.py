from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import time
from typing import Any
from urllib.parse import urlencode
import httpx
from .base import BrokerAdapter, BrokerAccount
from ..market_data import MarketTick
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP

class BinanceAPIError(RuntimeError):
    pass

class BinanceAdapter(BrokerAdapter):
    """Binance Spot adapter: PAPER simulation, TESTNET/DEMO sandbox, LIVE real account."""

    def __init__(self, account_id: str, api_key: str = "", api_secret: str = "",
                 base_url: str = "https://testnet.binance.vision", mode: str = "PAPER",
                 initial_quote_balance: float = 300.0, timeout_seconds: float = 10.0,
                 reconciliation_symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"),
                 market_data_base_url: str = "https://api.binance.com"):
        self.account = BrokerAccount(account_id, "BINANCE", mode)
        self.api_key, self.api_secret = api_key, api_secret
        self.base_url = base_url.rstrip("/")
        self.market_data_base_url = market_data_base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.reconciliation_symbols = tuple(s.upper() for s in reconciliation_symbols if s.strip())
        self._paper_cash = float(initial_quote_balance)
        self._paper_positions: dict[str, float] = {}
        self._paper_orders: dict[str, dict[str, Any]] = {}
        self._symbol_filters_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._server_time_offset_ms = 0
        self._last_server_time_sync = 0.0

    def _signed_query(self, params: dict[str, Any]) -> str:
        if not self.api_secret:
            raise BinanceAPIError("API secret is required for authenticated Binance mode")
        clean = {k: v for k, v in params.items() if v is not None}
        clean.setdefault("timestamp", int(time.time() * 1000) + self._server_time_offset_ms)
        clean.setdefault("recvWindow", 5000)
        query = urlencode(clean, doseq=True)
        signature = hmac.new(self.api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
        return f"{query}&signature={signature}"

    async def _request(self, method: str, path: str, *, signed: bool = False,
                       params: dict[str, Any] | None = None,
                       base_url: str | None = None):
        if signed and not self.api_key:
            raise BinanceAPIError("API key is required for authenticated Binance mode")
        if signed and time.monotonic() - self._last_server_time_sync > 300:
            await self._sync_server_clock()
        params = params or {}
        # Never disclose account credentials to public market-data hosts.
        # Binance requires this header only for signed/private endpoints.
        headers = {"X-MBX-APIKEY": self.api_key} if signed else {}
        retryable = method.upper() == "GET"
        max_attempts = 3 if retryable else (2 if signed else 1)

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            for attempt in range(max_attempts):
                url = f"{(base_url or self.base_url).rstrip('/')}{path}"
                if signed:
                    url += "?" + self._signed_query(params)
                else:
                    query = urlencode({k: v for k, v in params.items() if v is not None})
                    if query:
                        url += "?" + query
                try:
                    response = await client.request(method, url, headers=headers)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    if not retryable or attempt + 1 >= max_attempts:
                        raise BinanceAPIError(f"Binance network error: {type(exc).__name__}") from exc
                    await asyncio.sleep(0.25 * (2 ** attempt))
                    continue

                if response.status_code < 400:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise BinanceAPIError("Binance returned invalid JSON") from exc

                retry_after = response.headers.get("Retry-After")
                retryable_status = response.status_code == 429 or response.status_code in {500, 502, 503, 504}
                if retryable and retryable_status and attempt + 1 < max_attempts:
                    try:
                        delay = min(5.0, max(0.1, float(retry_after))) if retry_after else 0.25 * (2 ** attempt)
                    except ValueError:
                        delay = 0.25 * (2 ** attempt)
                    await asyncio.sleep(delay)
                    continue

                body = response.text[:500]
                if signed and response.status_code in {400, 401} and "-1021" in body and attempt == 0:
                    await self._sync_server_clock()
                    continue
                raise BinanceAPIError(f"Binance API {response.status_code}: {body}")

        raise BinanceAPIError("Binance request failed")

    def _execution_allowed(self) -> bool:
        if self.account.mode in {"TESTNET", "DEMO"}:
            return True
        if self.account.mode == "LIVE":
            return os.getenv("GMAI_LIVE_TRADING", "false").lower() in {"1", "true", "yes"}
        return False

    async def close(self) -> None:
        return None

    async def _sync_server_clock(self) -> None:
        server_time = await self.get_server_time()
        self._server_time_offset_ms = server_time - int(time.time() * 1000)
        self._last_server_time_sync = time.monotonic()

    async def ping(self) -> bool:
        await self._request("GET", "/api/v3/ping")
        return True

    async def get_symbol_filters(self, symbol: str) -> dict[str, Any]:
        symbol = symbol.upper()
        now = time.monotonic()
        cached = self._symbol_filters_cache.get(symbol)
        if cached and now - cached[0] < 300:
            return cached[1]
        info = await self._request("GET", "/api/v3/exchangeInfo", params={"symbol": symbol})
        symbols = info.get("symbols") or []
        if not symbols:
            raise BinanceAPIError(f"Binance symbol not found: {symbol}")
        filters = {str(item.get("filterType")): item for item in symbols[0].get("filters", [])}
        self._symbol_filters_cache[symbol] = (now, filters)
        return filters

    async def normalize_order_quantity(self, symbol: str, quantity: float, price: float | None = None, *, order_type: str = "MARKET") -> float:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if self.account.mode == "PAPER":
            return float(quantity)
        filters = await self.get_symbol_filters(symbol)
        normalized_type = order_type.upper()
        lot = (
            filters.get("MARKET_LOT_SIZE") or filters.get("LOT_SIZE")
            if normalized_type == "MARKET"
            else filters.get("LOT_SIZE")
        )
        if lot:
            step = Decimal(str(lot.get("stepSize", "0")))
            minimum = Decimal(str(lot.get("minQty", "0")))
            maximum = Decimal(str(lot.get("maxQty", "0")))
            q = Decimal(str(quantity))
            if step > 0:
                q = (q / step).to_integral_value(rounding=ROUND_DOWN) * step
            if minimum > 0 and q < minimum:
                raise BinanceAPIError(f"Order quantity {quantity} is below Binance minQty {minimum} for {symbol}")
            if maximum > 0 and q > maximum:
                raise BinanceAPIError(f"Order quantity {quantity} exceeds Binance maxQty {maximum} for {symbol}")
            quantity = float(q)
        notional_filter = filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL")
        enforce_minimum = True
        if normalized_type == "MARKET" and notional_filter:
            market_flag = (
                notional_filter.get("applyMinToMarket", notional_filter.get("applyToMarket", True))
            )
            enforce_minimum = bool(market_flag)
        if notional_filter and price is not None and enforce_minimum:
            min_notional = Decimal(str(notional_filter.get("minNotional", "0")))
            if min_notional > 0 and Decimal(str(quantity)) * Decimal(str(price)) < min_notional:
                raise BinanceAPIError(
                    f"Order notional is below Binance minimum {min_notional} USDT for {symbol}"
                )
        return quantity

    async def normalize_limit_price(self, symbol: str, price: float, side: str) -> float:
        if price <= 0:
            raise ValueError("limit price must be positive")
        filters = await self.get_symbol_filters(symbol)
        price_filter = filters.get("PRICE_FILTER")
        if not price_filter:
            return float(price)
        value = Decimal(str(price))
        tick = Decimal(str(price_filter.get("tickSize", "0")))
        minimum = Decimal(str(price_filter.get("minPrice", "0")))
        maximum = Decimal(str(price_filter.get("maxPrice", "0")))
        if tick > 0:
            rounding = ROUND_DOWN if side.upper() == "BUY" else ROUND_UP
            value = (value / tick).to_integral_value(rounding=rounding) * tick
        if minimum > 0 and value < minimum:
            raise BinanceAPIError(f"Limit price is below Binance minPrice {minimum} for {symbol}")
        if maximum > 0 and value > maximum:
            raise BinanceAPIError(f"Limit price exceeds Binance maxPrice {maximum} for {symbol}")
        return float(value)

    async def get_server_time(self) -> int:
        return int((await self._request("GET", "/api/v3/time"))["serverTime"])

    async def get_balance(self) -> dict[str, float]:
        if self.account.mode == "PAPER":
            result = {"USDT": self._paper_cash}
            for symbol, qty in self._paper_positions.items():
                if qty > 0:
                    result[symbol.removesuffix("USDT")] = qty
            return result
        result = await self._request("GET", "/api/v3/account", signed=True)
        return {item["asset"]: float(item["free"]) + float(item["locked"])
                for item in result.get("balances", [])
                if float(item["free"]) + float(item["locked"]) > 0}

    async def get_free_balance(self, asset: str) -> float:
        """Return the broker's immediately spendable amount for one asset.

        get_balance() intentionally includes locked funds for reconciliation;
        order sizing must use free funds only.
        """
        asset = asset.upper().strip()
        if not asset:
            raise ValueError("asset is required")
        if self.account.mode == "PAPER":
            if asset == "USDT":
                return max(0.0, self._paper_cash)
            return max(0.0, self._paper_positions.get(f"{asset}USDT", 0.0))
        result = await self._request("GET", "/api/v3/account", signed=True)
        for item in result.get("balances", []):
            if str(item.get("asset", "")).upper() == asset:
                return max(0.0, float(item.get("free", 0.0) or 0.0))
        return 0.0

    async def get_positions(self) -> list[dict[str, Any]]:
        if self.account.mode == "PAPER":
            return [{"asset": s.removesuffix("USDT"), "quantity": q}
                    for s, q in self._paper_positions.items() if q > 0]
        balances = await self.get_balance()
        # Reconciliation should cover the trading universe managed by this
        # account, not arbitrary non-USDT assets that may exist in a Binance
        # account (for example faucet/test assets or dust with no USDT market).
        # Those unrelated assets cannot be reconstructed through the configured
        # trade-history symbols and must not prevent a clean startup.
        managed_assets = {
            symbol.upper().removesuffix("USDT")
            for symbol in self.reconciliation_symbols
            if symbol.upper().endswith("USDT")
        }
        return [
            {"asset": asset, "quantity": quantity}
            for asset, quantity in balances.items()
            if asset.upper() in managed_assets and quantity > 0
        ]

    async def get_candles(self, symbol: str, interval: str = "1m", limit: int = 100) -> list[dict[str, Any]]:
        """Fetch public candles independently of account mode and trade credentials.

        PAPER uses the public Binance market-data host by default, while order
        execution remains isolated behind the configured execution host and gates.
        """
        symbol = symbol.upper()
        rows = await self._request(
            "GET", "/api/v3/klines",
            params={"symbol": symbol, "interval": interval, "limit": max(20, min(int(limit), 1000))},
            base_url=self.market_data_base_url,
        )
        return [
            {
                "timestamp": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            for row in rows
        ]

    async def get_market_universe(self, limit: int = 30) -> list[str]:
        """Return the most liquid active Binance Spot USDT pairs using public data."""
        limit = max(1, min(int(limit), 100))
        exchange_info, tickers = await asyncio.gather(
            self._request(
                "GET", "/api/v3/exchangeInfo",
                params={},
                base_url=self.market_data_base_url,
            ),
            self._request(
                "GET", "/api/v3/ticker/24hr",
                params={},
                base_url=self.market_data_base_url,
            ),
        )
        eligible = {
            str(item.get("symbol", "")).upper()
            for item in exchange_info.get("symbols", [])
            if str(item.get("status", "")).upper() == "TRADING"
            and str(item.get("quoteAsset", "")).upper() == "USDT"
            and bool(item.get("isSpotTradingAllowed", True))
        }
        ranked = []
        for ticker in tickers if isinstance(tickers, list) else []:
            symbol = str(ticker.get("symbol", "")).upper()
            if symbol not in eligible:
                continue
            try:
                quote_volume = float(ticker.get("quoteVolume", 0.0))
            except (TypeError, ValueError):
                continue
            if quote_volume > 0:
                ranked.append((quote_volume, symbol))
        ranked.sort(reverse=True)
        return [symbol for _, symbol in ranked[:limit]]

    async def get_market_tick(self, symbol: str) -> MarketTick | None:
        symbol = symbol.upper()
        if self.account.mode == "PAPER":
            meta = next(
                (o.get("metadata", {}) for o in self._paper_orders.values()
                 if str(o.get("symbol", "")).upper() == symbol),
                {},
            )
            price = float(meta.get("price") or 0)
            if price <= 0:
                return None
            return MarketTick("BINANCE", symbol, price, datetime.now(timezone.utc))
        if not self.api_key:
            return None
        data = await self._request(
            "GET", "/api/v3/ticker/24hr", params={"symbol": symbol}
        )
        return MarketTick(
            "BINANCE",
            symbol,
            float(data["lastPrice"]),
            datetime.now(timezone.utc),
            bid=float(data["bidPrice"]),
            ask=float(data["askPrice"]),
            volume=float(data["volume"]),
        )

    async def get_order_by_client_id(self, symbol: str, client_order_id: str) -> dict[str, Any] | None:
        if self.account.mode == "PAPER":
            return self._paper_orders.get(client_order_id)
        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled for this account mode")
        return await self._request("GET", "/api/v3/order", signed=True, params={"symbol": symbol.upper(), "origClientOrderId": client_order_id})

    async def get_account_trades(self) -> list[dict[str, Any]] | None:
        if self.account.mode == "PAPER":
            return []
        if not self._execution_allowed():
            return None

        # Include symbols from currently open orders so reconciliation does
        # not falsely freeze an account when a new pair was added outside the
        # static allow-list.
        symbols = set(self.reconciliation_symbols)
        for order in await self.get_open_orders():
            symbol = str(order.get("symbol", "")).upper().strip()
            if symbol:
                symbols.add(symbol)

        executions: list[dict[str, Any]] = []
        for symbol in sorted(symbols):
            rows = await self._request(
                "GET", "/api/v3/myTrades", signed=True,
                params={"symbol": symbol, "limit": 1000},
            )
            for row in rows:
                executions.append({
                    "executionId": row.get("id"),
                    "clientOrderId": row.get("clientOrderId"),
                    "brokerOrderId": row.get("orderId"),
                    "symbol": symbol,
                    "side": "BUY" if row.get("isBuyer") else "SELL",
                    "quantity": float(row.get("qty", 0.0)),
                    "price": float(row.get("price", 0.0)),
                    "time": int(row.get("time", 0)),
                })
        return executions

    async def get_protective_order_lists(self) -> list[dict[str, Any]] | None:
        """Return Binance OCO order-lists that are currently active/open."""
        if self.account.mode == "PAPER":
            return []
        if not self._execution_allowed():
            return None
        result = await self._request(
            "GET", "/api/v3/openOrderList", signed=True, params={}
        )
        return result if isinstance(result, list) else []

    async def get_trade_history(self, symbol: str, limit: int = 1000) -> list[dict[str, Any]]:
        if self.account.mode == "PAPER":
            return [
                {"symbol": order.get("symbol", symbol), "side": order.get("side"),
                 "qty": order.get("executedQty", 0), "price": order.get("price", 0),
                 "commission": 0, "commissionAsset": "USDT",
                 "time": int(time.time() * 1000), "orderId": order.get("orderId"),
                 "id": order.get("orderId")}
                for order in self._paper_orders.values()
                if str(order.get("symbol", "")).upper() == symbol.upper()
                and order.get("status") == "FILLED"
            ]
        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled for this account mode")
        return await self._request(
            "GET", "/api/v3/myTrades", signed=True,
            params={"symbol": symbol.upper(), "limit": max(1, min(int(limit), 1000))},
        )

    async def get_open_orders(self, symbol: str | None = None) -> list[dict[str, Any]]:
        if self.account.mode == "PAPER":
            orders = [o for o in self._paper_orders.values()
                      if o.get("status") not in {"FILLED", "CANCELED"}]
            if symbol:
                return [o for o in orders if str(o.get("symbol", "")).upper() == symbol.upper()]
            return orders

        # Binance accepts an omitted symbol and returns all open orders.
        # Recovery must not depend on a hard-coded symbol allow-list: an order
        # on a newly enabled/unknown pair must still be visible before trading
        # resumes. Keep symbol-scoped calls only when the caller explicitly asks
        # for one symbol.
        if symbol:
            return await self._request(
                "GET", "/api/v3/openOrders",
                signed=True,
                params={"symbol": symbol.upper()},
            )

        return await self._request(
            "GET", "/api/v3/openOrders",
            signed=True,
            params={},
        )

    async def place_order(self, symbol: str, side: str, quantity: float,
                          order_type: str = "MARKET", **kwargs: Any):
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        symbol, side, order_type = symbol.upper(), side.upper(), order_type.upper()
        client_id = kwargs.get("client_order_id")

        if self.account.mode == "PAPER":
            meta = kwargs.get("metadata") or {}
            price = float(kwargs.get("price") or kwargs.get("limit_price") or meta.get("price") or 0)
            if price <= 0:
                raise ValueError("PAPER order requires current price")
            base = symbol.removesuffix("USDT")
            if side == "BUY":
                cost = quantity * price
                if cost > self._paper_cash:
                    raise BinanceAPIError("Insufficient PAPER balance")
                self._paper_cash -= cost
                self._paper_positions[base + "USDT"] = self._paper_positions.get(base + "USDT", 0.0) + quantity
            elif side == "SELL":
                held = self._paper_positions.get(base + "USDT", 0.0)
                if quantity > held + 1e-12:
                    raise BinanceAPIError("Insufficient PAPER position")
                self._paper_positions[base + "USDT"] = held - quantity
                self._paper_cash += quantity * price
            else:
                raise ValueError("side must be BUY or SELL")
            oid = client_id or f"PAPER-{int(time.time()*1000)}"
            result = {"status": "FILLED", "broker": "BINANCE", "mode": "PAPER",
                      "account_id": self.account.account_id, "symbol": symbol,
                      "side": side, "executedQty": quantity, "price": price,
                      "clientOrderId": oid, "orderId": oid}
            self._paper_orders[oid] = result
            return result

        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled for this account mode")
        metadata = kwargs.get("metadata") or {}
        reference_price = (
            kwargs.get("price")
            or kwargs.get("limit_price")
            or metadata.get("current_price")
            or metadata.get("expected_fill_price")
        )
        quantity = await self.normalize_order_quantity(
            symbol, quantity, price=reference_price, order_type=order_type
        )
        params = {"symbol": symbol, "side": side, "type": order_type, "quantity": quantity}
        if client_id:
            params["newClientOrderId"] = client_id
        if order_type == "LIMIT":
            if kwargs.get("limit_price") is None:
                raise ValueError("limit_price is required for LIMIT orders")
            params["timeInForce"] = kwargs.get("time_in_force", "GTC")
            params["price"] = await self.normalize_limit_price(
                symbol, float(kwargs["limit_price"]), side
            )
        return await self._request("POST", "/api/v3/order", signed=True, params=params)

    async def place_protective_oco(
        self,
        symbol: str,
        quantity: float,
        *,
        stop_price: float,
        take_profit_price: float,
        client_order_id: str | None = None,
        current_price: float | None = None,
    ) -> dict[str, Any]:
        """Place a SELL OCO protecting an already-held long Spot position.

        The method is deliberately broker-specific: protective exits are
        fail-closed and are never silently simulated in TESTNET/LIVE.
        """
        symbol = symbol.upper()
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if stop_price <= 0 or take_profit_price <= 0:
            raise ValueError("protective prices must be positive")
        if stop_price >= take_profit_price:
            raise ValueError("stop price must be below take-profit price")
        if current_price is not None and not (stop_price < current_price < take_profit_price):
            raise ValueError(
                "protective OCO prices must bracket current market price"
            )

        if self.account.mode == "PAPER":
            oid = client_order_id or f"PAPER-OCO-{int(time.time()*1000)}"
            return {
                "status": "OPEN",
                "broker": "BINANCE",
                "mode": "PAPER",
                "symbol": symbol,
                "side": "SELL",
                "executedQty": 0.0,
                "orderListId": oid,
                "clientOrderId": oid,
            }

        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled for this account mode")

        requested_quantity = Decimal(str(quantity))
        normalized_quantity = await self.normalize_order_quantity(
            symbol, quantity, price=take_profit_price, order_type="OCO"
        )
        quantity_decimal = Decimal(str(normalized_quantity))
        if quantity_decimal <= 0:
            raise ValueError("protective quantity is below broker minimum")
        if quantity_decimal < requested_quantity:
            raise BinanceAPIError(
                "Protective OCO quantity would leave part of the Spot position unprotected"
            )
        quantity = float(quantity_decimal)

        # Binance requires prices aligned to PRICE_FILTER tickSize. Round
        # SELL prices upward so the take-profit is not weakened and the stop
        # is not moved farther away from the current market.
        take_profit_price = await self.normalize_limit_price(
            symbol, take_profit_price, "SELL"
        )
        stop_price = await self.normalize_limit_price(
            symbol, stop_price, "SELL"
        )
        if current_price is not None and not (
            stop_price < current_price < take_profit_price
        ):
            raise BinanceAPIError(
                "tick-size normalization made protective OCO prices invalid"
            )

        # For a long Spot position, use a market-triggered STOP_LOSS leg.
        # This avoids the additional stop-limit fill risk if price gaps through
        # the stop. Binance requires the SELL OCO limit price to be above the
        # last traded price and the stop price below it.
        params: dict[str, Any] = {
            "symbol": symbol,
            "side": "SELL",
            "quantity": quantity,
            "aboveType": "LIMIT_MAKER",
            "abovePrice": take_profit_price,
            "belowType": "STOP_LOSS",
            "belowStopPrice": stop_price,
        }
        if client_order_id:
            params["listClientOrderId"] = client_order_id
        result = await self._request(
            "POST", "/api/v3/orderList/oco", signed=True, params=params
        )
        # Do not treat a syntactically successful HTTP response as protected
        # until Binance confirms that an actual OCO order-list was created.
        order_list_id = result.get("orderListId") if isinstance(result, dict) else None
        contingency = str(result.get("contingencyType") or "").upper() if isinstance(result, dict) else ""
        status = str(result.get("listStatusType") or "").upper() if isinstance(result, dict) else ""
        if order_list_id in (None, "", -1) or (contingency and contingency != "OCO"):
            raise BinanceAPIError("Binance did not confirm protective OCO creation")
        if status and status not in {"EXEC_STARTED", "EXECUTING"}:
            raise BinanceAPIError(f"Binance protective OCO entered unexpected status: {status}")
        return result

    async def cancel_protective_ocos_for_symbol(self, symbol: str) -> list[str]:
        """Cancel this bot's active protective OCOs for a symbol and verify release.

        User-created/manual OCO lists are never canceled automatically. If one
        exists on the same symbol, fail closed so the strategy cannot sell
        against funds that another workflow may own.
        """
        symbol = symbol.upper()
        active = await self.get_protective_order_lists()
        if active is None:
            raise BinanceAPIError("Unable to inspect active Binance OCO order-lists")

        matching = [
            item for item in active
            if str(item.get("symbol", "")).upper() == symbol
        ]
        bot_lists: list[dict[str, Any]] = []
        for item in matching:
            client_id = str(item.get("listClientOrderId") or "")
            if not client_id.startswith("GMAI-OCO-"):
                raise BinanceAPIError(
                    f"Unmanaged OCO order-list is active for {symbol}; refusing automatic SELL"
                )
            bot_lists.append(item)

        canceled: list[str] = []
        for item in bot_lists:
            order_list_id = item.get("orderListId")
            if order_list_id in (None, "", -1):
                raise BinanceAPIError(
                    f"Bot OCO order-list for {symbol} has no broker orderListId"
                )
            await self.cancel_protective_oco(str(order_list_id))
            canceled.append(str(order_list_id))

        remaining = await self.get_protective_order_lists()
        if remaining is None:
            raise BinanceAPIError(
                "Unable to verify Binance OCO cancellation; refusing SELL"
            )
        still_active = [
            item for item in remaining
            if str(item.get("symbol", "")).upper() == symbol
        ]
        if still_active:
            raise BinanceAPIError(
                f"Active OCO order-list remains for {symbol} after cancellation"
            )
        return canceled

    async def cancel_protective_oco(self, order_list_id: str) -> dict[str, Any]:
        """Cancel an active Binance OCO order-list by orderListId."""
        if not order_list_id:
            raise ValueError("order_list_id is required")
        if self.account.mode == "PAPER":
            return {"status": "CANCELED", "orderListId": order_list_id, "mode": "PAPER"}
        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled for this account mode")
        result = await self._request(
            "DELETE",
            "/api/v3/orderList",
            signed=True,
            params={"orderListId": order_list_id},
        )
        status = str(result.get("listStatusType") or "").upper() if isinstance(result, dict) else ""
        # Fail closed: EXEC_STARTED is not proof that the cancellation has
        # completed. Only ALL_DONE confirms the broker order-list is finished.
        if status != "ALL_DONE":
            raise BinanceAPIError(
                f"Binance protective OCO cancellation was not confirmed: {status or 'missing status'}"
            )
        return result

    async def cancel_order(self, symbol: str, order_id: str):
        if self.account.mode == "PAPER":
            order = self._paper_orders.get(order_id)
            if order:
                order["status"] = "CANCELED"
            return {"status": "CANCELED", "broker": "BINANCE", "mode": "PAPER",
                    "symbol": symbol, "order_id": order_id}
        if not self._execution_allowed():
            raise BinanceAPIError("Execution is disabled")
        return await self._request("DELETE", "/api/v3/order", signed=True,
                                   params={"symbol": symbol.upper(), "orderId": order_id})
