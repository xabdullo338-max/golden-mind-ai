# Golden Mind AI — Master Build Specification
Version: 1.1
Status: implementation baseline
Branch: build/platform-v1-foundation

## 1. Product direction

Golden Mind AI is a multi-user, multi-market AI-assisted trading ecosystem with a responsive web platform and Android application. Both clients use one authenticated backend. It supports two execution placements: device-dependent Local Mode for early testing and a dedicated always-on Server Mode for unattended operation. The Android app and Web UI are control/monitoring clients when a server worker owns execution.

The product direction preserves the agreed 25-document plan: Product Vision; SRS; System Architecture and Infrastructure; Frontend/Backend/Android Architecture; Database and ER Design; Multi-Tenant Security and Access Control; API Specification; AI Trading Engine and Strategy Architecture; Risk Management and Emergency Stop; Market Data; Order Management and Execution; Portfolio and Performance Analytics; UI/UX Design System; Notifications; QA/DevOps/Deployment; User Management and Invitations; Broker Integrations; Billing; Legal/Privacy; Operations/Support; Observability/Reliability; AI/ML Governance; Acceptance Criteria; Web UI/UX; Android UI/UX.

## 2. Approved visual direction

Use the accepted Premium Gold direction:
- Deep black / midnight navy surfaces.
- Gold and restrained neon-gold highlights, with teal/blue secondary lighting.
- A recognizable AI head/avatar and financial-market visual language.
- Green for positive values and safe/connected states; red for losses, warnings and STOP actions.
- High-contrast typography, rounded panels, clear hierarchy, responsive layouts.
- Uzbek as the primary interface language; prepare localization for Russian and English.

Do not replace the established direction with a generic dashboard template.

### Web navigation and key screens
Dashboard; AI Trading; Market Analysis; Strategies; Portfolio; Brokers; Trade History; Risk Management; Notifications; Settings. Super Admin additionally receives an **Infrastructure Control Center** with platform overview, user/tenant management, invitation codes, runtime modes, deployment targets, provider connection status, worker fleet, maintenance, capacity, global settings, audit, alerts and emergency controls.

### Android navigation and key screens
Splash; secure login; Dashboard; Bot Control; Trade; Markets; Analytics; More/Settings. The mobile app must show connection/session state, runtime mode (Local or Server), worker state, trading mode, selected account, risk status, recent trades and clear Start/Pause/Stop controls. Admin-only controls must not appear for ordinary users.

### Super Admin authority
Only an explicitly provisioned platform Super Admin can manage platform-wide runtime and infrastructure settings. Super Admin can:
- Enable/disable Local Mode and Server Mode availability platform-wide and choose the default for new tenants.
- Configure and inspect approved server/provider deployment targets using scoped, write-only provider credentials.
- Inspect API/database/queue/worker/market-data health and worker heartbeat/version/uptime.
- Start, gracefully pause/drain, resume and stop workers; configure maintenance windows, capacity limits and operational alerts.
- Initiate audited global emergency stop and controlled recovery.
- Review tenant/bot runtime placement and initiate safe Local↔Server handover.

Super Admin cannot read raw broker API secrets, bypass tenant isolation or risk gates, or silently alter a tenant's broker credentials. Infrastructure is shown as **Not configured** until a real provider target is configured and health-checked. No simulated connected/healthy indicators are allowed.

### Runtime mode behavior
- **Local Mode:** Trading Engine runs on the user's own computer or supported Android device. It requires device power, a running app/service and internet. Device shutdown, OS background restrictions or network loss can stop execution; UI must clearly show device-dependent status and safe recovery state.
- **Server Mode:** a dedicated always-on worker runs independently of user devices. Client shutdown does not stop a healthy server worker.
- Only one executor may hold a valid lease for a bot. Handover pauses new entries, persists state, reconciles open orders/positions, transfers the lease and resumes only after health/risk checks.
- Initial testing remains PAPER and Binance Spot TESTNET. LIVE stays disabled.

## 3. Product and platform architecture

- Web client: responsive web application.
- Android: native Android client using the same backend APIs.
- Backend: authenticated API and domain services.
- Local Worker: opt-in, device-dependent execution process for development and PAPER/TESTNET trials.
- Server Trading Worker: dedicated, always-on process; not a serverless request handler.
- Data: PostgreSQL with tenant-aware relations and migrations.
- Cache / coordination: Redis where required for worker coordination, rate limiting and ephemeral state.
- Operations: containerized deployment, CI/CD, structured logs, metrics, health checks, alerts and backups.

The worker owns market-data subscriptions, strategy evaluation, risk checks, order submission, reconciliation and recovery. Client disconnect or phone shutdown must not terminate a healthy server worker. Expired/revoked authorization must prevent new entries. Existing positions must follow explicit protective-order and recovery policy; never blindly close positions or blindly retry an order with an unknown outcome.

