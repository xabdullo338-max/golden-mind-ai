import pytest

from app.account_freezes import AccountFreezeStore
from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.kill_switch import EmergencySafetySystem, KillSwitch
from app.order_models import OrderRequest, OrderSide
from app.order_router import OrderRouter


class AcceptedAdapter(BrokerAdapter):
    def __init__(self):
        self.account = BrokerAccount("A", "BINANCE", "TESTNET")
        self.place_calls = 0

    async def get_balance(self):
        return {"USDT": 1000.0}

    async def get_positions(self):
        return []

    async def get_open_orders(self):
        return []

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        self.place_calls += 1
        return {"status": "NEW", "orderId": "1001"}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


def test_account_freeze_survives_store_recreation(tmp_path):
    path = str(tmp_path / "safety.db")
    first = AccountFreezeStore(path)
    first.freeze("A", "unknown broker outcome")

    restarted = AccountFreezeStore(path)
    assert restarted.is_frozen("A")
    assert restarted.get_reason("A") == "unknown broker outcome"

    restarted.unfreeze("A")
    assert not AccountFreezeStore(path).is_frozen("A")


@pytest.mark.asyncio
async def test_router_blocks_account_from_durable_freeze_after_restart(tmp_path):
    path = str(tmp_path / "safety.db")
    AccountFreezeStore(path).freeze("A", "manual reconciliation required")
    store_after_restart = AccountFreezeStore(path)
    adapter = AcceptedAdapter()
    accounts = AccountManager()
    accounts.register(adapter)
    router = OrderRouter(accounts, account_freezes=store_after_restart)

    with pytest.raises(RuntimeError, match="durably frozen"):
        await router.route(
            "A", OrderRequest("blocked-after-restart", "BTCUSDT", OrderSide.BUY, 0.01)
        )
    assert adapter.place_calls == 0


@pytest.mark.asyncio
async def test_emergency_recovery_clears_durable_freeze_only_after_confirmation(tmp_path):
    store = AccountFreezeStore(str(tmp_path / "safety.db"))
    store.freeze("A", "broker outcome unknown")
    accounts = AccountManager()
    accounts.register(AcceptedAdapter())
    kill = KillSwitch()
    kill.disable_account("A")
    safety = EmergencySafetySystem(accounts, kill, account_freezes=store)

    assert store.is_frozen("A")
    await safety.recover_account("A", reason="broker state reconciled")

    assert not store.is_frozen("A")
    assert not safety.is_frozen("A")


@pytest.mark.asyncio
async def test_pending_store_failure_writes_independent_durable_freeze(tmp_path):
    class BrokenPendingStore:
        def mark(self, order):
            raise OSError("pending database unavailable")

        def list_account(self, account_id, broker):
            return []

    class FailingCoordinator:
        async def submitted(self, **kwargs):
            raise RuntimeError("journal database unavailable")

    path = str(tmp_path / "independent-safety.db")
    durable = AccountFreezeStore(path)
    adapter = AcceptedAdapter()
    accounts = AccountManager()
    accounts.register(adapter)
    router = OrderRouter(
        accounts,
        kill_switch=KillSwitch(),
        pending_orders=BrokenPendingStore(),
        account_freezes=durable,
        execution_coordinator=FailingCoordinator(),
    )

    with pytest.raises(RuntimeError, match="account disabled"):
        await router.route(
            "A", OrderRequest("accepted-freeze-001", "BTCUSDT", OrderSide.BUY, 0.01)
        )

    assert durable.is_frozen("A")
    restarted_router = OrderRouter(
        accounts, account_freezes=AccountFreezeStore(path)
    )
    with pytest.raises(RuntimeError, match="durably frozen"):
        await restarted_router.route(
            "A", OrderRequest("new-after-restart", "BTCUSDT", OrderSide.BUY, 0.01)
        )
    assert adapter.place_calls == 1


@pytest.mark.asyncio
async def test_broker_recovery_does_not_clear_manual_freeze_after_persistence_failure(tmp_path):
    store = AccountFreezeStore(str(tmp_path / "manual-freeze.db"))
    store.freeze("A", "accepted order could not be durably recorded", manual_clear_required=True)
    accounts = AccountManager()
    accounts.register(AcceptedAdapter())
    kill = KillSwitch()
    kill.disable_account("A")
    safety = EmergencySafetySystem(accounts, kill, account_freezes=store)

    await safety.recover_account("A", reason="ordinary broker snapshot reconciled")

    assert store.is_frozen("A")
    assert store.requires_manual_clear("A")
    assert safety.is_frozen("A")
