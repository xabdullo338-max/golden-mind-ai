# Golden Mind AI — API Specification

Version 1.0 · 28 December 2026

# 06 — API Specification
Base path /api/v1; JSON; UTC ISO-8601; decimal money strings; cursor pagination; correlation IDs; stable error codes.

Identity: POST /auth/login, /auth/refresh, /auth/logout; GET /me. Tenants: POST/GET /tenants; POST /tenants/{id}/invitations; POST /invitations/accept. Brokers: POST/GET /broker-connections; POST /broker-connections/{id}/test; GET /accounts and /accounts/{id}/balances.

Trading: GET /market-intelligence, /strategies, /orders, /positions, /risk/snapshot; POST /sessions, /sessions/{id}/pause, /stop, /emergency-freeze. Research: POST /backtests; GET /backtests/{id}; GET /reports/performance and /audit-events.

All mutations require auth, ownership, permission, environment validation and audit. Order calls require idempotency key and risk-gate validation. Secrets are write-only and never returned.
