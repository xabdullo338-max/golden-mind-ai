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
- Add migration runner and apply schema in staging with non-owner app role.
- Implement tenant login, invite redemption and platform-admin authentication separately.
- Add request dependencies that revalidate active membership and establish TenantContext.
- Add API integration tests for invitation replay, expiry, membership suspension and tenant isolation.
- Keep legacy global endpoints restricted.

## Phase 2 — Tenant domain services
- Tenant-scoped repositories for broker accounts, strategies, bots, orders, fills, portfolio and risk.
- Credential envelope encryption and rotation; no secret readback.
- Tenant-scoped WebSocket/event delivery.
- Worker leases, outbox and tenant-safe job scheduling.
- Per-tenant emergency stop and audited operations.

## Phase 3 — PAPER and TESTNET
- Paper broker simulator with realistic fees, spread, partial fills and latency.
- Binance Spot TESTNET adapter conformance and smoke tests where network access is available.
- Reconciliation, restart recovery, idempotency and circuit-breaker drills.
- Backtest and walk-forward evaluation; forward PAPER observation.

## Phase 4 — Web and Android client completion
- Tenant-aware login/onboarding, workspace and role-based navigation.
- Complete overview, markets, strategy, bot, account, orders, portfolio, risk, team and alerts screens.
- Remove stale claims and demo-only controls (including any fixed 100 trades/hour target).
- Align Android palette and navigation to Premium Gold and worker-centric model.
- Uzbek/Russian/English localization and accessibility QA.

## Phase 5 — Operations and pilot
- Deploy API + always-on worker + PostgreSQL; add backups, restore drill, monitoring and on-call runbooks.
- Signed APK, release manifest/network review, dependency audit and staging acceptance.
- Invite-only PAPER pilot, then TESTNET pilot.
- Collect evidence and review incidents before considering expansion.

## Phase 6 — Future expansion
- Billing only after cost model and support readiness.
- IBKR and additional brokers after adapter certification and legal review.
- LIVE only after separate security, compliance, risk, recovery and operational approval; never enabled automatically.

## Definition of done
A phase is complete only with code, automated tests, environment evidence, documentation and an explicit review. A green CI badge alone is not proof of live connectivity, tenant isolation in PostgreSQL or production readiness.