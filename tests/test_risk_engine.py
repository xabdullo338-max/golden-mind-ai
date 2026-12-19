import pytest

from app.order_models import OrderRequest, OrderSide
from app.portfolio import AccountSnapshot
from app.risk_engine import RiskEngine


def snapshot(**kwargs):
    values = dict(
        account_id="A", equity=1000.0, cash=1000.0,
        realized_pnl=0.0, unrealized_pnl=0.0,
        daily_start_equity=1000.0, open_positions=0,
    )
    values.update(kwargs)
    return AccountSnapshot(**values)


def order(qty=1.0, side=OrderSide.BUY):
    return OrderRequest("r-1", "BTCUSDT", side, qty)


def test_daily_loss_blocks_new_trade():
    engine = RiskEngine(max_daily_loss_pct=3.0)
    d = engine.check(order(), snapshot(equity=960.0), current_price=100.0)
    assert not d.allowed
    assert "daily loss" in d.reason


def test_position_limit_blocks_new_buy():
    engine = RiskEngine(max_open_positions=3)
    d = engine.check(order(), snapshot(open_positions=3), current_price=100.0)
    assert not d.allowed
    assert "open positions" in d.reason


def test_trade_risk_limit_uses_stop_distance():
    engine = RiskEngine(max_risk_per_trade_pct=1.0)
    d = engine.check(order(qty=1.0), snapshot(), current_price=100.0, stop_price=80.0)
    assert not d.allowed
    assert "risk per trade" in d.reason


def test_notional_limit_blocks_oversized_order():
    engine = RiskEngine(max_notional_pct=50.0)
    d = engine.check(order(qty=6.0), snapshot(), current_price=100.0)
    assert not d.allowed
    assert "notional" in d.reason


def test_spread_and_slippage_guards():
    engine = RiskEngine(max_spread_pct=0.08, max_slippage_pct=0.2)
    assert not engine.check(order(), snapshot(), current_price=100.0, spread_pct=0.09).allowed
    assert not engine.check(order(), snapshot(), current_price=100.0, expected_fill_price=100.3).allowed


def test_valid_trade_passes():
    engine = RiskEngine(max_risk_per_trade_pct=1.0, max_notional_pct=50.0)
    d = engine.check(order(qty=0.25), snapshot(), current_price=100.0, stop_price=96.0)
    assert d.allowed


def test_stale_market_data_blocks():
    engine = RiskEngine(max_market_data_age_seconds=2.0)
    d = engine.check(order(), snapshot(), current_price=100.0, market_data_age_seconds=2.1)
    assert not d.allowed
    assert "stale" in d.reason


def test_total_and_symbol_exposure_limits():
    engine = RiskEngine(max_total_exposure_pct=50.0, max_symbol_exposure_pct=20.0)
    assert not engine.check(order(qty=2.0), snapshot(), current_price=100.0, current_total_exposure=400.0).allowed
    assert not engine.check(order(qty=2.0), snapshot(), current_price=100.0, current_symbol_exposure=150.0).allowed


def test_consecutive_loss_limit():
    engine = RiskEngine(max_consecutive_losses=2)
    engine.record_trade_result("A", -5.0)
    engine.record_trade_result("A", -2.0)
    d = engine.check(order(), snapshot(), current_price=100.0)
    assert not d.allowed
    assert "consecutive" in d.reason


def test_position_size_is_risk_bounded():
    engine = RiskEngine(max_risk_per_trade_pct=1.0, max_notional_pct=50.0)
    qty = engine.position_size(equity=1000.0, entry_price=100.0, stop_price=95.0)
    assert qty == pytest.approx(2.0)


