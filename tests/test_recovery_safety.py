import pytest

from app.account_manager import AccountManager
from app.binance_execution_bridge import BinanceExecutionBridge
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.execution_coordinator import ExecutionCoordinator
from app.event_bus import EventBus
from app.execution_ledger import ExecutionLedger
from app.journal import TradingJournal
from app.order_lifecycle import OrderLifecycle, OrderStatus, OrderUpdate
from app.portfolio_state import PortfolioStateManager
from app.position_engine import PositionEngine
from app.recovery import BrokerRecovery, RecoveryPhase


class RecoveryAdapter(BrokerAdapter):
    def __init__(self, account_id="A"):
        self.account = BrokerAccount(account_id, "TEST", "TESTNET")
        self.fail_recovery = False

    async def get_balance(self):
        if self.fail_recovery:
            raise RuntimeError("broker unavailable")
        return {"USDT": 997.0}

    async def get_positions(self):
        if self.fail_recovery:
            raise RuntimeError("broker unavailable")
        return []

    async def get_open_orders(self):
        if self.fail_recovery:
            raise RuntimeError("broker unavailable")
        return []

    async def get_trade_history(self, symbol, limit=1000):
        if self.fail_recovery:
            raise RuntimeError("broker unavailable")
        return []

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        return {"status": "FILLED", "symbol": symbol, "side": side, "executedQty": quantity}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


class DummyJournal:
    def record(self, *args, **kwargs):
        return None


class PendingRecoveryAdapter(RecoveryAdapter):
    def __init__(self, account_id="A"):
        super().__init__(account_id)
        self.lookup_count = 0

    async def get_order_by_client_id(self, symbol, client_order_id):
        self.lookup_count += 1
        return {
            "clientOrderId": client_order_id,
            "orderId": "B-77",
            "symbol": symbol,
            "side": "BUY",
            "status": "FILLED",
            "origQty": 0.01,
            "executedQty": 0.01,
            "avgPrice": 50000.0,
        }


def build_bridge():
    accounts = AccountManager()
    adapter = RecoveryAdapter()
    accounts.register(adapter)

    state = PortfolioStateManager()
    state.reconcile("A", "TEST", {"USDT": 1000.0}, [])

    recovery = BrokerRecovery(accounts, state, DummyJournal())
    coordinator = ExecutionCoordinator(
        OrderLifecycle(),
        TradingJournal(":memory:"),
        EventBus(),
        positions=PositionEngine(),
        execution_ledger=ExecutionLedger(),
    )
    bridge = BinanceExecutionBridge(
        "A",
        coordinator,
        portfolio_state=state,
        recovery=recovery,
    )
    return bridge, adapter, state


@pytest.mark.asyncio
async def test_pending_unknown_order_is_resolved_from_broker_truth_without_duplicate_fill():
    accounts = AccountManager()
    adapter = PendingRecoveryAdapter()
    accounts.register(adapter)
    state = PortfolioStateManager()
    state.mark_unconfirmed("A", "TEST")

    lifecycle = OrderLifecycle()
    coordinator = ExecutionCoordinator(
        lifecycle,
        TradingJournal(":memory:"),
        EventBus(),
        positions=PositionEngine(),
        execution_ledger=ExecutionLedger(),
    )
    from app.pending_orders import PendingOrder, PendingOrderStore

    pending = PendingOrderStore(":memory:")
    pending.mark(PendingOrder(
        broker="TEST",
        account_id="A",
        client_order_id="GMAI-UNKNOWN-1",
        symbol="BTCUSDT",
        side="BUY",
        quantity=0.01,
    ))
    recovery = BrokerRecovery(
        accounts,
        state,
        DummyJournal(),
        lifecycle=lifecycle,
        pending_orders=pending,
        execution_coordinator=coordinator,
    )

    result = await recovery.recover_account("A")

    assert result.confirmed is True
    assert pending.list_account("A", "TEST") == []
    recovered = lifecycle.get("GMAI-UNKNOWN-1", "A", "TEST")
    assert recovered is not None
    assert recovered.status.value == "FILLED"
    assert recovered.executed_quantity == pytest.approx(0.01)
    assert recovered.broker_order_id == "B-77"
    assert adapter.lookup_count == 1

    # A repeated broker update must remain idempotent and must not create
    # another execution delta.
    await coordinator.broker_update(recovered)
    assert lifecycle.get("GMAI-UNKNOWN-1", "A", "TEST").executed_quantity == pytest.approx(0.01)


@pytest.mark.asyncio
async def test_disconnect_blocks_until_successful_recovery():
    bridge, adapter, state = build_bridge()

    bridge.mark_disconnected()
    assert not state.is_confirmed("A")

    recovered = await bridge.mark_reconnected_and_recover()

    assert recovered is True
    assert state.is_confirmed("A")
    assert state.get("A").balances == {"USDT": 997.0}


@pytest.mark.asyncio
async def test_failed_recovery_keeps_state_unconfirmed():
    bridge, adapter, state = build_bridge()

    bridge.mark_disconnected()
    adapter.fail_recovery = True

    recovered = await bridge.mark_reconnected_and_recover()

    assert recovered is False
    assert not state.is_confirmed("A")


