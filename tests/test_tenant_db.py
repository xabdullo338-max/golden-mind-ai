import pytest

from app.tenant_db import (
    InvalidTenantContext,
    TenantContext,
    TenantDatabase,
    TenantDatabaseUnavailable,
)


def test_tenant_context_requires_valid_uuid():
    with pytest.raises(InvalidTenantContext):
        TenantContext(tenant_id=None).validated()
    with pytest.raises(InvalidTenantContext):
        TenantContext(tenant_id="not-a-uuid").validated()


def test_tenant_context_normalizes_uuid():
    context = TenantContext(
        tenant_id="A0B1C2D3-E4F5-4678-9012-123456789ABC"
    ).validated()
    assert context.tenant_id == "a0b1c2d3-e4f5-4678-9012-123456789abc"
    assert context.platform_admin is False


def test_platform_admin_context_is_explicit_and_tenantless():
    assert TenantContext(tenant_id=None, platform_admin=True).validated().platform_admin
    with pytest.raises(InvalidTenantContext):
        TenantContext(
            tenant_id="a0b1c2d3-e4f5-4678-9012-123456789abc",
            platform_admin=True,
        ).validated()


@pytest.mark.asyncio
async def test_tenant_transaction_fails_closed_without_database():
    database = TenantDatabase("postgresql://user:pass@localhost/gmai")
    with pytest.raises(TenantDatabaseUnavailable):
        async with database.tenant_transaction(
            TenantContext(tenant_id="a0b1c2d3-e4f5-4678-9012-123456789abc")
        ):
            pass


@pytest.mark.asyncio
async def test_tenant_transaction_maps_pool_connection_loss_to_unavailable():
    import asyncpg

    class BrokenAcquire:
        async def __aenter__(self):
            raise asyncpg.PostgresConnectionError("connection lost")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class BrokenPool:
        def acquire(self):
            return BrokenAcquire()

    database = TenantDatabase("postgresql://user:pass@localhost/gmai")
    database._pool = BrokenPool()

    with pytest.raises(TenantDatabaseUnavailable, match="connection was lost"):
        async with database.tenant_transaction(
            TenantContext(tenant_id="a0b1c2d3-e4f5-4678-9012-123456789abc")
        ):
            pass
