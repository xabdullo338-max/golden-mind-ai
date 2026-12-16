import pytest
from uuid import uuid4

from app.tenant_db import TenantContext
from app.tenant_worker_leases import TenantWorkerLeaseService, WorkerLeaseError

TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
BOT = str(uuid4())


class FakeConnection:
    def __init__(self):
        self.eligible = True
        self.lease = None

    async def fetchrow(self, query, *args):
        sql = " ".join(query.split())
        if "FROM bot_instances b" in sql:
            return {"id": BOT, "mode": "TESTNET"} if self.eligible else None
        if sql.startswith("INSERT INTO worker_leases"):
            if self.lease and self.lease["expires"] and self.lease["executor"] != args[2]:
                return None
            self.lease = {"bot": args[1], "executor": args[2], "hash": args[4], "expires": True}
            return {"bot_id": args[1], "executor_id": args[2], "runtime_mode": args[3], "lease_expires_at": "future"}
        if sql.startswith("UPDATE worker_leases"):
            if self.lease and self.lease["bot"] == args[0] and self.lease["executor"] == args[1] and self.lease["hash"] == args[2]:
                return {"bot_id": args[0]}
            return None
        if sql.startswith("DELETE FROM worker_leases"):
            if self.lease and self.lease["bot"] == args[0] and self.lease["executor"] == args[1] and self.lease["hash"] == args[2]:
                self.lease = None
                return {"bot_id": args[0]}
            return None
        return None

    async def execute(self, query, *args):
        return "INSERT 0 1"


class FakeDatabase:
    def __init__(self):
        self.connection = FakeConnection()

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def tenant_transaction(self, context):
        yield self.connection


@pytest.fixture
def service():
    db = FakeDatabase()
    return TenantWorkerLeaseService(db), db


@pytest.mark.asyncio
async def test_worker_lease_claim_heartbeat_and_release(service):
    api, db = service
    lease = await api.claim(
        context=TenantContext(TENANT), bot_id=BOT,
        executor_id="local-device-1", runtime_mode="LOCAL",
    )
    assert lease.lease_token
    assert db.connection.lease["hash"] != lease.lease_token
    assert await api.heartbeat(
        context=TenantContext(TENANT), bot_id=BOT,
        executor_id="local-device-1", lease_token=lease.lease_token,
    )
    assert await api.release(
        context=TenantContext(TENANT), bot_id=BOT,
        executor_id="local-device-1", lease_token=lease.lease_token,
    )


@pytest.mark.asyncio
async def test_worker_lease_rejects_unverified_or_stopped_bot(service):
    api, db = service
    db.connection.eligible = False
    with pytest.raises(WorkerLeaseError, match="not eligible"):
        await api.claim(
            context=TenantContext(TENANT), bot_id=BOT,
            executor_id="server-worker-1", runtime_mode="SERVER",
        )


@pytest.mark.asyncio
async def test_worker_lease_rejects_invalid_ttl_and_platform_context(service):
    api, _ = service
    with pytest.raises(WorkerLeaseError, match="TTL"):
        await api.claim(
            context=TenantContext(TENANT), bot_id=BOT,
            executor_id="server-worker-1", runtime_mode="SERVER",
            ttl_seconds=5,
        )
    with pytest.raises(WorkerLeaseError, match="Tenant context"):
        await api.claim(
            context=TenantContext(None, platform_admin=True), bot_id=BOT,
            executor_id="server-worker-1", runtime_mode="SERVER",
        )
