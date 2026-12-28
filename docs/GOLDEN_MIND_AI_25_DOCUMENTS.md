# GOLDEN MIND AI — 25-DOCUMENT PRODUCT & DESIGN PACK
Version 1.0 · 28 December 2026 · Status: Product specification baseline

> This pack defines the target product. A documented requirement is not proof that the feature is implemented. Each release must attach test evidence and mark items Implemented / Partial / Planned / Blocked.

## Document register
01 Product Vision & Business Scope · 02 Software Requirements Specification · 03 System Architecture · 04 Database ERD · 05 Multi-Tenant Security Model · 06 API Specification · 07 AI Trading Engine Architecture · 08 Strategy & Signal Framework · 09 Scalping Strategy · 10 Risk Management · 11 Broker Integration · 12 Order Execution & Reconciliation · 13 Backtesting & PAPER Trading · 14 Android Architecture · 15 Web Platform Architecture · 16 Identity & Access Control · 17 Tenant Operations & Billing · 18 Market Data & Intelligence · 19 DevOps, Security & Release · 20 Business Operations & Support · 21 Monitoring & Incident Management · 22 AI Intelligence & Analytics · 23 Final Requirements & Acceptance · 24 Web Platform — All Screens Design · 25 Android APK — All Screens Design.

---

# 01 — Product Vision & Business Scope
Golden Mind AI is a multi-user, multi-account Spot trading platform with a web control plane and Android companion. It provides market intelligence, strategy research, controlled execution, portfolio visibility and auditability.

**Roles:** Super Admin (platform/tenant lifecycle), Tenant Admin (members/accounts/policies), Trader (permitted strategy/session operations), Analyst (read-only), Support (time-limited audited access).

**Principles:** capital protection before speed; no forced trade quota; explainable signals; auditable/idempotent orders; strict tenant isolation; PAPER → TESTNET/DEMO → separately authorized LIVE.

**In scope:** Binance Spot, IBKR adapter boundary, PAPER, backtesting, market intelligence, risk center, multi-tenant web, Android, monitoring and reporting.

**Out of scope:** Futures, margin, leverage, borrowing, Martingale, withdrawals and guaranteed returns.

# 02 — Software Requirements Specification
**Functional requirements:** authentication and role-scoped access; tenant creation and expiring invitations; tenant-owned users/accounts/strategies; encrypted broker credentials; isolated PAPER/TESTNET/DEMO/LIVE environments; market intelligence with provenance/freshness; signal-only strategy engine; deterministic risk gate; start/pause/stop/freeze controls; order/fill/fee/position journal; reconciliation; backtesting; Android navigation; reports and audit exports.

**Non-functional requirements:** fail closed on stale data or unknown broker state; tenant isolation at API and database layers; encrypted secrets; audited mutations; idempotent recovery; responsive and accessible UI; observability for latency, freshness, broker failures and risk events.

**Acceptance:** no requirement is complete without automated tests and recorded manual evidence. Never describe a design mock as a working feature.

# 03 — System Architecture
Clients (Web/Android) → API Gateway → Identity/Tenant Authorization → Application Services → Strategy/Risk/Execution → Broker adapters. Market data uses a separate normalized ingestion path. Immutable audit, metrics and event journals receive domain events.

Services: Identity, Tenant, Broker, Market Data, Intelligence, Strategy, Risk, Execution, Ledger, Reporting and Notifications. Only execution service may communicate with broker order endpoints.

Runtime states: STARTING → RECONCILING → READY → RUNNING → DEGRADED/FROZEN → STOPPED. Only READY/RUNNING with all gates healthy may submit orders.

Use stateless API workers, durable relational storage, queue/event transport, secret manager and monitoring. A phone cannot provide 24/7 execution when powered off; continuous execution requires a managed server/worker.

