# Golden Mind AI — Android APK: All Screens Design

Version 1.0 · 28 December 2026

# 25 — Android APK: All Screens Design
**Visual system:** native Compose, dark navy canvas, slate cards, gold brand mark, electric-blue active controls, green healthy, red danger. Large touch targets, consistent 8dp spacing, restrained shadows and no desktop-density overload.

**Navigation:** bottom bar Home, Market, Trade/Scalp, Portfolio, Risk. Secondary menu: Accounts, AI Intelligence, Orders, Backtest, Reports, Notifications and Settings.

**Screen inventory:** (1) Splash/robot mark. (2) Login/MFA. (3) 5-digit convenience PIN. (4) Dashboard. (5) Market/watchlist. (6) AI Market Intelligence. (7) Accounts. (8) Add broker wizard. (9) Portfolio. (10) Bot Control. (11) Risk Center. (12) Orders/fills. (13) Backtest. (14) Reports. (15) Notifications. (16) Settings/security/support.

Reusable components: metric cards, status chips, environment badge, confirmation sheet, empty state and chart. Every number shows unit/period; every market insight shows data age; disabled actions explain why.

Offline banner persists; stale values are visibly marked; new execution authorization is revoked on invalid connectivity and must be granted manually after reconnect. Device shutdown does not keep a local process alive; continuous execution requires backend worker.

QA: small/large screens, font scaling, dark theme, rotation, process death, offline transitions, TalkBack, touch targets and no clipped financial values.
