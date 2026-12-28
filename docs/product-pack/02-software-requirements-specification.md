# Golden Mind AI — Software Requirements Specification

Version 1.0 · 28 December 2026

# 02 — Software Requirements Specification
**Functional requirements:** authentication and role-scoped access; tenant creation and expiring invitations; tenant-owned users/accounts/strategies; encrypted broker credentials; isolated PAPER/TESTNET/DEMO/LIVE environments; market intelligence with provenance/freshness; signal-only strategy engine; deterministic risk gate; start/pause/stop/freeze controls; order/fill/fee/position journal; reconciliation; backtesting; Android navigation; reports and audit exports.

**Non-functional requirements:** fail closed on stale data or unknown broker state; tenant isolation at API and database layers; encrypted secrets; audited mutations; idempotent recovery; responsive and accessible UI; observability for latency, freshness, broker failures and risk events.

**Acceptance:** no requirement is complete without automated tests and recorded manual evidence. Never describe a design mock as a working feature.