# 04 — Database ERD & Data Model
Entities: Tenant, User, Membership, Invitation, Role, Permission, BrokerConnection, BrokerAccount, Environment, Strategy, StrategyVersion, TradingSession, CapitalAllocation, RiskPolicy, Order, Execution, Position, BalanceSnapshot, MarketEvent, Signal, BacktestRun, AuditEvent and Notification.

Tenant 1:N memberships, invitations, accounts, strategies and sessions. User N:M Tenant through Membership. Account 1:N orders, executions, positions and balance snapshots. Order 1:N executions.

Every tenant-owned row carries tenant_id; every trading row also carries broker_account_id and environment_id. Use DECIMAL for money, UTC timestamps, foreign keys, composite tenant uniqueness and idempotency uniqueness on (account_id, client_order_id). Audit/execution journals are append-only. Index tenant/time, account/status, symbol/event-time and session/status.

# 05 — Multi-Tenant Security Model
Tenant identity is derived from authenticated server session, never trusted from request body. Every query is tenant-scoped; database row-level security is a second layer.

Roles: Super Admin, Tenant Admin, Trader, Analyst, Support. Support access is time-limited and audited. Enforce MFA for privileged users, short-lived access tokens, refresh rotation, session revocation, rate limits, CSRF protection, strict CORS and secure headers.

Broker secrets are encrypted with managed KMS/key vault and decrypted only inside backend adapter. Mask secrets in UI/logs. Exchange API keys must not have withdrawal permission. Test cross-tenant IDOR, stolen sessions, malicious invites, secret leakage, replay and privilege escalation.

# 06 — API Specification
Base path /api/v1; JSON; UTC ISO-8601; decimal money strings; cursor pagination; correlation IDs; stable error codes.

Identity: POST /auth/login, /auth/refresh, /auth/logout; GET /me. Tenants: POST/GET /tenants; POST /tenants/{id}/invitations; POST /invitations/accept. Brokers: POST/GET /broker-connections; POST /broker-connections/{id}/test; GET /accounts and /accounts/{id}/balances.

Trading: GET /market-intelligence, /strategies, /orders, /positions, /risk/snapshot; POST /sessions, /sessions/{id}/pause, /stop, /emergency-freeze. Research: POST /backtests; GET /backtests/{id}; GET /reports/performance and /audit-events.

All mutations require auth, ownership, permission, environment validation and audit. Order calls require idempotency key and risk-gate validation. Secrets are write-only and never returned.

# 07 — AI Trading Engine Architecture
Pipeline: feed validation → features → regime detection → candidate strategies → explainable scoring → deterministic Risk Guard → execution proposal → order router.

Feature families: trend, momentum, volatility, relative volume, spread/liquidity, order-book imbalance, trade-flow delta and multi-timeframe context. Each feature carries source, timestamp, timeframe and quality.

AI may recommend BUY_CANDIDATE, HOLD, REDUCE or CLOSE with rationale and invalidation. It cannot place orders directly, raise allocation, disable stops or enable LIVE. Risk engine may reject any recommendation. A confidence score is a heuristic, not probability of profit.

# 08 — Strategy & Signal Framework
Signal schema: ID, tenant/account/session, symbol, environment, strategy/version, side, timestamp, data age, timeframe, score, features, rationale, invalidation, expiry and risk decision.

Candidate scoring penalizes stale data, wide spread, low liquidity, abnormal volatility and conflicting timeframes. Strategy versions have parameters, compatible symbols, allowed environments, max allocation and validation status.

No-trade states: stale feed, high spread, low liquidity, exchange maintenance, abnormal volatility, daily-loss lock, unreconciled account or open circuit breaker. Promotion requires backtest, replay, forward PAPER and TESTNET review.

# 09 — Scalping Strategy Specification
Analyze continuously from WebSocket feeds; never force an entry to meet a trade quota. Initial mode is Spot long-only. Entry needs fresh bid/ask, spread/liquidity thresholds, short momentum, order-flow confirmation, trend context, acceptable volatility, symbol cooldown and no duplicate position.

