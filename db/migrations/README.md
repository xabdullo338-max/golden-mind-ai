# PostgreSQL multi-tenant foundation

The first schema migration is versioned as `0001_multitenant_foundation.sql`.

## Controlled migration process

Migrations are **not** run by FastAPI startup. Apply them explicitly from a controlled administrative environment:

```bash
DATABASE_URL='postgresql://migration_owner:...' APP_DATABASE_ROLE='gmai_app' python -m scripts.migrate
```

The migration connection is a dedicated schema-owner/migration identity. The application role must already exist and must be neither SUPERUSER nor BYPASSRLS. The runner rejects an application role that owns any tenant table, grants only the table access needed by the current authentication and tenant foundation, serializes migration execution with a PostgreSQL advisory lock, and records each successful version in `schema_migrations`. Each SQL migration and its version record commit atomically.

Do not use the migration-owner URL as the runtime `DATABASE_URL`. Configure the API with the restricted application-role URL. Never grant the runtime role ownership, SUPERUSER, BYPASSRLS, or schema-creation privileges.

## Integration coverage

CI provisions PostgreSQL 16, creates a separate non-owner application role, applies migrations twice (idempotence check), and runs `tests/test_postgres_rls.py` using the restricted role. The test verifies tenant A cannot read tenant B membership rows, cannot insert a cross-tenant audit row, and transaction-local tenant context does not leak after transaction completion.

The existing SQL remains a foundation, not a complete trading platform. Tenant-scoped repositories, credential vault lifecycle, tenant-owned orders/positions/portfolio/risk, WebSocket isolation, and per-tenant worker execution are still required before exposing trading endpoints. Keep LIVE disabled; use PAPER/TESTNET only.
