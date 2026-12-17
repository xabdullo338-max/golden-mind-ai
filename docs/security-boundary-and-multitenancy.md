# Security Boundary and Multi-User Readiness

## Current enforced boundary

The current runtime is still a single configured Binance account. Until durable per-user account ownership and tenant isolation exist:

- Global account inventory, balances, portfolio, risk, market, strategy, order history and bot status endpoints require the `admin` scope.
- Order submission requires the `admin` scope.
- Order submission is pinned to `BINANCE_ACCOUNT_ID`; a client cannot select another account through `metadata.account_id`.
- The authenticated WebSocket event stream requires the `admin` scope.
- The public health endpoint exposes operational status only and must not expose credentials, balances, order details or user data.

These are temporary fail-closed controls. They deliberately prevent trader/viewer accounts from seeing or controlling a shared global account. They are not a substitute for multi-tenant support.

## Required before multi-user production

1. Replace the process-global account registry with durable account records.
2. Add tenant IDs and owner IDs to users, broker accounts, orders, fills, positions, journal entries and API credentials.
3. Enforce account ownership in every read, write, websocket subscription and background task.
4. Store broker credentials encrypted with a managed key; never return secrets from APIs.
5. Add Super Admin as a separate platform role. A tenant admin must not become a platform Super Admin.
6. Add audited user invitation, disable, revoke-session and account-assignment workflows.
7. Add automated cross-tenant negative tests for every endpoint and websocket event.
8. Move durable state to PostgreSQL before horizontal scaling; SQLite is only suitable for the current single-process/local phase.

## Release gate

Do not deploy a multi-user or real-money service until all items above pass automated tests and a security review. Binance Spot TESTNET access must also be verified from the actual deployment region. HTTP 451 is a provider/location restriction and must not be bypassed.

LIVE trading remains disabled. No Futures, Margin, leverage, borrowing, withdrawals or Martingale behavior is permitted.
