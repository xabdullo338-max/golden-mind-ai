from contextlib import asynccontextmanager

import pytest

from app.tenant_db import TenantContext
from app.tenant_login import (
    TenantAuthenticationFailed,
    authenticate_tenant_member,
)


USER = "a0b1c2d3-e4f5-4678-9012-123456789abc"
TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
JWT_SECRET = "test-secret-for-golden-mind-ai-auth-tests-32bytes"


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.query = None
        self.args = None

    async def fetchrow(self, query, *args):
        self.query = query
        self.args = args
        return self.row


class FakeDatabase:
    def __init__(self, row):
        self.connection = FakeConnection(row)
        self.context = None

    @asynccontextmanager
    async def tenant_transaction(self, context):
        self.context = context
        yield self.connection


class FakePasswordHash:
    def verify(self, password, encoded):
        return password == "correct-password" and encoded == "encoded-hash"


def member_row(**overrides):
    row = {
        "user_id": USER,
        "password_hash": "encoded-hash",
        "disabled": False,
        "tenant_id": TENANT,
        "role": "trader",
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_tenant_login_requires_active_membership_and_issues_scoped_token(monkeypatch):
    import app.tenant_login as login

    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    monkeypatch.setattr(login, "_password_hash", FakePasswordHash())
    database = FakeDatabase(member_row())

    result = await authenticate_tenant_member(
        database,
        username="Trader",
        password="correct-password",
        tenant_id=TENANT,
    )

    assert result.token_type == "bearer"
    assert result.principal.user_id == USER
    assert result.principal.tenant_id == TENANT
    assert result.principal.role == "trader"
    assert result.principal.allows("trade")
    assert database.context == TenantContext(tenant_id=None, platform_admin=True)
    assert database.connection.args == ("Trader", TENANT)
    assert "tm.status = 'active'" in database.connection.query
    assert "u.disabled = FALSE" in database.connection.query
    assert "t.status = 'active'" in database.connection.query


@pytest.mark.asyncio
async def test_tenant_login_rejects_unknown_membership(monkeypatch):
    import app.tenant_login as login

    monkeypatch.setattr(login, "_password_hash", FakePasswordHash())
    database = FakeDatabase(None)

    with pytest.raises(TenantAuthenticationFailed, match="Invalid username"):
        await authenticate_tenant_member(
            database,
            username="Trader",
            password="correct-password",
            tenant_id=TENANT,
        )


@pytest.mark.asyncio
async def test_tenant_login_rejects_wrong_password(monkeypatch):
    import app.tenant_login as login

    monkeypatch.setattr(login, "_password_hash", FakePasswordHash())
    database = FakeDatabase(member_row())

    with pytest.raises(TenantAuthenticationFailed, match="Invalid username"):
        await authenticate_tenant_member(
            database,
            username="Trader",
            password="wrong-password",
            tenant_id=TENANT,
        )


@pytest.mark.asyncio
async def test_tenant_login_rejects_malformed_tenant_id():
    with pytest.raises(TenantAuthenticationFailed, match="Invalid username"):
        await authenticate_tenant_member(
            FakeDatabase(member_row()),
            username="Trader",
            password="correct-password",
            tenant_id="not-a-uuid",
        )