Expected move must exceed fees, spread and slippage with a safety margin. Exit paths: hard stop, take-profit, trailing exit, time stop and thesis invalidation. Portfolio controls: max positions, per-symbol cap, correlated exposure, aggregate exposure and protected reserve. Evaluate net expectancy, drawdown, fee drag, slippage and market-regime stability, not win rate alone.

# 10 — Risk Management & Capital Protection
Hard boundaries: Spot only; no leverage, margin, Futures, borrowing, Martingale, unlimited sizing or withdrawals.

Controls: per-trade risk, max notional, max positions, symbol/correlation caps, aggregate exposure, daily loss, loss-streak cooldown, max spread/slippage and stale-data threshold. User allocation may be fixed USDT or percentage; remaining amount is protected reserve. Reservations must be atomic/idempotent. Allocation reduction cannot undercut committed capital or silently liquidate positions.

Freeze new entries on loss breach, broker errors, unknown order, reconciliation mismatch, stale feed or failed protective exit. Display equity, allocation, reserve, reserved/deployed/available, open risk, PnL, drawdown, loss streak and last reconciliation time.

# 11 — Broker Integration
Common adapter: connect, health, balances, symbol rules, submit/cancel, open orders, executions, positions and reconciliation. Binance Spot first; IBKR separately validated.

PAPER, Binance TESTNET, IBKR DEMO and LIVE use separate endpoints, credentials, accounts, balances and journals. Environment is immutable for active session. Credentials are write-only, encrypted, rotatable and least-privileged. Test filters, precision, min notional, rate limits, partial fills, timeout-after-acceptance, disconnect and reconnect.

If a host region cannot reach an exchange endpoint, show provider/error; never silently change execution environment. Market-data fallback is read-only.

# 12 — Order Execution & Reconciliation
Lifecycle: CREATED → VALIDATED → RESERVED → SUBMITTED → ACKNOWLEDGED → PARTIALLY_FILLED/FILLED/CANCELED/REJECTED/UNKNOWN. UNKNOWN requires broker lookup; never blindly retry.

Use stable client order IDs and broker state lookup before retry. Record each fill once with exchange trade ID, quantity, price, fee asset/amount and event time. Derive positions from fills, not requested quantity.

On startup, reconnect, timeout and scheduled interval compare balances, open orders, executions and positions with local journal. Mismatch freezes new entries. Verify protective exit quantity; if protection is not confirmed, freeze and alert.

# 13 — Backtesting & PAPER Trading
Backtests use completed candles, next-bar fills, no look-ahead leakage, realistic fees/spread/slippage/precision/min-notional and conservative stop/target ordering. Use train/validation/test separation, walk-forward windows and multiple market regimes.

PAPER uses public read-only prices or replay feeds, virtual balances and persistent journals. No live order endpoint may be called. Reports include net return, max drawdown, volatility, profit factor, win/loss distribution, turnover, fees and per-symbol/regime results. Paper performance does not establish future profitability.

# 14 — Android Architecture
Compose UI → ViewModels → typed API repository → authenticated backend. Local storage may hold non-secret preferences and PAPER journal only. Screens: Dashboard, Market, AI Intelligence, Accounts, Portfolio, Bot Control, Risk Center, Order History, Backtest, Reports and Settings.

Use secure session storage, biometric/device credential where supported and rate-limited 5-digit convenience PIN. Never store broker secrets on device. Show cached data with stale timestamp; disable new authorization offline. Server worker, not phone process, provides continuous execution.

# 15 — Web Platform Architecture
Responsive shell with left navigation, tenant/account context, always-visible environment chip and top-level service status. Modules: Super Admin, tenant/user management, broker connections, strategies, Bot Control, Market Intelligence, portfolio/orders, Risk Center, backtesting, reports and settings.

Tables become cards on small screens. Charts have text summaries. All screens support loading, empty, offline, stale and error states. Financial actions require confirmation and audit reference.

