# GOLDEN MIND AI

Safety-first algorithmic trading foundation.

## Current status

**PAPER / TESTNET / DEMO foundation. LIVE execution remains disabled by default.**

The production application entrypoint is `app.main:app`, which imports the unified authenticated API from `app.api`.

### Documentation

The final six documents in the 25-document plan are indexed in [docs/INDEX.md](docs/INDEX.md), covering business operations, incident management, AI analytics, acceptance criteria, web screens and Android screens.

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
- Max daily loss: 1.5%
- Max total exposure: 50%
- Max consecutive losses: 4
- Max open positions: 3
- Allowed Spot pairs: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT
- Scalping ceiling: 100 trades/hour (a ceiling, never a quota)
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


### Docker (local, PAPER-only default)

1. Copy `.env.example` to `.env`.
2. Set `GMAI_JWT_SECRET` to a random value of at least 32 bytes.
3. Set a unique `GMAI_ADMIN_USERNAME` and strong `GMAI_ADMIN_PASSWORD`.
4. Run `docker compose up --build -d`.
5. Open `http://127.0.0.1:8000/health`.

Docker Compose binds the API to localhost only and persists the SQLite data directory in a named volume. Do not publish port 8000 to the public internet. The included Compose service is a local API/runtime foundation; it is not an always-on remote trading deployment. Turning off the host machine stops it.

### Always-on server runtime (phone may be offline)

The API and trading worker share one process and one in-memory runtime in this release. Keep that host online with Docker's restart policy; turning off the VPS/host stops the worker. Do not run a second copy of the worker against the same broker account.

Safe defaults are PAPER mode, worker disabled, scalping disabled, and LIVE authorization forced off. The current automated strategy runner only starts for Binance Spot TESTNET/LIVE; LIVE remains unavailable under the committed Compose configuration. Before testing the worker, the server must be in a region where Binance Spot Testnet is officially reachable and its account state can be reconciled. A provider HTTP 451 means the endpoint is unavailable from that region; do not bypass it.

To prepare a dedicated always-on host:
1. Install Docker Engine and Docker Compose on a VPS/always-on host.
2. Copy `.env.example` to `.env`; set a strong unique admin password and random JWT secret.
3. Keep `TRADING_MODE=PAPER`, `RUN_TRADING_WORKER=false`, and `SCALPING_ENABLED=false` until Testnet access and deployment security have been verified.
4. Keep port 8000 bound to loopback. For phone access, configure a domain and TLS reverse proxy; never expose the raw API port to the public internet.
5. Only after verified Testnet connectivity, set `TRADING_MODE=TESTNET`, `RUN_TRADING_WORKER=true`, and `SCALPING_ENABLED=true`, provide Testnet-only API credentials, restart the single service, and explicitly start the bot from an authenticated Super Admin session.
6. Verify `/health`, account reconciliation, kill switch and trade journal before any PAPER/TESTNET run.

This repository does not provision a VPS, configure DNS/TLS, or deploy itself. Those steps require the user's hosting account, server address and domain. Vercel/serverless hosting is not a supported always-on trading-worker host.

### Android device PIN

After the first successful server login, Android asks the user to create a five-digit device-local quick-unlock PIN. The PIN verifier is an HMAC protected by a non-exportable Android Keystore key; five failed attempts trigger a temporary lockout. Trivial sequences are rejected. The PIN is not sent to the API and cannot replace the server username/password. If the PIN is forgotten, the user must re-authenticate with the full server password and set a new PIN.

### Platform user administration

The environment-configured bootstrap identity is the platform `super_admin`. Open `/admin` for the browser-based Super Admin console. It can manage tenants and users using:
- `GET /admin/tenants`
- `POST /admin/tenants` with `tenant_id` and `name`
- `POST /admin/tenants/{tenant_id}/disable` (disables every user in that tenant)
- `GET /admin/users`
- `POST /admin/users` with `username`, a 12+ character password, `role` (`tenant_admin`, `trader`, or `viewer`) and `tenant_id`
- `POST /admin/users/{username}/disable`
- `POST /admin/users/{username}/password` with a new 12+ character password
- `GET /admin/audit` for recent user-administration events

Tenant admins do not receive the global `admin` or `super_admin` scopes. Local development uses SQLite by default. Hosted deployments, including Vercel, use PostgreSQL automatically when `DATABASE_URL` is configured; user administration returns HTTP 503 on Vercel if no persistent PostgreSQL URL is set. Disabling a user, disabling their tenant, resetting their password, or changing their role invalidates role-bearing JWTs on the next request.

