import pytest
from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.kill_switch import KillSwitch
from app.order_models import OrderRequest, OrderSide
from app.order_router import OrderRouter

class Fake(BrokerAdapter):
    def __init__(self, account_id):
        self.account = BrokerAccount(account_id, "TEST", "PAPER")
    async def get_balance(self): return {"USD": 1000}
    async def get_positions(self): return []
    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        return {"status": "PAPER", "account_id": self.account.account_id}
    async def cancel_order(self, symbol, order_id): return {"status": "CANCELLED"}

@pytest.mark.asyncio
async def test_router_blocks_killed_account():
    manager = AccountManager()
    manager.register(Fake("A"))
    kill = KillSwitch()
    kill.disable_account("A")
    router = OrderRouter(manager, kill)
    with pytest.raises(RuntimeError):
        await router.route("A", OrderRequest("x", "BTCUSDT", OrderSide.BUY, 0.01))

@pytest.mark.asyncio
async def test_router_broadcast_is_disabled_to_prevent_cross_account_orders():
    manager = AccountManager()
    first = Fake("A")
    second = Fake("B")
    manager.register(first)
    manager.register(second)
    router = OrderRouter(manager)
    order = OrderRequest("broadcast-blocked", "BTCUSDT", OrderSide.BUY, 0.01)

    with pytest.raises(RuntimeError, match="Broadcast orders are disabled"):
        await router.broadcast(order)



@pytest.mark.asyncio
async def test_router_passes_tenant_identity_to_account_ownership_guard():
    manager = AccountManager()
    adapter = Fake("TENANT-A")
    manager.register(adapter, tenant_id="tenant-a", owner_username="alice")
    router = OrderRouter(manager)
    order = OrderRequest("router-owner-001", "BTCUSDT", OrderSide.BUY, 0.01)

    with pytest.raises(PermissionError, match="not owned"):
        await router.route(
            "TENANT-A", order, tenant_id="tenant-a", owner_username="mallory"
        )
    with pytest.raises(PermissionError, match="not owned"):
        await router.route("TENANT-A", order)

    result = await router.route(
        "TENANT-A",
        OrderRequest("router-owner-002", "BTCUSDT", OrderSide.BUY, 0.01),
        tenant_id="tenant-a",
        owner_username="alice",
    )
    assert result["account_id"] == "TENANT-A"

@pytest.mark.asyncio
async def test_router_installs_only_the_selected_accounts_risk_profile():
    from app.tenant_runtime import TenantRiskConfig
    from app.risk_engine import RiskEngine

    manager = AccountManager()
    profile = TenantRiskConfig(max_total_exposure_pct=12.0)
    manager.register(
        Fake("TENANT-RISK"), tenant_id="tenant-a",
        owner_username="alice", risk_config=profile,
    )
    engine = RiskEngine()
    router = OrderRouter(manager, risk_engine=engine)
    with pytest.raises(RuntimeError, match="risk snapshot"):
        await router.route(
            "TENANT-RISK",
            OrderRequest(
                "tenant-risk-route-001", "BTCUSDT", OrderSide.BUY, 0.01,
                metadata={"current_price": 100.0},
            ),
            tenant_id="tenant-a", owner_username="alice",
        )
    assert engine._account_profiles["TENANT-RISK"] == profile


@pytest.mark.asyncio
async def test_coordinator_failure_after_broker_acceptance_is_not_counted_as_broker_rejection():
    class EmergencySpy:
        def __init__(self):
            self.rejections = []

        async def record_rejection(self, account_id, reason):
            self.rejections.append((account_id, reason))

    class FailingCoordinator:
        async def submitted(self, **kwargs):
            raise RuntimeError("journal database unavailable")

    manager = AccountManager()
    manager.register(Fake("A"))
    emergency = EmergencySpy()
    router = OrderRouter(
        manager,
        emergency=emergency,
        execution_coordinator=FailingCoordinator(),
    )

    with pytest.raises(RuntimeError, match="reconciliation required"):
        await router.route(
            "A", OrderRequest("coordinator-fail-001", "BTCUSDT", OrderSide.BUY, 0.01)
        )

    assert emergency.rejections == []


@pytest.mark.asyncio
async def test_accepted_order_persistence_failure_is_pending_and_retry_is_blocked():
    from app.pending_orders import PendingOrderStore
    from app.order_lifecycle import OrderLifecycle

    class FailingCoordinator:
        async def submitted(self, **kwargs):
            raise RuntimeError("journal database unavailable")

    manager = AccountManager()
    adapter = Fake("A")
    manager.register(adapter)
    pending = PendingOrderStore(":memory:")
    lifecycle = OrderLifecycle()
    router = OrderRouter(
        manager,
        pending_orders=pending,
        lifecycle=lifecycle,
        execution_coordinator=FailingCoordinator(),
    )
    request = OrderRequest(
        "accepted-but-unrecorded-001", "BTCUSDT", OrderSide.BUY, 0.01
    )

    with pytest.raises(RuntimeError, match="reconciliation required"):
        await router.route("A", request)

    unresolved = pending.list_account("A", "TEST")
    assert [item.client_order_id for item in unresolved] == [
        "accepted-but-unrecorded-001"
    ]
    assert lifecycle.has("accepted-but-unrecorded-001", "A", "TEST")

    with pytest.raises(RuntimeError, match="pending reconciliation"):
        await router.route("A", request)

@pytest.mark.asyncio
async def test_pending_store_failure_disables_account_after_broker_acceptance():
    from app.kill_switch import KillSwitch

    class FailingPendingStore:
        def list_account(self, account_id, broker):
            return []

        def mark(self, order):
            raise OSError("pending database unavailable")

    class FailingCoordinator:
        async def submitted(self, **kwargs):
            raise RuntimeError("journal database unavailable")

    manager = AccountManager()
    manager.register(Fake("A"))
    kill = KillSwitch()
    router = OrderRouter(
        manager,
        kill_switch=kill,
        pending_orders=FailingPendingStore(),
        execution_coordinator=FailingCoordinator(),
    )

    with pytest.raises(RuntimeError, match="account disabled"):
        await router.route(
            "A", OrderRequest("pending-store-fail-001", "BTCUSDT", OrderSide.BUY, 0.01)
        )

    assert "A" in kill.account_disabled
    assert manager.accounts["A"].enabled is True

