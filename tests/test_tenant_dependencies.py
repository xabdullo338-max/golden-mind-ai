from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.tenant_db import TenantContext
from app.tenant_auth import TenantPrincipal
from app.tenant_dependencies import current_tenant_principal, require_tenant_scope


USER = "a0b1c2d3-e4f5-4678-9012-123456789abc"
TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.args = None

    async def fetchrow(self, query, *args):
        self.args = args
        assert "tm.status = 'active'" in query
        assert "u.disabled = FALSE" in query
        assert "t.status = 'active'" in query
        return self.row


class FakeDatabase:
    is_connected = True

    def __init__(self, row):
        self.connection = FakeConnection(row)
        self.context = None
        self.active = False

    @asynccontextmanager
    async def tenant_transaction(self, context):
        self.context = context
        self.active = True
        try:
            yield self.connection
        finally:
            self.active = False


def fake_request(database):
    state = SimpleNamespace()
    app = SimpleNamespace(state=SimpleNamespace(tenant_database=database))
    return SimpleNamespace(app=app, state=state)


@pytest.mark.asyncio
async def test_tenant_dependency_revalidates_membership_and_holds_rls_transaction(monkeypatch):
    import app.tenant_dependencies as deps

    database = FakeDatabase({"role": "viewer"})
    request = fake_request(database)
    monkeypatch.setattr(
        deps,
        "decode_tenant_access_token",
        lambda token: TenantPrincipal(USER, TENANT, "tenant_admin", ("trade",)),
    )
    generator = current_tenant_principal(
        request, HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid")
    )
    principal = await anext(generator)

    assert principal.role == "viewer"
    assert principal.scopes == ("tenant:read", "broker:read", "strategy:read", "bot:read")
    assert database.context == TenantContext(tenant_id=TENANT)
    assert database.active is True
    assert request.state.tenant_connection is database.connection
    assert database.connection.args == (TENANT, USER)

    await generator.aclose()
    assert database.active is False


@pytest.mark.asyncio
async def test_tenant_dependency_rejects_revoked_membership(monkeypatch):
    import app.tenant_dependencies as deps

    database = FakeDatabase(None)
    request = fake_request(database)
    monkeypatch.setattr(
        deps,
        "decode_tenant_access_token",
        lambda token: TenantPrincipal(USER, TENANT, "trader", ("trade",)),
    )
    generator = current_tenant_principal(
        request, HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid")
    )
    with pytest.raises(HTTPException) as error:
        await anext(generator)
    assert error.value.status_code == 401
    assert database.active is False


@pytest.mark.asyncio
async def test_tenant_dependency_rejects_missing_bearer():
    database = FakeDatabase({"role": "trader"})
    generator = current_tenant_principal(fake_request(database), None)
    with pytest.raises(HTTPException) as error:
        await anext(generator)
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_tenant_scope_uses_database_refreshed_role():
    viewer = TenantPrincipal(USER, TENANT, "viewer", ("tenant:read",))
    dependency = require_tenant_scope("trade")
    with pytest.raises(HTTPException) as error:
        await dependency(viewer)
    assert error.value.status_code == 403
