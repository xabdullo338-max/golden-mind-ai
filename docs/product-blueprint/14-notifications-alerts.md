# 14 — Notifications, Alerts & Communication
## Event classes
Security (new login, password change, invitation redeemed), broker (connected/disconnected, permission failure), bot (started/stopped/error), execution (order accepted/filled/rejected/unknown), risk (limit warning/trigger, kill switch), platform (maintenance/degradation).

## Channels
In-app inbox and WebSocket events first; push notification and email adapters later. SMS reserved for critical events only if provider, consent and cost approved. Never include secrets or full sensitive payloads.

## Delivery
Transactional outbox records event with domain change; dispatcher retries with bounded backoff; delivery attempts and provider IDs tracked. Deduplicate by event ID. User preferences cannot disable mandatory security or critical safety alerts.

## UX
Severity, title, concise explanation, timestamp, source and action link. Distinguish informational, warning, critical. Alert storm suppression and grouping avoid flooding.

## Reliability
Alert if worker heartbeat expires, feed stale, reconciliation mismatch, DB unavailable, queue backlog or certificate/secret expiry. Escalation policy documented with on-call ownership.