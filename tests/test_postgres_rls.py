import os
import uuid

import asyncpg
import pytest


@pytest.mark.asyncio
async def test_postgres_rls_isolation_and_transaction_local_context():
    admin_url = os.getenv("MIGRATION_TEST_ADMIN_URL")
    app_url = os.getenv("MIGRATION_TEST_APP_URL")
    if not admin_url or not app_url:
        pytest.skip("PostgreSQL integration URLs are not configured")

    admin = await asyncpg.connect(admin_url)
    app = await asyncpg.connect(app_url)
    tenant_a, tenant_b = uuid.uuid4(), uuid.uuid4()
    user_id = uuid.uuid4()
    try:
        await admin.execute("INSERT INTO tenants(id,name) VALUES($1,'Tenant A'),($2,'Tenant B')", tenant_a, tenant_b)
        await admin.execute(
            "INSERT INTO users(id,username,password_hash) VALUES($1,$2,'test-hash')",
            user_id, "rls-" + uuid.uuid4().hex,
        )
        await admin.execute(
            "INSERT INTO tenant_memberships(tenant_id,user_id,role) VALUES($1,$3,'trader'),($2,$3,'viewer')",
            tenant_a, tenant_b, user_id,
        )
        async with app.transaction():
            await app.execute("SELECT set_config('app.tenant_id',$1,true)", str(tenant_a))
            await app.execute("SELECT set_config('app.platform_admin','false',true)")
            visible = await app.fetch("SELECT tenant_id FROM tenant_memberships WHERE user_id=$1", user_id)
            assert [row["tenant_id"] for row in visible] == [tenant_a]
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await app.execute(
                    "INSERT INTO tenant_audit_events(tenant_id,event_type,resource_type) VALUES($1,'cross','test')",
                    tenant_b,
                )
        # SET LOCAL must not leak through the pool/connection transaction boundary.
        assert await app.fetchval("SELECT current_setting('app.tenant_id',true)") in (None, "")
        assert await app.fetch("SELECT tenant_id FROM tenant_memberships WHERE user_id=$1", user_id) == []
    finally:
        await app.close()
        await admin.execute("DELETE FROM tenant_memberships WHERE user_id=$1", user_id)
        await admin.execute("DELETE FROM users WHERE id=$1", user_id)
        await admin.execute("DELETE FROM tenants WHERE id=ANY($1::uuid[])", [tenant_a, tenant_b])
        await admin.close()
