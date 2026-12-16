from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator
from uuid import UUID

import asyncpg


class TenantDatabaseUnavailable(RuntimeError):
    pass


class InvalidTenantContext(ValueError):
    pass


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str | None
    platform_admin: bool = False

    def validated(self) -> "TenantContext":
        if self.platform_admin:
            if self.tenant_id is not None:
                raise InvalidTenantContext(
                    "Platform-admin transactions must not carry a tenant id"
                )
            return self
        if not self.tenant_id:
            raise InvalidTenantContext("Tenant id is required")
        try:
            normalized = str(UUID(self.tenant_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise InvalidTenantContext("Tenant id must be a valid UUID") from exc
        return TenantContext(tenant_id=normalized, platform_admin=False)


class TenantDatabase:
    """Small PostgreSQL boundary that sets RLS context transaction-locally.

    Never use a connection from the pool outside tenant_transaction() for
    tenant-owned records. SET LOCAL semantics ensure context is cleared when
    the transaction ends and the connection returns to the pool.
    """

    def __init__(self, database_url: str, *, min_size: int = 1, max_size: int = 5):
        if not database_url.strip():
            raise ValueError("DATABASE_URL is required")
        if min_size < 1 or max_size < min_size:
            raise ValueError("Invalid PostgreSQL pool size")
        self.database_url = database_url
        self.min_size = min_size
        self.max_size = max_size
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        if self._pool is not None:
            return
        self._pool = await asyncpg.create_pool(
            dsn=self.database_url,
            min_size=self.min_size,
            max_size=self.max_size,
            command_timeout=15,
        )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @property
    def is_connected(self) -> bool:
        return self._pool is not None

    @asynccontextmanager
    async def tenant_transaction(
        self, context: TenantContext
    ) -> AsyncIterator[asyncpg.Connection]:
        validated = context.validated()
        if self._pool is None:
            raise TenantDatabaseUnavailable("PostgreSQL tenant database is not connected")
        try:
            async with self._pool.acquire() as connection:
                async with connection.transaction():
                    await connection.execute(
                        "SELECT set_config('app.tenant_id', $1, true)",
                        validated.tenant_id or "",
                    )
                    await connection.execute(
                        "SELECT set_config('app.platform_admin', $1, true)",
                        "true" if validated.platform_admin else "false",
                    )
                    yield connection
        except (asyncpg.PostgresConnectionError, OSError, TimeoutError) as exc:
            raise TenantDatabaseUnavailable(
                "PostgreSQL tenant database connection was lost"
            ) from exc
