# Golden Mind AI — 25-Document Product Blueprint
**Baseline:** v1.0 · **Design direction:** Premium Gold · **Default locale:** Uzbek · **Scope:** Binance Spot PAPER/TESTNET

This folder is the consolidated product decision set. Decisions are made to favor security, maintainability, predictable operations and capital protection. Where implementation is incomplete, the documents say so explicitly; a specification is not proof of a deployed feature.

## Document register
1. [Product Vision & Strategy](01-product-vision.md)
2. [Software Requirements Specification](02-srs.md)
3. [System Architecture & Infrastructure](03-system-architecture.md)
4. [Frontend, Backend & Android Architecture](04-client-architecture.md)
5. [Database Design & ER Model](05-database-design.md)
6. [Multi-Tenant Security & Access Control](06-security-tenant-isolation.md)
7. [API Specification](07-api-specification.md)
8. [AI Trading Engine & Strategy Architecture](08-trading-engine.md)
9. [Risk Management & Emergency Stop](09-risk-emergency-stop.md)
10. [Market Data Infrastructure](10-market-data.md)
11. [Execution & Order Management](11-execution-order-management.md)
12. [Portfolio & Performance Analytics](12-portfolio-analytics.md)
13. [UI/UX Design System](13-ui-design-system.md)
14. [Notifications & Alerts](14-notifications-alerts.md)
15. [Testing, QA, DevOps & Deployment](15-testing-devops-release.md)
16. [User Management & Super Admin](16-user-invitations-admin.md)
17. [Broker Integrations](17-broker-integrations.md)
18. [Subscription & Billing](18-subscription-billing.md)
19. [Legal, Compliance & Privacy](19-legal-compliance-privacy.md)
20. [Operations & Customer Support](20-operations-support.md)
21. [Monitoring & Reliability](21-observability-reliability.md)
22. [AI/ML Governance & Analytics](22-ai-ml-analytics.md)
23. [Acceptance Criteria](23-acceptance-criteria.md)
24. [Web Platform UI/UX](24-web-platform-ux.md)
25. [Android APK UI/UX](25-android-apk-ux.md)

## Companion design assets
- [Premium Gold design system](../design/README.md)
- [Design tokens](../design/tokens.json)
- [Dashboard layout concept (SVG)](../design/dashboard-concept.svg)
- [Brand mark (SVG)](../design/golden-mind-mark.svg)

## Decisions locked for V1
- One API + PostgreSQL + separately operated server-side worker.
- Web and Android are clients; the phone is not the trading engine.
- Tenant isolation in authorization, DB RLS, events, caches and worker leases.
- Invite-only onboarding; hashed, expiring, one-use invitation codes.
- Binance Spot only; PAPER then TESTNET. LIVE remains disabled.
- No Futures, Margin, leverage, borrowing, Martingale or withdrawal permission.
- No promised profit or artificial trade-frequency target.
- Uzbek default; Russian and English prepared.
- Invite-only pilot; defer paid billing until cost and operational evidence exists.

## Status legend
**Specified** = decision and acceptance criteria documented. **Implemented** = code exists. **Verified** = tested in the target environment. These states must never be conflated.