def test_per_account_risk_profiles_are_isolated():
    from app.tenant_runtime import TenantRiskConfig

    engine = RiskEngine(
        max_risk_per_trade_pct=1.0,
        max_daily_loss_pct=5.0,
        max_notional_pct=100.0,
        max_total_exposure_pct=100.0,
        max_open_positions=10,
    )
    engine.configure_account_profile(
        "A", TenantRiskConfig(daily_loss_limit_pct=0.5, max_trades_per_hour=1)
    )
    engine.configure_account_profile(
        "B", TenantRiskConfig(daily_loss_limit_pct=1.5, max_trades_per_hour=3)
    )

    blocked_a = engine.check(
        order(), snapshot(account_id="A", equity=994.0), current_price=100.0
    )
    allowed_b = engine.check(
        order(), snapshot(account_id="B", equity=994.0), current_price=100.0
    )
    assert not blocked_a.allowed
    assert "daily loss" in blocked_a.reason
    assert allowed_b.allowed

    assert engine.reserve_order_slot("A") is not None
    hourly_a = engine.check(
        order(), snapshot(account_id="A"), current_price=100.0
    )
    hourly_b = engine.check(
        order(), snapshot(account_id="B"), current_price=100.0
    )
    assert not hourly_a.allowed
    assert "hourly" in hourly_a.reason
    assert hourly_b.allowed


def test_per_account_position_and_trade_risk_limits_are_enforced():
    from app.tenant_runtime import TenantRiskConfig

    engine = RiskEngine(
        max_risk_per_trade_pct=1.0,
        max_notional_pct=100.0,
        max_total_exposure_pct=100.0,
    )
    engine.configure_account_profile(
        "A", TenantRiskConfig(risk_per_trade_pct=0.1, max_position_pct=2.0)
    )
    oversized = engine.check(
        order(qty=0.5), snapshot(account_id="A"), current_price=100.0
    )
    risky = engine.check(
        order(qty=0.1), snapshot(account_id="A"), current_price=100.0,
        stop_price=80.0,
    )
    assert not oversized.allowed
    assert "position notional" in oversized.reason
    assert not risky.allowed
    assert "risk per trade" in risky.reason


def test_invalid_account_risk_profile_cannot_be_installed():
    engine = RiskEngine()
    with pytest.raises(ValueError):
        engine.configure_account_profile("A", {"max_position_pct": 999})



def test_hourly_reservation_is_atomic_and_can_be_released_after_definitive_rejection():
    from app.tenant_runtime import TenantRiskConfig
    from concurrent.futures import ThreadPoolExecutor

    engine = RiskEngine()
    engine.configure_account_profile("A", TenantRiskConfig(max_trades_per_hour=1))

    with ThreadPoolExecutor(max_workers=8) as pool:
        reservations = list(pool.map(lambda _: engine.reserve_order_slot("A"), range(8)))

    successful = [token for token in reservations if token is not None]
    assert len(successful) == 1
    assert engine.reserve_order_slot("A") is None

    engine.release_order_slot("A", successful[0])
    replacement = engine.reserve_order_slot("A")
    assert replacement is not None
    assert engine.reserve_order_slot("A") is None


def test_hourly_reservation_release_does_not_remove_another_order():
    from app.tenant_runtime import TenantRiskConfig

    engine = RiskEngine()
    engine.configure_account_profile("A", TenantRiskConfig(max_trades_per_hour=2))
    first = engine.reserve_order_slot("A")
    second = engine.reserve_order_slot("A")

    assert first is not None and second is not None
    engine.release_order_slot("A", first)
    assert engine.reserve_order_slot("A") is not None
    assert engine.reserve_order_slot("A") is None


def test_profile_removal_and_hourly_reservation_are_thread_safe():
    from concurrent.futures import ThreadPoolExecutor
    from app.tenant_runtime import TenantRiskConfig

    engine = RiskEngine()
    engine.configure_account_profile(
        "A", TenantRiskConfig(max_trades_per_hour=4)
    )

    def reserve_and_reconfigure(index):
        if index % 3 == 0:
            engine.remove_account_profile("A")
        else:
            engine.configure_account_profile(
                "A", TenantRiskConfig(max_trades_per_hour=4)
            )
        return engine.reserve_order_slot("A")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(reserve_and_reconfigure, range(64)))

    assert all(result is None or isinstance(result, str) for result in results)
    engine.remove_account_profile("A")
    engine.configure_account_profile(
        "A", TenantRiskConfig(max_trades_per_hour=1)
    )
    assert engine.reserve_order_slot("A") is not None
    assert engine.reserve_order_slot("A") is None
