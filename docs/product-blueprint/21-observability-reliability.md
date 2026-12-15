# 21 — Monitoring, Observability & Reliability
## Signals
Metrics: API latency/error rate, DB pool saturation, queue depth/age, worker heartbeat/lease, bot state, market-data age, broker API errors/rate limits, order lifecycle lag, reconciliation mismatch and kill-switch events.

## Logging
Structured JSON with timestamp, severity, service, environment, request_id, tenant_id (internal access-controlled), bot_id and event type. Redact credentials, tokens, personal data and full broker payloads. Never log authorization headers.

## Tracing
Propagate trace/request IDs API → outbox → worker → broker call. Exclude secrets and raw personal data from span attributes.

## Pilot SLO objectives
API availability target 99.5% monthly once hosted and measured; worker heartbeat freshness 30 seconds; alert on 60-second missed heartbeat; order reconciliation lag target under 30 seconds when broker reachable. Proposed objectives, not achieved guarantees.

## Readiness
Liveness means process alive; readiness means DB and required dependencies usable. Worker reports running only with current lease and heartbeat. UI distinguishes configured, enabled, active, degraded and stopped.

## Incident response
Freeze new entries on execution uncertainty, preserve evidence, notify operator, reconcile broker truth, document timeline and corrective actions.