A first owner-scoped broker credential vault is now available. Its account state is `stored`, not `connected`: credentials are encrypted and saved, but no broker session or permission check has been performed.
- `POST /my/broker-accounts` stores a user's own Binance or IBKR credentials.
- `GET /my/broker-accounts` returns only that authenticated user's account metadata; secrets are never returned.
GET /my/broker-accounts/audit — current authenticated user's account lifecycle events (metadata only; credentials are never returned). Account storage and local revocation write audit events atomically with the account change; events are tenant- and owner-scoped.\n- `DELETE /my/broker-accounts/{account_ref}` marks only the owner's local account record as `revoked_locally`. It does not revoke the API key at Binance/IBKR; delete or disable that key in the broker's own security settings as well.
- Internal credential retrieval additionally requires an active user, an active tenant, and a matching tenant-scoped `tenant_admin` or `trader` identity; disabled users/tenants cannot load secrets. Credentials are encrypted with Fernet using `GMAI_SECRET_KEY`; generate it with `python -c "from app.secret_vault import generate_secret_key; print(generate_secret_key())"`. Keep it stable and backed up securely. If it is lost, stored credentials cannot be decrypted.
- Only `PAPER`, `TESTNET`, and `DEMO` modes are accepted. `LIVE` is rejected.

The order-routing foundation supports explicit tenant ownership bindings: an account registered with both `tenant_id` and `owner_username` can only accept orders routed with that exact principal. The router checks ownership before market-data/risk work and the account manager checks it again immediately before broker submission. Legacy platform-owned accounts remain admin-controlled. Stored tenant accounts are mirrored into an owner-scoped lifecycle registry as disabled metadata records; they are not registered with a broker adapter or order router.

This is credential storage and ownership isolation only. These stored accounts are not yet connected to independent broker runtimes or order routing, and API key permissions are not remotely verified. Use Binance Spot Testnet keys for testing, grant only the minimum required Spot permissions, and never grant withdrawal permission. Do not onboard external customers or allow tenant users to trade yet.

### Multi-user and remote-server readiness

The current account runtime is still single-account. Global account and trading endpoints are temporarily restricted to the admin role until tenant ownership and cross-account isolation are implemented. This is a fail-closed safety measure. The initial Super Admin user-management endpoints exist, but this is not yet a multi-tenant trading product. Do not onboard external users or deploy real-money trading yet.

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

### Tenant runtime lifecycle foundation

`app.tenant_runtime.TenantRuntimeRegistry` adds an isolated lifecycle record per stored broker account. Registration starts in `disabled`; each status read, start, stop, and revoke operation is owner- and tenant-checked. Revocation stops an attached runtime before marking the account revoked, and revoked accounts cannot restart. The registry accepts only Binance/IBKR in PAPER/TESTNET/DEMO modes and never stores or returns credentials.

The registry is now reconciled with owner-scoped `BrokerAccountStore` metadata through the authenticated `GET /my/broker-accounts/runtime-status` endpoint; create and local-revoke operations also mirror lifecycle metadata. It is still not connected to broker adapters, independent per-account portfolio/order-routing services, or the trading worker. Without a trusted server-side runtime factory, start fails closed. No tenant trading is enabled by this foundation; do not interpret a registered runtime slot as a connected broker account.



Each broker account now receives a separately persisted TenantRiskConfig in the SQLite/PostgreSQL broker-account store, created atomically with account metadata and scoped by account_ref, tenant_id, and owner_username. Authenticated owners can read `GET /my/broker-accounts/{account_ref}/risk` and update `PUT /my/broker-accounts/{account_ref}/risk`; profiles are hydrated into the in-memory runtime registry during owner-scoped reconciliation. `AccountManager.register(..., risk_config=...)` can attach a validated profile to one managed account, and `OrderRouter` installs only that selected account's profile into `RiskEngine` after tenant ownership is checked. RiskEngine enforces the account profile's daily-loss, per-trade risk, max-position, total-exposure, open-position, consecutive-loss, and accepted-trades-per-hour limits, while retaining any stricter global limits. The risk engine's hourly counter is in-memory and counts broker-accepted orders; it resets on process restart. Hard ceilings remain risk per trade 0.25%, maximum position 25%, daily loss 1.5%, total exposure 50%, up to 3 open positions, 4 consecutive losses, and 100 trades/hour. Important integration gap: broker accounts stored through the user API are still not converted into live `ManagedAccount` adapters; the tenant runtime factory is unset, no tenant trading start route is enabled, and persisted profiles are not yet automatically passed into the production order router. This is risk enforcement groundwork for explicitly registered managed accounts, not production multi-tenant trading. Do not enable live trading or interpret these profiles as active broker-side controls.