@pytest.mark.asyncio
async def test_recovery_requires_broker_truth_not_stale_local_state():
    bridge, adapter, state = build_bridge()

    state.mark_unconfirmed("A", "TEST")
    adapter.fail_recovery = True

    failed = await bridge.mark_reconnected_and_recover()
    assert failed is False
    assert not state.is_confirmed("A")

    adapter.fail_recovery = False
    successful = await bridge.mark_reconnected_and_recover()
    assert successful is True
    assert state.is_confirmed("A")

@pytest.mark.asyncio
async def test_recovery_phase_transitions_to_confirmed():
    bridge, adapter, state = build_bridge()
    recovery = bridge.recovery
    assert recovery.phase("A") is RecoveryPhase.IDLE
    result = await recovery.recover_account("A")
    assert result.confirmed is True
    assert recovery.phase("A") is RecoveryPhase.CONFIRMED


@pytest.mark.asyncio
async def test_recovery_phase_transitions_to_failed():
    bridge, adapter, state = build_bridge()
    recovery = bridge.recovery
    adapter.fail_recovery = True
    result = await recovery.recover_account("A")
    assert result.confirmed is False
    assert recovery.phase("A") is RecoveryPhase.FAILED


class PositionRecoveryAdapter(RecoveryAdapter):
    def __init__(self, account_id="A"):
        super().__init__(account_id)
        self.account = BrokerAccount(account_id, "TEST", "TESTNET")
        self.position = [{"asset": "BTC", "quantity": 0.25}]

    async def get_positions(self):
        return list(self.position)

    async def get_trade_history(self, symbol, limit=1000):
        if symbol.upper() != "BTCUSDT":
            return []
        return [{
            "symbol": "BTCUSDT",
            "side": "BUY",
            "qty": 0.25,
            "price": 40000.0,
            "commission": 0.0,
            "commissionAsset": "USDT",
            "time": 1,
            "id": 1,
            "isBuyer": True,
        }]


@pytest.mark.asyncio
async def test_recovery_reconstructs_position_from_broker_trade_history():
    accounts = AccountManager()
    adapter = PositionRecoveryAdapter()
    accounts.register(adapter)
    state = PortfolioStateManager()
    journal = TradingJournal(":memory:")
    positions = PositionEngine()

    recovery = BrokerRecovery(accounts, state, journal, positions=positions)
    result = await recovery.recover_account("A")

    assert result.confirmed is True
    recovered = positions.snapshot("A")
    assert len(recovered) == 1
    assert recovered[0].symbol == "BTCUSDT"
    assert recovered[0].quantity == pytest.approx(0.25)
    assert recovered[0].average_entry == pytest.approx(40000.0)


class IncompletePositionHistoryAdapter(PositionRecoveryAdapter):
    async def get_trade_history(self, symbol, limit=1000):
        return []


@pytest.mark.asyncio
async def test_paper_recovery_does_not_require_broker_protective_oco():
    class PaperPositionAdapter(RecoveryAdapter):
        def __init__(self, account_id="A"):
            super().__init__(account_id)
            self.account = BrokerAccount(account_id, "BINANCE", "PAPER")
            self.position = [{"asset": "BTC", "quantity": 0.25}]

        async def get_positions(self):
            return list(self.position)

        async def hydrate_positions(self, position_engine, account_id, positions):
            for position in positions:
                position_engine.hydrate(
                    account_id,
                    f"{position['asset']}USDT",
                    float(position["quantity"]),
                    40000.0,
                    0.0,
                )
            return True

        async def get_protective_order_lists(self):
            return []

    accounts = AccountManager()
    adapter = PaperPositionAdapter()
    accounts.register(adapter)
    state = PortfolioStateManager()
    recovery = BrokerRecovery(accounts, state, DummyJournal(), positions=PositionEngine())

    result = await recovery.recover_account("A")

    assert result.confirmed is True
    assert state.is_confirmed("A")


@pytest.mark.asyncio
async def test_recovery_freezes_when_position_history_cannot_prove_broker_quantity():
    accounts = AccountManager()
    adapter = IncompletePositionHistoryAdapter()
    accounts.register(adapter)
    state = PortfolioStateManager()
    journal = TradingJournal(":memory:")
    positions = PositionEngine()

    recovery = BrokerRecovery(accounts, state, journal, positions=positions)
    result = await recovery.recover_account("A")

    assert result.confirmed is False
    assert "position history is incomplete" in result.reason
    assert state.is_confirmed("A") is False



def test_recovery_rejects_positive_position_without_active_protective_oco():
    positions = [{"asset": "BTC", "quantity": 0.01}]
    assert BrokerRecovery._validate_protective_oco_state(positions, []) == (
        False,
        "active protective OCO missing for BTCUSDT",
    )


