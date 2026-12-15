# 01 — Product Vision & Strategy
**Product:** Golden Mind AI · **Status:** Approved baseline · **Version:** 1.0

## Vision
A secure, multi-user trading operations platform that lets each customer configure and supervise automated Binance Spot strategies while a server-side worker continues operating independently of the mobile device. The product optimizes for capital protection, explainability, operational reliability and user control—not trade frequency or promised returns.

## Target users
- **Platform owner / Super Admin:** provisions tenants, controls platform-wide settings, reviews audit and service health.
- **Tenant Admin:** manages their workspace, invitations, broker connections, strategies, bots and member permissions.
- **Trader:** monitors markets and operates permitted bots within assigned limits.
- **Viewer:** read-only access to permitted workspace information.

## Product principles
1. Safety before opportunity; risk gates are mandatory and cannot be bypassed by strategy code.
2. Tenant data is isolated at API, database, event, cache and worker boundaries.
3. The server is authoritative; Android is a secure control and monitoring client.
4. PAPER first, then Binance Spot TESTNET; LIVE is a separate, explicitly authorized release.
5. Never fabricate PnL, broker state, uptime, signals or execution status.
6. Explain every signal, blocked order, risk decision and state transition.
7. Fail closed on stale data, lost authorization, uncertain broker state or infrastructure faults.

## Scope
**V1:** responsive web console, Android APK, shared API, PostgreSQL, isolated tenant model, invitations, encrypted Binance Spot credentials, PAPER/TESTNET execution, server worker, risk engine, audit, alerts, monitoring and multilingual UI.

**Not V1:** Futures, Margin, leverage, borrowing, withdrawals, Martingale, copy trading, public strategy marketplace, unattended LIVE trading, or guaranteed trade counts. IBKR and other brokers are future adapters after independent certification.

## Success measures
- Zero cross-tenant access in security test suite.
- Zero order submission when kill switch, stale data, unconfirmed account or risk gate blocks execution.
- Every order has idempotency identity and auditable lifecycle.
- Mobile-off operation demonstrated while server worker remains healthy and authorized.
- Clear worker heartbeat and degraded/offline states.
- No secrets in client bundles, logs, telemetry or API responses.
- PAPER and TESTNET acceptance suites pass before release.

## Product decision
Use a modular monolith API plus a separately deployed worker for V1. This is simpler to operate than premature microservices while keeping trading execution isolated from request-serving and mobile lifecycle.