import pytest
from app.account_manager import AccountManager
from app.order_models import OrderRequest, OrderSide
from app.brokers.base import BrokerAccount, BrokerAdapter

class FakeAdapter(BrokerAdapter):
    def __init__(self, account_id, broker):
        self.account = BrokerAccount(account_id, broker, "PAPER")
        self.orders = []

    async def get_balance(self):
        return {"USD": 1000.0}

    async def get_positions(self):
        return []

    async def get_open_orders(self):
        return []

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        self.orders.append((symbol, side, quantity, order_type, kwargs))
        return {"status": "PAPER", "account_id": self.account.account_id, "symbol": symbol}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELLED", "order_id": order_id}

@pytest.mark.asyncio
async def test_broadcast_order_is_blocked_to_prevent_cross_account_execution():
    manager = AccountManager()
    a = FakeAdapter("BINANCE-01", "BINANCE")
    b = FakeAdapter("IBKR-01", "IBKR")
    manager.register(a)
    manager.register(b)
    order = OrderRequest("test-001", "BTCUSDT", OrderSide.BUY, 0.01)

    with pytest.raises(RuntimeError, match="Broadcast orders are disabled"):
        await manager.broadcast_order(order)

    assert a.orders == []
    assert b.orders == []


@pytest.mark.asyncio
async def test_targeted_order():
    manager = AccountManager()
    a = FakeAdapter("BINANCE-01", "BINANCE")
    b = FakeAdapter("IBKR-01", "IBKR")
    manager.register(a)
    manager.register(b)
    order = OrderRequest("test-002", "AAPL", OrderSide.BUY, 1)
    result = await manager.order_to("IBKR-01", order)
    assert result["account_id"] == "IBKR-01"
    assert len(a.orders) == 0
    assert len(b.orders) == 1


@pytest.mark.asyncio
async def test_tenant_owned_account_requires_exact_owner_and_tenant():
    manager = AccountManager()
    adapter = FakeAdapter("TENANT-A-BINANCE", "BINANCE")
    manager.register(adapter, tenant_id="tenant-a", owner_username="alice")
    order = OrderRequest("tenant-owned-001", "BTCUSDT", OrderSide.BUY, 0.01)

    with pytest.raises(PermissionError, match="not owned"):
        await manager.order_to(
            "TENANT-A-BINANCE", order,
            tenant_id="tenant-a", owner_username="bob",
        )
    with pytest.raises(PermissionError, match="not owned"):
        await manager.order_to(
            "TENANT-A-BINANCE", order,
            tenant_id="tenant-b", owner_username="alice",
        )
    with pytest.raises(PermissionError, match="not owned"):
        await manager.order_to("TENANT-A-BINANCE", order)

    assert adapter.orders == []


@pytest.mark.asyncio
async def test_tenant_owned_account_accepts_only_matching_principal():
    manager = AccountManager()
    adapter = FakeAdapter("TENANT-A-BINANCE", "BINANCE")
    manager.register(adapter, tenant_id="tenant-a", owner_username="alice")
    order = OrderRequest("tenant-owned-002", "BTCUSDT", OrderSide.BUY, 0.01)

    result = await manager.order_to(
        "TENANT-A-BINANCE", order,
        tenant_id="tenant-a", owner_username="alice",
    )
    assert result["account_id"] == "TENANT-A-BINANCE"
    assert len(adapter.orders) == 1


def test_account_owner_fields_must_be_provided_together():
    manager = AccountManager()
    with pytest.raises(ValueError, match="provided together"):
        manager.register(
            FakeAdapter("INVALID-OWNER", "BINANCE"),
            tenant_id="tenant-a",
        )

def test_managed_account_keeps_its_validated_risk_profile():
    from app.tenant_runtime import TenantRiskConfig

    manager = AccountManager()
    profile = TenantRiskConfig(max_total_exposure_pct=15.0)
    manager.register(
        FakeAdapter("TENANT-RISK", "BINANCE"),
        tenant_id="tenant-risk", owner_username="alice",
        risk_config=profile,
    )
    assert manager.accounts["TENANT-RISK"].risk_config is profile