## 4. Users, roles and tenant isolation

- One platform Super Admin provisions the platform and invitation codes.
- Registration requires a valid invitation code and creates an individual user identity.
- Each user has isolated broker connections, credentials, accounts, strategies, bots, orders, positions, risk limits, notifications and reports.
- Platform Admin access is delegated and permission-scoped.
- Broker API secrets are encrypted at rest and never displayed to Super Admin or support staff after creation.
- Every API operation must authorize both role/scope and resource ownership / tenant membership.
- Database constraints and tests must enforce tenant isolation; UI filtering alone is not security.
- Audit sensitive actions, including invitation use, credential changes, bot state changes, risk changes and emergency actions.

## 5. Trading scope and safety gates

Initial supported execution: Binance Spot only.
Initial modes: PAPER and Binance TESTNET.
LIVE: disabled by default and unavailable until a separate release review, explicit operator authorization, verified risk controls, reconciliation, recovery and end-to-end tests.

Hard exclusions for the initial release:
- No Futures, margin, leverage or borrowing.
- No Martingale or loss-chasing position escalation.
- No unlimited position sizing.
- No withdrawal permission on exchange API keys.
- No profit or win-rate guarantees.

Risk checks must be account-specific and fail closed on stale market data, unknown broker state, exceeded loss/exposure limits, invalid sizing, excessive spread/slippage, duplicate/ambiguous orders or worker health failure. Risk defaults in existing source are provisional engineering defaults, not approved production settings. A global emergency stop and account-level stop must be auditable and tested.

## 6. AI and strategy governance

AI may analyze trend, momentum, volume, volatility, liquidity and other licensed/available signals; rank candidate opportunities; explain signals; and evaluate strategy performance. AI output is not permission to bypass deterministic risk and execution gates. Strategy/model changes require versioning, backtests, out-of-sample evaluation, paper validation, monitoring and rollback. Self-learning must not silently change live risk limits or deploy unvalidated models.

## 7. Broker expansion

Build and validate Binance Spot first. IBKR and other broker/market adapters are later phases and require separate API, licensing, regional availability, order semantics and operational validation. Do not advertise an adapter as production-ready until its complete integration tests pass.

## 8. Delivery sequence

1. Repository and architecture baseline; identify the canonical source branch and preserve existing working code.
2. Security foundation: tenant identity, authorization, invitation flow, credential vault and ownership checks.
3. Server worker foundation: durable lifecycle, leases, health, reconnect, reconciliation and recovery.
4. Trading foundation: PAPER then TESTNET, deterministic risk gate, order idempotency and audit trail.
5. Web platform: implement the approved Premium Gold design against real backend contracts.
6. Android: control/monitor client using the same API; no separate production execution engine.
7. Super Admin console, notifications, analytics and localization.
8. Full acceptance tests, deployment hardening, backups, monitoring and release review.
9. LIVE only after separate explicit approval and documented evidence.

## 9. Engineering acceptance gates

- Every protected endpoint has authentication, scope checks and tenant/resource ownership tests.
- Cross-user access tests fail closed for accounts, balances, credentials, strategies, orders and reports.
- No secret is returned by API responses, logs, analytics or UI.
- PAPER and TESTNET cannot accidentally route to LIVE.
- LIVE requires multiple independent explicit gates and remains off in all default configurations.
- Order submission is idempotent; ambiguous outcomes are reconciled, not blindly retried.
- Worker restart and network interruption tests preserve a recoverable order/position state.
- Android app termination does not stop the server worker.
- Local mode interruption is surfaced clearly and cannot silently spawn a second executor during recovery.
- Safe Local↔Server handover prevents duplicate bot execution and reconciles broker state before resume.
- Super Admin infrastructure actions are role-checked, re-authenticated, audited and fail closed.
- CI includes unit, integration, security, migration and Android build tests.
- No release claim is made without reproducible CI and environment-specific smoke-test evidence.

## 10. Current repository audit notes

The starting source is branch `feat/android-local-spot-engine` at commit `32dcb59726747baa32bce1c4c3f0a52277e82763`. It contains substantial Python backend, Android client, PAPER scalping components and CI workflows. Prior audit identified a critical gap: current API/account management uses shared global account state and does not consistently enforce tenant/resource ownership. This must be fixed before public multi-user trading is enabled.

The Android branch is 58 commits ahead of `feat/multi-broker-account-orchestration`; the latter is an ancestor, not a branch to merge over the Android branch. The default `main` branch is not the implementation baseline. Work on this dedicated build branch; do not force-push or merge to `main` without review.

## 11. Explicit non-claims

A successful CI build is not proof of live exchange connectivity, profitable strategy performance, production-grade multi-tenancy, 24/7 hosting availability or readiness for real-money trading. These require separate evidence and operational setup. Super Admin infrastructure controls are specified here but are not yet implemented or connected to a hosting provider.
