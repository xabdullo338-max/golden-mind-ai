import pytest

from app.account_manager import AccountManager
from app.brokers.base import BrokerAccount, BrokerAdapter
from app.journal import TradingJournal
from app.portfolio_state import PortfolioStateManager
from app.recovery import BrokerRecovery
from app.reconnect_policy import ReconnectPolicy


class FakeBroker(BrokerAdapter):
    def __init__(self, fail_orders: bool = False):
        self.account = BrokerAccount("A", "TEST", "PAPER")
        self.fail_orders = fail_orders

    async def get_balance(self):
        return {"USD": 1000}

    async def get_positions(self):
        return [{"asset": "BTC", "quantity": 0.25}]

    async def get_open_orders(self, symbol=None):
        if self.fail_orders:
            raise RuntimeError("broker unavailable")
        return [{"symbol": "BTCUSDT", "status": "NEW"}]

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

    async def place_order(self, symbol, side, quantity, order_type="MARKET", **kwargs):
        return {"status": "PAPER"}

    async def cancel_order(self, symbol, order_id):
        return {"status": "CANCELED"}


@pytest.mark.asyncio
async def test_recovery_reconciles_and_confirms_state(tmp_path):
    accounts = AccountManager()
    accounts.register(FakeBroker())
    state = PortfolioStateManager()
    journal = TradingJournal(str(tmp_path / "journal.db"))

    result = await BrokerRecovery(accounts, state, journal).recover_account("A")

    assert result.confirmed is True
    assert state.is_confirmed("A") is True
    recovered = state.get("A")
    assert recovered is not None
    assert recovered.balances == {"USD": 1000.0}
    assert recovered.positions == {"BTC": 0.25}
    assert recovered.open_orders == [{"symbol": "BTCUSDT", "status": "NEW"}]


@pytest.mark.asyncio
async def test_recovery_marks_state_unconfirmed_on_open_order_failure(tmp_path):
    accounts = AccountManager()
    accounts.register(FakeBroker(fail_orders=True))
    state = PortfolioStateManager()
    journal = TradingJournal(str(tmp_path / "journal.db"))

    result = await BrokerRecovery(accounts, state, journal).recover_account("A")

    assert result.confirmed is False
    assert state.is_confirmed("A") is False


def test_backoff_is_bounded():
    policy = ReconnectPolicy(max_attempts=10, base_delay_seconds=1, max_delay_seconds=8)
    assert policy.delay(1) == 1
    assert policy.delay(4) == 8
    assert policy.delay(10) == 8

from app.recovery import BrokerRecovery


def test_protective_oco_recovery_requires_both_active_sell_legs():
    positions = [{"asset": "BTC", "quantity": 0.25}]
    active = [{
        "listClientOrderId": "GMAI-OCO-BTCUSDT-TEST",
        "listStatusType": "EXECUTING",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": "0.25",
             "clientOrderId": "GMAI-OCO-BTCUSDT-TP"},
            {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_LOSS", "origQty": "0.25",
             "clientOrderId": "GMAI-OCO-BTCUSDT-SL"},
        ],
    }]
    assert BrokerRecovery._validate_protective_oco_state(positions, active) == (True, "")


def test_protective_oco_recovery_freezes_missing_protection():
    positions = [{"asset": "BTC", "quantity": 0.25}]
    active = [{
        "listStatusType": "EXECUTING",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": "0.25"},
        ],
    }]
    ok, reason = BrokerRecovery._validate_protective_oco_state(positions, active)
    assert ok is False
    assert "BTCUSDT" in reason


def test_protective_oco_recovery_ignores_completed_lists():
    positions = [{"asset": "BTC", "quantity": 0.25}]
    completed = [{
        "listStatusType": "ALL_DONE",
        "orders": [
            {"symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT_MAKER", "origQty": "0.25"},
            {"symbol": "BTCUSDT", "side": "SELL", "type": "STOP_LOSS", "origQty": "0.25"},
        ],
    }]
    ok, reason = BrokerRecovery._validate_protective_oco_state(positions, completed)
    assert ok is False
    assert "BTCUSDT" in reason


@pytest.mark.asyncio
async def test_successful_recovery_clears_account_freeze(tmp_path):
    accounts = AccountManager()
    accounts.register(FakeBroker())
    state = PortfolioStateManager()
    journal = TradingJournal(str(tmp_path / "journal.db"))
    from app.event_bus import EventBus
    from app.kill_switch import KillSwitch, EmergencySafetySystem

    kill_switch = KillSwitch()
    emergency = EmergencySafetySystem(accounts, kill_switch, EventBus())
    await emergency.freeze_account("A", "transient recovery failure")
    assert emergency.is_frozen("A") is True

    result = await BrokerRecovery(
        accounts,
        state,
        journal,
        emergency=emergency,
    ).recover_account("A")

    assert result.confirmed is True
    assert emergency.is_frozen("A") is False