# 16 — Identity, Authentication & Access Control
Email/password with verified email, MFA for privileged roles, recovery, session rotation and revocation. PIN is convenience unlock, not sole authentication. Role-based permissions combine with tenant/account ownership checks on every endpoint.

Invitations are single-use, expiring, tenant-bound and revocable. Hash PIN/password using modern password hashing, rate-limit attempts and record login/role/invitation/broker/risk/environment/trading actions in audit log.

# 17 — Tenant Operations & Billing
Lifecycle: create → configure limits → invite admin → connect broker → validate → activate → suspend/archive. Suspension blocks new execution but preserves audit/financial history.

Feature entitlements and quotas are enforced server-side. Billing provider stores customer/subscription identifiers only, never card data. Failed payment follows transparent grace/suspension policy. Provide member management, account health, permissions, usage, exports, support and retention/deletion workflow.

# 18 — Market Data & Intelligence
Feeds: exchange metadata, book ticker, depth, aggregate trades and completed candles. Optional macro/news sources require named provider and provenance.

Normalize symbols, timestamps and precision. Preserve source and receive times. Detect gaps, duplicates, out-of-order events and stale streams. Intelligence: trend by timeframe, momentum, volatility, relative volume, spread, depth imbalance, trade-flow delta, liquidity and regime.

Show source, timeframe and data age. No entries from stale/incomplete data. Read-only fallback must never redirect signed order execution.

# 19 — DevOps, Security & Release Engineering
Separate local, CI, staging/PAPER, TESTNET and LIVE identities, secrets, databases and broker accounts. CI: lint, type checks, unit/integration/security tests, dependency scan, Android build, artifact inspection and SBOM. CI never enables LIVE or sends real orders.

Deploy immutable containers with health/readiness probes, versioned migrations, backups, rollback, managed secrets and least privilege. Monitor API latency, feed freshness, broker health, order lifecycle and risk events. Android release requires protected signing secrets outside GitHub.

# 20 — Business Operations & Customer Support
Provide in-app help, ticket intake, priorities, response targets and engineering/security escalation. Runbooks cover broker/data outage, account freeze, unknown order, reconciliation mismatch, credential rotation, suspected compromise and rollback.

Customer communications explain mode, freshness, blocked actions and impact plainly. Support access is controlled and audited. Knowledge base covers onboarding, broker connection, risk settings, backtests, security and troubleshooting.

# 21 — System Monitoring & Incident Management
SLIs: API availability/latency, WebSocket freshness, broker health, queue lag, reconciliation age, order rejection and unknown-order counts, database health and Android crash-free sessions.

P1: unauthorized execution, tenant data exposure, unprotected position or ledger corruption. P2: broker outage or persistent reconciliation failure. P3: degraded feed or non-critical UI issue.

Incident: detect → acknowledge → freeze affected execution → assess → preserve evidence → recover broker truth → communicate → postmortem. Auto-remediation must never re-enable LIVE.

# 22 — AI Intelligence & Advanced Analytics
AI assists with feature explanation, regime summaries, anomaly detection, strategy comparison and portfolio risk summaries. It cannot place orders, change allocation, bypass risk or grant permissions.

Analytics: expectancy, fee drag, slippage, drawdown, correlation, concentration, regime performance and rejected-signal analysis. Version models/prompts, log provenance, evaluate factuality/drift, isolate tenant data and allow opt-out. Human approval is required for consequential changes.

# 23 — Final Product Requirements & Acceptance Criteria
Acceptance requires: tenant isolation; role enforcement; encrypted broker credentials; environment separation; source/freshness visibility; deterministic risk gate; restart reconciliation; capital allocation/reserve; complete Web and Android workflows; monitoring/runbooks/backups.

Trading acceptance: no prohibited products or permissions; PAPER and TESTNET end-to-end tests; LIVE disabled by default and separately authorized; unknown order freezes entries; no profit guarantee.

