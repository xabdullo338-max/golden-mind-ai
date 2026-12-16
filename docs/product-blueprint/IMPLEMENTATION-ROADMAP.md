# Golden Mind AI — Implementation Roadmap
## Phase 0 — Baseline and design
- [x] Consolidate the 25 product documents.
- [x] Define Premium Gold design tokens and dashboard concept.
- [x] Lock V1 broker and safety boundaries.
- [ ] Review every document against code and update discrepancy register.

## Phase 1 — Secure platform foundation
- [x] Wire optional PostgreSQL connection pooling into FastAPI lifespan; configured DB startup fails closed when connection fails.
- [x] Add `/tenant/token` JSON login endpoint backed by active PostgreSQL membership checks; return 503 when PostgreSQL is not configured.
- [x] Add per-request tenant principal dependency that revalidates active membership/role and holds a transaction-local RLS context for the request lifetime.
- [ ] Wire this dependency into tenant-owned API routes only after tenant repositories and ownership tests exist; keep legacy global routes separate.
- [ ] Complete migration runner and apply schema in staging with non-owner app role.
- [ ] Implement invite redemption and platform-admin authentication separately.
- [ ] Add API integration tests for invitation replay, expiry, membership suspension and tenant isolation.
- [x] Keep legacy global endpoints restricted.

## Phase 2 — Tenant domain services
- [ ] Tenant-scoped repositories for broker accounts, strategies, bots, orders, fills, portfolio and risk.
- [ ] Credential envelope encryption and rotation; no secret readback.
- [ ] Tenant-scoped WebSocket/event delivery.
- [ ] Worker leases, outbox and tenant-safe job scheduling.
- [ ] Per-tenant emergency stop and audited operations.
- [ ] Complete broker-account TESTNET verification lifecycle, disable/revoke and credential-rotation APIs with auth/scope/ownership tests.
- [ ] Build the Super Admin authorization model and audited platform-control service contracts (no provider credentials exposed).

## Phase 3 — PAPER and TESTNET
- [ ] Paper broker simulator with realistic fees, spread, partial fills and latency.
- [ ] Binance Spot TESTNET adapter conformance and smoke tests where network access is available.
- [ ] Reconciliation, restart recovery, idempotency and circuit-breaker drills.
- [ ] Backtest and walk-forward evaluation; forward PAPER observation.

## Phase 4 — Local/Server runtime and client control centers
- [ ] Shared Trading Engine contract with Local Mode for device-dependent PAPER/TESTNET trials and Server Mode for always-on worker execution.
- [ ] Local worker lifecycle, reconnect, device/app shutdown handling, explicit device-dependent status and safe resume.
- [ ] Server worker fleet, leases, heartbeat, graceful drain/restart, health and recovery.
- [ ] Safe bot handover between Local and Server Mode; prevent duplicate executors and reconcile open orders/positions before resume.
- [ ] Super Admin Infrastructure Control Center: runtime mode availability/defaults, deployment target/provider status, worker controls, maintenance, capacity, alerts, emergency stop and audit.
- [ ] User-facing Web/Android controls show only allowed runtime modes and backend-authoritative worker status; ordinary users cannot alter global infrastructure.
- [ ] Tenant-aware login/onboarding, workspace and role-based navigation; complete overview, markets, strategy, bot, account, orders, portfolio, risk, team and alerts screens.
- [ ] Uzbek/Russian/English localization and accessibility QA.

## Phase 5 — Operations and pilot
- [ ] Provision and verify an always-on host only after explicit deployment approval; API + worker + PostgreSQL, backups, restore drill, monitoring and on-call runbooks.
- [ ] Signed APK, release manifest/network review, dependency audit and staging acceptance.
- [ ] Invite-only Local PAPER pilot, then Server PAPER pilot, then Binance TESTNET pilot.
- [ ] Collect evidence and review incidents before considering expansion.

## Phase 6 — Future expansion
- [ ] Billing only after cost model and support readiness.
- [ ] IBKR and additional brokers after adapter certification and legal review.
- [ ] LIVE only after separate security, compliance, risk, recovery and operational approval; never enabled automatically.

## Definition of done
A phase is complete only with code, automated tests, environment evidence, documentation and an explicit review. A green CI badge alone is not proof of live connectivity, tenant isolation in PostgreSQL or production readiness. Super Admin UI controls are not considered operational until their backend authorization, audit trail, provider integration and failure-safe behavior are tested.
