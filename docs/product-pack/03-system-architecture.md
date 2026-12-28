# Golden Mind AI — System Architecture

Version 1.0 · 28 December 2026

# 03 — System Architecture
Clients (Web/Android) → API Gateway → Identity/Tenant Authorization → Application Services → Strategy/Risk/Execution → Broker adapters. Market data uses a separate normalized ingestion path. Immutable audit, metrics and event journals receive domain events.

Services: Identity, Tenant, Broker, Market Data, Intelligence, Strategy, Risk, Execution, Ledger, Reporting and Notifications. Only execution service may communicate with broker order endpoints.

Runtime states: STARTING → RECONCILING → READY → RUNNING → DEGRADED/FROZEN → STOPPED. Only READY/RUNNING with all gates healthy may submit orders.

Use stateless API workers, durable relational storage, queue/event transport, secret manager and monitoring. A phone cannot provide 24/7 execution when powered off; continuous execution requires a managed server/worker.
