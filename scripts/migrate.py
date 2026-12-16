"""Explicit, versioned PostgreSQL migrations. Never run automatically at API startup."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "db" / "migrations"
LOCK_ID = 734921806
TENANT_TABLES = (
    "tenant_memberships", "invitations", "broker_accounts",
    "strategy_configs", "bot_instances", "tenant_audit_events",
    "order_intents", "orders", "fills", "worker_leases", "outbox_events",
)


async def apply_migrations(database_url: str, app_role: str) -> list[str]:
    if not database_url or not app_role:
        raise RuntimeError("DATABASE_URL and APP_DATABASE_ROLE are required")
    if not app_role.replace("_", "").isalnum():
        raise RuntimeError("APP_DATABASE_ROLE must be a simple PostgreSQL role name")

    conn = await asyncpg.connect(database_url)
    applied: list[str] = []
    try:
        role = await conn.fetchrow(
            "SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname=$1",
            app_role,
        )
        if role is None:
            raise RuntimeError(f"Application role {app_role!r} does not exist")
        if role["rolsuper"] or role["rolbypassrls"]:
            raise RuntimeError("Application role must not be SUPERUSER or BYPASSRLS")

        await conn.execute("SELECT pg_advisory_lock($1)", LOCK_ID)
        try:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
            """)
            for path in sorted(MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql")):
                async with conn.transaction():
                    exists = await conn.fetchval(
                        "SELECT 1 FROM schema_migrations WHERE version=$1", path.name
                    )
                    if exists:
                        continue
                    await conn.execute(path.read_text(encoding="utf-8"))
                    # Identifier is quoted by PostgreSQL format; role name is
                    # validated above and passed as a value to format().
                    await conn.execute(
                        "SELECT set_config('gmai.app_role', $1, true)", app_role
                    )
                    await conn.execute("""
                        DO $grant$
                        DECLARE r name := current_setting('gmai.app_role');
                        BEGIN
                          EXECUTE format('GRANT USAGE ON SCHEMA public TO %I', r);
                          EXECUTE format('GRANT SELECT ON users, tenants TO %I', r);
                          EXECUTE format(
                            'GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_memberships, invitations, broker_accounts, strategy_configs, bot_instances, tenant_audit_events, order_intents, orders, fills, worker_leases, outbox_events TO %I',
                            r
                          );
                          EXECUTE format('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO %I', r);
                        END
                        $grant$;
                    """)
                    await conn.execute(
                        "INSERT INTO schema_migrations(version) VALUES($1)", path.name
                    )
                    applied.append(path.name)

            unsafe = await conn.fetchval("""
                SELECT count(*)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid=c.relnamespace
                JOIN pg_roles r ON r.oid=c.relowner
                WHERE n.nspname='public' AND c.relname = ANY($1::text[])
                  AND r.rolname=$2
            """, list(TENANT_TABLES), app_role)
            if unsafe:
                raise RuntimeError("Application role owns tenant tables; RLS can be bypassed")
            status = await conn.fetchrow(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=$1", app_role
            )
            if status["rolsuper"] or status["rolbypassrls"]:
                raise RuntimeError("Application role can bypass RLS")
        finally:
            await conn.execute("SELECT pg_advisory_unlock($1)", LOCK_ID)
    finally:
        await conn.close()
    return applied


def main() -> None:
    parser_role = os.environ.get("APP_DATABASE_ROLE", "")
    database_url = os.environ.get("DATABASE_URL", "")
    applied = asyncio.run(apply_migrations(database_url, parser_role))
    print("Applied: " + (", ".join(applied) if applied else "no pending migrations"))


if __name__ == "__main__":
    main()
