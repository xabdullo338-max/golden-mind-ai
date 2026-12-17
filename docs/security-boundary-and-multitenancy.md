# Security Boundary and Multi-User Readiness

## Implemented identity controls

- The environment-configured bootstrap identity is a distinct platform `super_admin`.
- Super Admin can create/list/disable tenants, create tenant users with roles `tenant_admin`, `trader`, or `viewer`, list users, disable users, reset tenant-user passwords, and inspect recent admin audit events. Disabling a tenant disables all of its users and invalidates their existing tokens.
- User records carry a `tenant_id`; password hashes use the configured Argon2-backed password hasher.
- User creation and disable actions are written to a local audit table.
- Tokens issued by the current login flow carry role, tenant and token-version claims; HTTP and WebSocket authorization re-check the active identity so disabling a user or tenant, resetting a password, or changing a role invalidates existing tokens.
- Tenant admins do not receive the global `admin` or `super_admin` scopes.
- A tenant user cannot create users or disable a platform Super Admin.
- Local development defaults to SQLite. Hosted deployments select PostgreSQL through `DATABASE_URL`; Vercel refuses user administration with HTTP 503 when no durable PostgreSQL URL is configured.

## Current trading boundary

The runtime still has one process-global configured Binance account. Until tenant account ownership and isolation are implemented:

- Global account inventory, balances, portfolio, risk, market, strategy, order history and bot status endpoints require the platform `admin` scope.
- Order submission requires the platform `admin` scope.
- Order submission is pinned to `BINANCE_ACCOUNT_ID`; a client cannot select another account through `metadata.account_id`.
- The authenticated WebSocket event stream requires the platform `admin` scope.
- Tenant admins, traders and viewers cannot access the global trading account or submit orders.

These are fail-closed controls. They intentionally prevent tenant users from seeing or controlling the shared account. They are not a substitute for multi-tenant trading support.

## Remaining release blockers before external multi-user onboarding

1. Configure and operate a managed PostgreSQL database for every hosted environment, with backups, TLS, restricted network access and a formal migration/versioning process. The PostgreSQL user/tenant store and CI integration tests are implemented; local SQLite remains for desktop development.
2. Add tenant IDs and owner IDs to broker accounts, orders, fills, positions, journal entries, risk state and API credentials.
3. Enforce account ownership in every read, write, websocket subscription and background task.
4. Implement a per-tenant broker-account registry and encrypted credential vault backed by a managed key service. Never store plaintext API secrets or return them from APIs.
5. Add tenant-scoped user invitation, password reset, session revocation, account assignment and auditable admin workflows.
6. Add automated cross-tenant negative tests for every endpoint and websocket event.
7. Separate platform control-plane administration from tenant runtime execution and isolate each tenant's strategy/risk state.
8. Add login throttling, password reset, secure device sessions and review CSRF/CORS and deployment TLS before public exposure.
9. The Android client now uses a five-digit device-local quick-unlock PIN after strong username/password authentication. The PIN is HMAC-verified with an Android Keystore key, locks temporarily after repeated failures, rejects common sequences, and supports password re-authentication recovery. It is not a server credential; do not use it for public authentication.

## Server runtime

The API and worker are designed to share one process/runtime. Keep exactly one instance per configured broker account. Docker restart policy can restart a crashed process, but it cannot keep a powered-off host online. Vercel/serverless is not an always-on worker host. Remote phone access requires a domain, TLS reverse proxy, secure device/session handling and server-side authorization.

## Exchange and financial safety gates

- Binance Spot only. No Futures, Margin, leverage, borrowing, withdrawals or Martingale.
- LIVE remains disabled in the committed Docker Compose configuration.
- Binance Spot TESTNET must be reachable from the actual server region and broker state must reconcile before any bot start.
- HTTP 451 is a provider/location restriction. Do not bypass it.
- Do not onboard external tenants or enable real-money trading until all release blockers pass security review and end-to-end tests.