Design acceptance: tokens, responsive layouts, loading/empty/error/offline states, accessible contrast, clear environment labels and confirmation for consequential actions. Release evidence: CI, security scan, test report, artifact hash, device checklist, deployment URL and rollback record.

# 24 — Web Platform: All Screens Design
**Visual system:** premium fintech terminal. Canvas #080D18, raised panels #111B2C, electric blue primary interaction, warm gold brand/selection, green healthy, red danger, grey metadata. Avoid decorative glow; prioritize data hierarchy.

**Global shell:** left rail: Overview, Market Intelligence, Accounts, Strategies, Bot Control, Portfolio, Orders, Risk Center, Backtesting, Reports, Team, Settings. Super Admin adds Tenants, Platform Health, Audit and Support. Top bar: tenant/account selector, environment chip, connection state, notifications and profile.

**Screen inventory:** (1) Login/MFA. (2) Super Admin dashboard. (3) Tenant management. (4) Team/invitations. (5) Overview dashboard. (6) Market Intelligence. (7) Broker accounts. (8) Broker connection wizard. (9) Strategy library. (10) Strategy detail/version evidence. (11) Bot Control. (12) Portfolio. (13) Orders/fill timeline. (14) Risk Center. (15) Backtest configuration/results. (16) Reports/export. (17) Notifications. (18) Immutable audit. (19) Settings/security. (20) Support/incidents.

Every screen defines loading, empty, stale, offline and error states. Tables become responsive cards; charts have accessible text alternatives. Environment chip remains visible. LIVE actions require re-authentication and two-step confirmation and remain unavailable until release gates pass.

# 25 — Android APK: All Screens Design
**Visual system:** native Compose, dark navy canvas, slate cards, gold brand mark, electric-blue active controls, green healthy, red danger. Large touch targets, consistent 8dp spacing, restrained shadows and no desktop-density overload.

**Navigation:** bottom bar Home, Market, Trade/Scalp, Portfolio, Risk. Secondary menu: Accounts, AI Intelligence, Orders, Backtest, Reports, Notifications and Settings.

**Screen inventory:** (1) Splash/robot mark. (2) Login/MFA. (3) 5-digit convenience PIN. (4) Dashboard. (5) Market/watchlist. (6) AI Market Intelligence. (7) Accounts. (8) Add broker wizard. (9) Portfolio. (10) Bot Control. (11) Risk Center. (12) Orders/fills. (13) Backtest. (14) Reports. (15) Notifications. (16) Settings/security/support.

Reusable components: metric cards, status chips, environment badge, confirmation sheet, empty state and chart. Every number shows unit/period; every market insight shows data age; disabled actions explain why.

Offline banner persists; stale values are visibly marked; new execution authorization is revoked on invalid connectivity and must be granted manually after reconnect. Device shutdown does not keep a local process alive; continuous execution requires backend worker.

QA: small/large screens, font scaling, dark theme, rotation, process death, offline transitions, TalkBack, touch targets and no clipped financial values.

---

## Global design tokens
- Background: #080D18
- Surface: #111B2C
- Surface elevated: #17243A
- Brand gold: #F5C542
- Primary action: #2F80ED
- Success: #24C89A
- Danger: #F45B69
- Text primary: #F5F7FA
- Text secondary: #9AA8BC
- Spacing: 4/8/12/16/24/32 dp
- Radius: 12 dp controls, 18 dp cards
- Typography: 12 metadata, 14 body, 16 section, 20 title, 28 KPI

## Release status snapshot (must be refreshed before every release)
The Android debug APK build and backend CI have passed on the recorded commit, but that does not establish device QA, signed release readiness, multi-tenant production deployment, or live broker readiness. Broker reconciliation lifecycle, environment isolation, server deployment/secret management and full screen-by-screen QA remain release gates. LIVE execution remains disabled.
