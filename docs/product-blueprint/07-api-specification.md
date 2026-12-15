# 07 — API Specification
## Conventions
Base path /api/v1; JSON; UTC ISO-8601; UUID IDs; pagination cursor; request correlation ID. Errors use {code, message, request_id, details?}; details never contain secrets. Mutating endpoints require idempotency key where duplicate action is harmful.

## Planned routes
- POST /auth/invitations/redeem; POST /auth/login; POST /auth/refresh; POST /auth/logout
- GET /me; GET /tenant; GET /tenant/members; POST /tenant/invitations
- GET/POST /broker-accounts; POST /broker-accounts/{id}/verify; DELETE /broker-accounts/{id}
- GET/POST /strategies; GET/POST /bots; POST /bots/{id}/start|stop
- GET /markets/{symbol}; GET /portfolio; GET /orders; GET /risk/snapshot
- POST /orders (guarded PAPER/TESTNET only); POST /emergency-stop
- WS /events (tenant-bound handshake and topic authorization)
- Platform-only /platform/tenants, /platform/invitations, /platform/health.

## Safety semantics
Start bot returns 202 with operation_id only after policy validation and durable command write. It does not imply trading started. Order API validates broker mode, market-data freshness, account reconciliation, limits, kill switch and idempotency. LIVE endpoints are absent/disabled in V1.

## Status codes
401 unauthenticated; 403 unauthorized; 404 absent or inaccessible resource (avoid enumeration); 409 state conflict/idempotency conflict; 422 validation; 429 rate limited; 503 dependency unavailable. Health endpoint separates liveness and readiness.

## Contract rules
Never accept client-supplied tenant_id for tenant-owned writes. Never return API secret or ciphertext. Broker state and worker state must include source timestamp and confidence/confirmed flag. WebSocket events are versioned and tenant-scoped. OpenAPI contract tests required.