# PostgreSQL multi-tenant foundation

This directory contains the first relational schema draft for tenant isolation.

## Included
- Global user identities and tenant memberships with explicit roles.
- Hashed, expiring, single-redemption invitation tokens.
- Tenant-owned Binance Spot credential records (ciphertext + non-reversible fingerprint only).
- Tenant-owned strategy and bot records.
- Tenant audit events.
- PostgreSQL Row Level Security (RLS) on tenant-owned tables, with a transaction-local tenant context.

## Important: schema is not a production feature by itself
The current FastAPI runtime still uses the legacy SQLite user store and process-global broker/account managers. The SQL migration is groundwork only. Do not connect the web client to tenant data or grant trader/viewer access to global trading endpoints until all of the following are implemented and tested:

1. PostgreSQL connection pooling and versioned migrations.
2. Authentication that resolves a user's active membership and adds `tenant_id`, `membership_role`, and `user_id` to the signed token.
3. A request/transaction dependency that sets `app.tenant_id` using transaction-local `SET LOCAL` (never a persistent session setting).
4. Platform-admin authorization separated from tenant-admin authorization.
5. Tenant-scoped repositories for every broker account, strategy, bot, order, position, portfolio, risk snapshot, and audit record.
6. Credential encryption/decryption only in the server-side broker adapter boundary; ciphertext and raw secrets must never appear in API responses, logs, traces, or events.
7. Invitation redemption in one database transaction with token-hash comparison, expiry check, and atomic one-time redemption.
8. Cross-tenant negative tests for every read and write endpoint, including WebSocket subscriptions and background workers.
9. RLS tests using the actual non-owner application DB role. Table owners and superusers can bypass RLS unless role configuration is correct.

## Current implementation status (2026-12-15)

The repository now contains standalone building blocks, but they are not yet an end-to-end authentication feature:

- `app/tenant_db.py`: asyncpg pool wrapper and transaction-local RLS context; not yet initialized by the FastAPI lifespan.
- `app/tenant_auth.py`: tenant-bound JWT issue/decode helpers; not yet connected to HTTP request dependencies.
- `app/tenant_login.py`: standalone PostgreSQL-backed membership authentication service. It verifies an active user, active membership, active tenant, and password before issuing a tenant-bound token. It is not yet exposed through an HTTP route or wired into FastAPI lifespan.
- `app/invitations.py`: hashed, expiring, one-time invitation service with transactional redemption; not yet exposed through HTTP endpoints.
- `tests/test_tenant_db.py`, `tests/test_tenant_auth.py`, `tests/test_tenant_login.py`, and `tests/test_invitations.py`: unit-level validation only. They do not prove behavior against a real PostgreSQL server or the production application role.
- The latest invitation-service and invitation-test GitHub Actions runs completed successfully, but this is not a database integration test.

**Security boundary:** `InvitationService.create()` accepts an `actor_role` argument and therefore must only be called by a future API layer that derives the role from a verified principal and revalidates active membership in PostgreSQL. Never accept the actor role or tenant ID as trusted client input. The redemption bootstrap uses a platform-admin RLS context to locate a token by its digest; keep that operation narrow and do not reuse it as a general tenant-data access path.

No tenant registration/login HTTP routes or tenant-owned trading endpoints are enabled yet. The standalone tenant login service is not a substitute for an HTTP integration, FastAPI lifespan wiring, or real PostgreSQL/RLS integration tests. The legacy `/token` endpoint and process-global trading runtime remain separate. Do not represent invitation codes as usable by end users until the HTTP integration and PostgreSQL migration are deployed and tested.

## Applying the draft
Do not apply automatically. Review against the deployed PostgreSQL version and migration tooling first. The application role must not be a superuser, table owner, or have `BYPASSRLS`. Set tenant context within each transaction and clear it automatically at transaction end.

LIVE mode remains disabled. Only PAPER/TESTNET should be used during implementation and verification.

## HTTP login integration update (2026-12-16)

- `DATABASE_URL` is now an optional FastAPI setting. When configured, the app opens the async PostgreSQL pool during lifespan startup and closes it during normal shutdown. A configured but unreachable database causes startup to fail rather than silently falling back to legacy authentication.
- `POST /tenant/token` accepts JSON `{username, password, tenant_id}` and delegates to the PostgreSQL membership authentication service. It returns a tenant-bound token and minimal identity/scopes; it never returns password hashes or broker secrets. When the database is absent/unavailable it returns HTTP 503; invalid credentials/membership return a generic HTTP 401.
- HTTP boundary tests cover missing database, successful token response shape, and generic credential failure. These tests use a fake database/authenticator and do not replace PostgreSQL integration/RLS tests.
- Tenant access tokens are still not accepted by legacy global trading routes. No tenant-owned trading routes have been enabled. The next gate is per-request membership revalidation + RLS context dependency, followed by real PostgreSQL tests using a non-owner, non-superuser role.

- `app/tenant_dependencies.py` adds a per-request tenant bearer dependency. It validates the signed tenant token, rechecks user/membership/tenant active status and current role in PostgreSQL, derives scopes from the database role (not stale token claims), and keeps the RLS transaction open for the request. Tenant SQL handlers must use `request.state.tenant_connection`; do not acquire an unscoped pool connection for tenant-owned data.
- `tests/test_tenant_dependencies.py` covers active-role refresh, revoked membership rejection, missing bearer rejection and transaction lifetime using fakes. These are unit tests, not proof of PostgreSQL RLS enforcement.
- `TenantDatabase.tenant_transaction()` now translates PostgreSQL connection-loss/pool-acquire failures into `TenantDatabaseUnavailable`, so login and tenant dependencies can fail closed with HTTP 503 instead of leaking infrastructure exceptions as generic server errors. A unit test covers the connection-loss mapping.
- FastAPI lifespan cleanup now closes the tenant pool in a nested `finally`, even if trading-runtime shutdown raises. Authentication route unit tests no longer start the broker/trading lifespan accidentally.
