# Golden Mind AI — System Monitoring & Incident Management

Version 1.0 · 28 December 2026

# 21 — System Monitoring & Incident Management
SLIs: API availability/latency, WebSocket freshness, broker health, queue lag, reconciliation age, order rejection and unknown-order counts, database health and Android crash-free sessions.

P1: unauthorized execution, tenant data exposure, unprotected position or ledger corruption. P2: broker outage or persistent reconciliation failure. P3: degraded feed or non-critical UI issue.

Incident: detect → acknowledge → freeze affected execution → assess → preserve evidence → recover broker truth → communicate → postmortem. Auto-remediation must never re-enable LIVE.