def test_recovery_accepts_matching_active_protective_oco():
    positions = [{"asset": "BTC", "quantity": 0.01}]
    protective = [{
        "orderListId": 77,
        "listClientOrderId": "GMAI-OCO-BTCUSDT-123",
        "listStatusType": "EXECUTING",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": 0.01,
             "clientOrderId": "GMAI-OCO-BTCUSDT-TP"},
            {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_LOSS", "origQty": 0.01,
             "clientOrderId": "GMAI-OCO-BTCUSDT-SL"},
        ],
    }]
    assert BrokerRecovery._validate_protective_oco_state(positions, protective) == (True, "")


def test_recovery_rejects_oco_that_protects_less_than_position_quantity():
    positions = [{"asset": "BTC", "quantity": 0.01}]
    protective = [{
        "orderListId": 78,
        "listStatusType": "EXECUTING",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": 0.005},
            {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_LOSS", "origQty": 0.005},
        ],
    }]
    ok, reason = BrokerRecovery._validate_protective_oco_state(positions, protective)
    assert ok is False
    assert reason == "active protective OCO missing for BTCUSDT"

def test_recovery_execution_reconciliation_matches_filled_order():
    orders = [{
        "clientOrderId": "GMAI-9003",
        "orderId": "9003",
        "symbol": "AAPL",
        "executedQty": 1.0,
    }]
    executions = [{
        "clientOrderId": "GMAI-9003",
        "brokerOrderId": "9003",
        "symbol": "AAPL",
        "quantity": 1.0,
    }]
    assert BrokerRecovery._validate_order_executions(orders, executions) == (True, "")


def test_recovery_freezes_on_execution_order_mismatch():
    orders = [{
        "clientOrderId": "GMAI-9004",
        "orderId": "9004",
        "symbol": "AAPL",
        "executedQty": 1.0,
    }]
    executions = [{
        "clientOrderId": "GMAI-9004",
        "brokerOrderId": "9004",
        "symbol": "AAPL",
        "quantity": 0.4,
    }]
    ok, reason = BrokerRecovery._validate_order_executions(orders, executions)
    assert ok is False
    assert "execution mismatch" in reason

@pytest.mark.asyncio
async def test_recovery_retains_broker_execution_facts():
    accounts = AccountManager()
    adapter = RecoveryAdapter()
    accounts.register(adapter)
    state = PortfolioStateManager()
    journal = TradingJournal(":memory:")

    async def trades():
        return [{
            "executionId": "E-1",
            "clientOrderId": "",
            "brokerOrderId": "",
            "symbol": "AAPL",
            "side": "BUY",
            "quantity": 1.0,
            "price": 210.0,
        }]

    adapter.get_account_trades = trades
    recovery = BrokerRecovery(accounts, state, journal)
    result = await recovery.recover_account("A")

    assert result.confirmed is True
    assert result.broker_executions == [{
        "executionId": "E-1",
        "clientOrderId": "",
        "brokerOrderId": "",
        "symbol": "AAPL",
        "side": "BUY",
        "quantity": 1.0,
        "price": 210.0,
    }]
    assert state.get("A").executions == result.broker_executions


def test_recovery_does_not_accept_unowned_manual_oco():
    positions = [{"asset": "BTC", "quantity": 0.01}]
    protective = [{
        "orderListId": 79,
        "listStatusType": "EXECUTING",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": 0.01,
             "clientOrderId": "MANUAL-TP"},
            {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_LOSS", "origQty": 0.01,
             "clientOrderId": "MANUAL-SL"},
        ],
    }]
    ok, reason = BrokerRecovery._validate_protective_oco_state(positions, protective)
    assert ok is False
    assert reason == "active protective OCO missing for BTCUSDT"


@pytest.mark.asyncio
async def test_failed_recovery_does_not_drop_authoritative_websocket_fill():
    import asyncio

    class FailingAfterSignalAdapter(RecoveryAdapter):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
            self.release_failure = asyncio.Event()

        async def get_balance(self):
            self.started.set()
            await self.release_failure.wait()
            raise RuntimeError("broker snapshot unavailable")

    adapter = FailingAfterSignalAdapter()
    accounts = AccountManager()
    accounts.register(adapter)
    state = PortfolioStateManager()
    positions = PositionEngine()
    lifecycle = OrderLifecycle()
    coordinator = ExecutionCoordinator(
        lifecycle,
        TradingJournal(":memory:"),
        EventBus(),
        positions=positions,
        execution_ledger=ExecutionLedger(),
    )
    recovery = BrokerRecovery(
        accounts,
        state,
        DummyJournal(),
        positions=positions,
        lifecycle=lifecycle,
        execution_coordinator=coordinator,
    )

    task = asyncio.create_task(recovery.recover_account("A"))
    await asyncio.wait_for(adapter.started.wait(), 1.0)
    update = OrderUpdate(
        broker="TEST",
        account_id="A",
        client_order_id="ws-fill-during-failed-recovery",
        status=OrderStatus.FILLED,
        symbol="BTCUSDT",
        side="BUY",
        executed_quantity=0.01,
        average_price=50000.0,
    )
    await coordinator.broker_update(update)
    adapter.release_failure.set()
    result = await task

    assert result.confirmed is False
    assert state.is_confirmed("A") is False
    assert lifecycle.get(update.client_order_id, "A", "TEST") is not None
    assert positions.get("A", "BTCUSDT").quantity == pytest.approx(0.01)
