# 21. System Monitoring & Incident Management

## Purpose

Define monitoring, alerting and incident response for the Golden Mind AI API, worker, broker adapters and Android companion.

## Service components

- FastAPI API and authenticated control endpoints.
- One configured Binance Spot runtime in the current release.
- Optional strategy worker running inside the same process/runtime.
- Market-data and broker execution WebSocket connections.
- SQLite local persistence or PostgreSQL identity/tenant persistence.
- Android client and device-local PAPER engine.
- Docker host, reverse proxy and TLS termination.

## Health signals

Monitor at minimum:
- API health and process restart count;
- worker enabled/running state and last successful cycle;
- broker connection state, last message age and reconnect count;
- account reconciliation state and time since last confirmed snapshot;
- pending/unknown order count and order lifecycle transitions;
- market-data freshness, spread and symbol availability;
- kill-switch and circuit-breaker state;
- database availability, connection errors, disk use and backup age;
- login failures, user/tenant disable events and Super Admin audit events.

The /health endpoint is an operational signal, not proof that trading is safe. Execution requires confirmed broker state and all risk gates.

## Alert rules

- **Immediate critical:** LIVE execution unexpectedly enabled; unrecognized order; tenant/account ownership mismatch; credentials exposed; kill switch fails.
- **Immediate high:** broker state unconfirmed; order status UNKNOWN; recovery cannot reconcile; repeated broker rejection; database unavailable for identity checks.
- **Warning:** stale market data, WebSocket reconnect loop, worker not active when expected, database backup overdue.
- **Informational:** successful deployment, user/tenant creation, password reset, tenant disable.

## Incident response runbook

1. Stop the affected strategy and activate the global/account kill switch.
2. Preserve logs, audit events, deployment SHA, order IDs and timestamps.
3. Mark the account unconfirmed if broker truth cannot be established.
4. Reconcile open orders, fills, positions and balances directly against the broker.
5. Do not retry an order with a new client ID until the original order state is known.
6. Rotate compromised API credentials and JWT/database secrets through the secret manager.
7. Disable affected users or tenants; role-bearing tokens are invalidated by identity/token-version checks.
8. Restore service only after root cause, account state and risk limits are verified.
9. Record the incident, impact, timeline, corrective action and follow-up owner.

## Deployment rules

- Run exactly one trading runtime per configured broker account in this release. Do not scale the worker horizontally.
- Keep the API port private behind a TLS reverse proxy for remote access.
- Use Docker restart policy on an always-on host; a powered-off host cannot run the worker.
- Vercel/serverless is not an always-on trading-worker host.
- Keep PAPER defaults and LIVE flags false.
- Binance HTTP 451 is a provider/location restriction. Do not bypass it.

## Current implementation status

Implemented: /health, kill switch, circuit breaker, broker reconciliation/recovery loops, order journal, Docker healthcheck, CI, Windows build, Android build and audit events.

Remaining: centralized metrics/alerts, log aggregation, backup/restore drills, uptime monitoring, secrets rotation automation, on-call notifications and multi-instance-safe worker leasing.
