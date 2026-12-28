# GOLDEN MIND AI

Safety-first algorithmic trading foundation.

## Current status

**PAPER / TESTNET / DEMO foundation. LIVE execution remains disabled by default.**

The production application entrypoint is `app.main:app`, which imports the unified authenticated API from `app.api`.

### Architecture
- FastAPI authenticated API
- Multi-account broker abstraction
- Account-scoped order routing
- Kill switch and execution gate
- Broker-state reconciliation and reconnect recovery
- Durable account/broker-scoped order journal
- Binance WebSocket execution-event bridge
- Read-only Global Market Intelligence endpoint (`/market-intelligence`) with 1h trend, 24h return, volatility and volume context
- Market-data freshness guard
- Scalping signal engine with trade-rate ceiling
- Risk engine with per-trade and daily-loss limits
- Paper broker foundation
- Fee/slippage-aware historical backtesting engine with next-bar fills and conservative stop/target simulation\n- Automated tests

### Risk defaults
- Initial paper balance: $300
- Max risk per trade: 0.25%
- Max daily loss: 3%
- Max open positions: 3
- Live trading: disabled

### Historical backtesting\n\n`app.backtesting.run_backtest` evaluates a strategy against OHLCV candles without placing orders. Signals are generated from completed prior candles and filled on the next candle open. The simulator includes configurable fees and slippage, risk-based position sizing, notional caps, stop-loss/take-profit handling, conservative stop-first behavior when both barriers are touched in one candle, and return/drawdown/win-rate/profit-factor metrics. This is a research tool, not evidence of future profitability.\n\n## Market intelligence

Authenticated read-only endpoint: `GET /market-intelligence`.

It discovers the top liquid active Binance Spot USDT pairs from public exchange metadata and 24-hour quote volume (up to 30 by default), then evaluates them using 1-hour candles and returns
24-hour return, SMA20/SMA50 trend, realized volatility, relative volume, 24-hour
high/low, and a conservative context label (`WATCH_BUY`, `WATCH_SELL`, `WAIT`,
or `BLOCK`). PAPER mode reads public mainnet market data independently from the configured execution host; no API key is required for this read-only feed. The module never submits orders. Macro/news data is explicitly
reported as `NOT_CONNECTED` until a verified provider is configured.

### Local run
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Run tests:
```bash
pytest -q
```

### Safety model

New order execution is blocked when:
- the account is disabled;
- the global kill switch is active;
- broker state has not been reconciled;
- the daily-loss gate fails;
- a duplicate client order ID is detected.

After a broker WebSocket disconnect, the account is marked unconfirmed. Reconciliation must succeed before execution can resume.

### Broker roadmap
1. Validate strategy with historical backtests.
2. Run paper trading for a meaningful sample.
3. Complete Binance TESTNET end-to-end verification.
4. Validate IBKR DEMO using the official current API.
5. Keep LIVE execution behind an explicit, authenticated safety mechanism.
6. Start with a small allocation only after validation.

**Never commit API keys, broker credentials, or secrets.**

## Product and design documentation

The complete 25-document product, architecture, security, trading, operations and UI design specification is available in the [25-document master pack](docs/GOLDEN_MIND_AI_25_DOCUMENTS.md) and the [individual document index](docs/product-pack/README.md). It includes the full Web screen inventory and Android screen inventory, shared design tokens, acceptance criteria and release-state caveats.
