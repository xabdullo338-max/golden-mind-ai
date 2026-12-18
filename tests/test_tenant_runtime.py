import pytest

from app.tenant_runtime import RuntimeState, TenantRuntimeRegistry


class FakeRuntime:
    def __init__(self):
        self.started = 0
        self.stopped = 0

    async def start(self):
        self.started += 1

    async def stop(self):
        self.stopped += 1


@pytest.mark.asyncio
async def test_runtime_is_disabled_by_default_and_requires_server_factory():
    registry = TenantRuntimeRegistry()
    item = registry.register(
        account_ref="acct-1", tenant_id="tenant-a", owner_username="alice",
        broker="BINANCE", mode="TESTNET",
    )
    assert item["state"] == RuntimeState.DISABLED.value
    with pytest.raises(RuntimeError, match="not configured"):
        await registry.start("acct-1", tenant_id="tenant-a", owner_username="alice")
    assert registry.snapshot(
        "acct-1", tenant_id="tenant-a", owner_username="alice"
    )["state"] == RuntimeState.DISABLED.value


@pytest.mark.asyncio
async def test_runtime_isolated_to_owner_and_can_be_stopped():
    created = []

    async def factory(account):
        runtime = FakeRuntime()
        created.append((account, runtime))
        return runtime

    registry = TenantRuntimeRegistry(factory)
    registry.register(
        account_ref="acct-2", tenant_id="tenant-a", owner_username="alice",
        broker="BINANCE", mode="PAPER",
    )
    with pytest.raises(PermissionError, match="not owned"):
        await registry.start("acct-2", tenant_id="tenant-a", owner_username="mallory")

    started = await registry.start(
        "acct-2", tenant_id="tenant-a", owner_username="alice"
    )
    assert started["state"] == RuntimeState.RUNNING.value
    assert len(created) == 1
    assert created[0][0].account_ref == "acct-2"
    assert created[0][1].started == 1

    stopped = await registry.stop(
        "acct-2", tenant_id="tenant-a", owner_username="alice"
    )
    assert stopped["state"] == RuntimeState.DISABLED.value
    assert created[0][1].stopped == 1


@pytest.mark.asyncio
async def test_revoke_stops_runtime_and_prevents_restart():
    created = []

    async def factory(account):
        runtime = FakeRuntime()
        created.append(runtime)
        return runtime

    registry = TenantRuntimeRegistry(factory)
    registry.register(
        account_ref="acct-3", tenant_id="tenant-b", owner_username="bob",
        broker="IBKR", mode="DEMO",
    )
    await registry.start("acct-3", tenant_id="tenant-b", owner_username="bob")
    revoked = await registry.revoke(
        "acct-3", tenant_id="tenant-b", owner_username="bob"
    )
    assert revoked["state"] == RuntimeState.REVOKED.value
    assert created[0].stopped == 1
    with pytest.raises(RuntimeError, match="revoked"):
        await registry.start("acct-3", tenant_id="tenant-b", owner_username="bob")


def test_runtime_registry_rejects_live_and_invalid_brokers():
    registry = TenantRuntimeRegistry()
    with pytest.raises(ValueError, match="PAPER, TESTNET, or DEMO"):
        registry.register(
            account_ref="live-1", tenant_id="tenant-a", owner_username="alice",
            broker="BINANCE", mode="LIVE",
        )
    with pytest.raises(ValueError, match="BINANCE or IBKR"):
        registry.register(
            account_ref="bad-1", tenant_id="tenant-a", owner_username="alice",
            broker="UNKNOWN", mode="PAPER",
        )


def test_list_owned_never_includes_other_users_accounts():
    registry = TenantRuntimeRegistry()
    for ref, tenant, owner in (
        ("a", "tenant-a", "alice"),
        ("b", "tenant-a", "bob"),
        ("c", "tenant-b", "alice"),
    ):
        registry.register(
            account_ref=ref, tenant_id=tenant, owner_username=owner,
            broker="BINANCE", mode="PAPER",
        )
    rows = registry.list_owned(tenant_id="tenant-a", owner_username="alice")
    assert [row["account_ref"] for row in rows] == ["a"]



@pytest.mark.asyncio
async def test_ensure_registered_is_idempotent_and_does_not_start_runtime():
    registry = TenantRuntimeRegistry()
    args = dict(
        account_ref="stored-1", tenant_id="tenant-x", owner_username="eve",
        broker="BINANCE", mode="TESTNET",
    )
    first = registry.ensure_registered(**args)
    second = registry.ensure_registered(**args)
    assert first["state"] == second["state"] == RuntimeState.DISABLED.value
    assert len(registry.list_owned(tenant_id="tenant-x", owner_username="eve")) == 1


def test_ensure_registered_rejects_changed_owner_or_broker_metadata():
    registry = TenantRuntimeRegistry()
    registry.ensure_registered(
        account_ref="stored-2", tenant_id="tenant-x", owner_username="eve",
        broker="BINANCE", mode="PAPER",
    )
    with pytest.raises(PermissionError, match="metadata"):
        registry.ensure_registered(
            account_ref="stored-2", tenant_id="tenant-x", owner_username="mallory",
            broker="BINANCE", mode="PAPER",
        )


@pytest.mark.asyncio
async def test_sync_owned_accounts_registers_stored_and_revokes_revoked():
    registry = TenantRuntimeRegistry()
    items = await registry.sync_owned_accounts(
        [
            {"account_ref": "s1", "status": "stored", "broker": "BINANCE", "mode": "PAPER"},
            {"account_ref": "s2", "status": "revoked", "broker": "IBKR", "mode": "DEMO"},
        ],
        tenant_id="tenant-x", owner_username="eve",
    )
    assert [item["account_ref"] for item in items] == ["s1"]
    assert items[0]["state"] == RuntimeState.DISABLED.value


@pytest.mark.asyncio
async def test_sync_revoked_account_stops_existing_runtime():
    created = []

    async def factory(account):
        runtime = FakeRuntime()
        created.append(runtime)
        return runtime

    registry = TenantRuntimeRegistry(factory)
    registry.register(
        account_ref="revoked-1", tenant_id="tenant-z", owner_username="zoe",
        broker="BINANCE", mode="TESTNET",
    )
    await registry.start(
        "revoked-1", tenant_id="tenant-z", owner_username="zoe"
    )
    snapshots = await registry.sync_owned_accounts(
        [{"account_ref": "revoked-1", "status": "revoked",
          "broker": "BINANCE", "mode": "TESTNET"}],
        tenant_id="tenant-z", owner_username="zoe",
    )
    assert snapshots[0]["state"] == RuntimeState.REVOKED.value
    assert created[0].stopped == 1
