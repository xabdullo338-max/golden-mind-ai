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



def test_tenant_risk_profile_enforces_hard_ceilings_and_order_limits():
    from app.tenant_runtime import TenantRiskConfig

    profile = TenantRiskConfig()
    assert profile.risk_budget(1000) == 2.5
    assert profile.validate_order(balance=1000, notional=200)[0] is True
    assert profile.validate_order(balance=1000, notional=300) == (
        False, "Position exceeds per-account limit"
    )
    assert profile.validate_order(
        balance=1000, notional=100, current_exposure_pct=45
    ) == (False, "Total exposure exceeds per-account limit")
    assert profile.validate_order(
        balance=1000, notional=100, daily_loss_pct=1.5
    ) == (False, "Per-account daily loss limit reached")
    assert profile.validate_order(
        balance=1000, notional=100, open_positions=3
    ) == (False, "Per-account open position limit reached")
    assert profile.validate_order(
        balance=1000, notional=100, consecutive_losses=4
    ) == (False, "Per-account consecutive loss limit reached")
    assert profile.validate_order(
        balance=1000, notional=100, trades_last_hour=100
    ) == (False, "Per-account hourly trade limit reached")
    assert profile.validate_order(balance=float("nan"), notional=100)[0] is False


def test_tenant_risk_profile_cannot_relax_global_safety_limits():
    from app.tenant_runtime import TenantRiskConfig

    with pytest.raises(ValueError, match="daily_loss_limit_pct"):
        TenantRiskConfig(daily_loss_limit_pct=1.6)
    with pytest.raises(ValueError, match="max_total_exposure_pct"):
        TenantRiskConfig(max_total_exposure_pct=50.1)
    with pytest.raises(ValueError, match="max_trades_per_hour"):
        TenantRiskConfig(max_trades_per_hour=101)
    with pytest.raises(ValueError, match="risk_per_trade_pct"):
        TenantRiskConfig(risk_per_trade_pct=0.5)


@pytest.mark.asyncio
async def test_risk_profile_is_account_scoped_and_cannot_change_while_running():
    from app.tenant_runtime import TenantRiskConfig

    seen = []

    async def factory(account):
        seen.append(account)
        return FakeRuntime()

    registry = TenantRuntimeRegistry(factory)
    for ref, owner in (("risk-a", "alice"), ("risk-b", "bob")):
        registry.register(
            account_ref=ref, tenant_id="tenant-risk", owner_username=owner,
            broker="BINANCE", mode="PAPER",
        )
    tighter = TenantRiskConfig(
        risk_per_trade_pct=0.1, max_position_pct=10,
        daily_loss_limit_pct=0.5, max_total_exposure_pct=20,
        max_open_positions=1, max_consecutive_losses=2,
        max_trades_per_hour=20,
    )
    configured = registry.configure_risk(
        "risk-a", tenant_id="tenant-risk", owner_username="alice",
        risk_config=tighter,
    )
    assert configured["risk_config"]["max_total_exposure_pct"] == 20
    assert registry.snapshot(
        "risk-b", tenant_id="tenant-risk", owner_username="bob"
    )["risk_config"]["max_total_exposure_pct"] == 50
    with pytest.raises(PermissionError, match="not owned"):
        registry.configure_risk(
            "risk-a", tenant_id="tenant-risk", owner_username="bob",
            risk_config=tighter,
        )
    await registry.start("risk-a", tenant_id="tenant-risk", owner_username="alice")
    assert seen[0].risk_config == tighter
    with pytest.raises(RuntimeError, match="stop the account runtime"):
        registry.configure_risk(
            "risk-a", tenant_id="tenant-risk", owner_username="alice",
            risk_config=TenantRiskConfig(),
        )



def test_tenant_risk_profile_rejects_boolean_and_non_numeric_values():
    from app.tenant_runtime import TenantRiskConfig

    with pytest.raises(ValueError, match="finite numbers"):
        TenantRiskConfig(risk_per_trade_pct=True)
    with pytest.raises(ValueError, match="max_open_positions"):
        TenantRiskConfig(max_open_positions=1.5)
    with pytest.raises(ValueError, match="max_trades_per_hour"):
        TenantRiskConfig(max_trades_per_hour=True)
    assert TenantRiskConfig().validate_order(
        balance=True, notional=10
    )[0] is False


@pytest.mark.asyncio
async def test_sync_hydrates_persisted_per_account_risk_profiles():
    from app.tenant_runtime import TenantRiskConfig

    registry = TenantRuntimeRegistry()
    profile = TenantRiskConfig(
        risk_per_trade_pct=0.1, max_position_pct=10,
        daily_loss_limit_pct=0.5, max_total_exposure_pct=20,
        max_open_positions=1, max_consecutive_losses=2, max_trades_per_hour=20,
    )
    snapshots = await registry.sync_owned_accounts(
        [{
            "account_ref": "persisted-risk", "status": "stored",
            "broker": "BINANCE", "mode": "TESTNET",
            "risk_config": {
                "risk_per_trade_pct": 0.1, "max_position_pct": 10,
                "daily_loss_limit_pct": 0.5, "max_total_exposure_pct": 20,
                "max_open_positions": 1, "max_consecutive_losses": 2,
                "max_trades_per_hour": 20,
            },
        }],
        tenant_id="tenant-persisted", owner_username="alice",
    )
    assert snapshots[0]["risk_config"]["max_total_exposure_pct"] == 20
    assert registry.snapshot(
        "persisted-risk", tenant_id="tenant-persisted", owner_username="alice"
    )["risk_config"] == profile.__dict__

@pytest.mark.parametrize(
    "counter",
    ["open_positions", "consecutive_losses", "trades_last_hour"],
)
@pytest.mark.parametrize("invalid", [-1, True, 1.5])
def test_tenant_risk_profile_rejects_invalid_order_counters(counter, invalid):
    from app.tenant_runtime import TenantRiskConfig

    profile = TenantRiskConfig()
    allowed, reason = profile.validate_order(
        balance=1000, notional=100, **{counter: invalid}
    )
    assert allowed is False
    assert reason == "Risk counters must be non-negative integers"

