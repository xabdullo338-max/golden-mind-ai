# 03 — System Architecture & Infrastructure
## Chosen architecture
A modular FastAPI application serves authenticated REST/WebSocket requests. PostgreSQL is the durable source of truth. A dedicated worker process consumes tenant-scoped bot jobs and owns broker execution. Redis is optional for distributed queues, rate limits and ephemeral pub/sub; it is not the source of truth. Web and Android clients never execute unattended production trading logic.

```mermaid
flowchart TB
  WEB[Web Console] --> API[FastAPI API]
  AND[Android App] --> API
  API --> PG[(PostgreSQL + RLS)]
  API --> CACHE[(Redis optional)]
  API --> Q[Durable job/outbox]
  Q --> WORKER[Trading Worker]
  WORKER --> PG
  WORKER --> BINANCE[Binance Spot API]
  WORKER --> MD[Market Data Streams]
  API --> OBS[Logs / Metrics / Alerts]
  WORKER --> OBS
```

## Deployment units
- Web static frontend behind HTTPS/CDN.
- API container with health/readiness endpoints and bounded connection pool.
- Worker container with explicit singleton/lease ownership per bot; never run in serverless request instances.
- PostgreSQL managed service with automated backups, PITR where available, TLS and restricted app role.
- Redis only when multi-instance coordination requires it.
- Secret encryption key in deployment secret manager, not database or repository.

## Runtime boundaries
API authenticates, authorizes, validates commands and persists intents. Worker leases a bot, loads tenant context in a transaction, decrypts credentials only in adapter boundary, checks account state and risk, submits orders, then reconciles. Worker heartbeat is persisted. All tenant DB work uses transaction-local RLS settings.

## Reliability choices
At-least-once job delivery plus idempotent order intents; lease expiry and fencing tokens prevent stale workers; bounded exponential retry with jitter; circuit breakers; startup reconciliation before new orders; safe shutdown drains/cancels tasks. On uncertainty, freeze new entries.

## Environments
Local development → CI ephemeral tests → staging PAPER → Binance TESTNET → production PAPER. LIVE is a separate release gate, disabled by default and not part of current authorization.

## Infrastructure decision
Do not rely on a phone being online. Do not describe free serverless hosting as 24/7. Select an always-on worker host with persistent networking and health checks when production deployment is approved.