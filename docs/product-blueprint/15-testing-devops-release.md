# 15 — Testing, QA, DevOps & Deployment
## CI pipeline
Formatting/lint → type checks → unit tests → security tests → integration tests → web build → Android build → dependency/secret scan → artifact publication. Branch protection should require checks before merge.

## Test layers
Unit tests for risk, strategies, sizing, invitation, token and state machine. API tests for auth, validation, idempotency and permissions. PostgreSQL integration tests with real non-owner role and RLS. Contract tests for OpenAPI. Worker tests with broker simulator. Binance TESTNET smoke tests when connectivity is available. Web component/E2E and Android UI/instrumentation.

## Environments
Local; CI; staging PAPER; TESTNET staging; production PAPER. Separate secrets and databases. No production secrets in CI logs. No deploy on a push to feature branch.

## Deployment
Immutable container images, health/readiness checks, rolling API deployment, worker singleton leases, migration job with backup and approval. Worker must stop accepting new work before shutdown and reconcile leases.

## Rollback
Backward-compatible expand/contract migrations; deploy previous image; pause worker; reconcile broker state; restore DB only under incident process. Never rollback by deleting order/fill history.

## Release checklist
SBOM/dependency audit, signed Android APK, manifest review, TLS, backups/restore test, RLS test, incident runbook, monitoring, load test, localization QA and explicit release approval. CI green alone does not mean TESTNET or production is verified.