from app.config import Settings


def test_default_risk_profile_matches_approved_safe_limits():
    settings = Settings(_env_file=None)

    assert settings.trading_mode == "PAPER"
    assert settings.live_trading_enabled is False
    assert settings.live_trading_authorized is False
    assert settings.max_risk_per_trade_pct == 0.25
    assert settings.max_daily_loss_pct == 1.5
    assert settings.max_open_positions == 3
    assert settings.max_total_exposure_pct == 50.0
    assert settings.max_symbol_exposure_pct == 50.0
    assert settings.max_consecutive_losses == 4
    assert settings.symbols == {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"}
    assert settings.scalping_target_trades_per_hour == 100
    assert settings.scalping_max_trades_per_hour == 100
    assert settings.run_trading_worker is False
