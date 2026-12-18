from app.config import Settings
from app.preflight import validate_runtime_preflight


def test_testnet_preflight_accepts_sandbox():
    result = validate_runtime_preflight(
        Settings(trading_mode="TESTNET", binance_base_url="https://testnet.binance.vision")
    )
    assert result.ok


def test_live_preflight_requires_dual_authorization():
    result = validate_runtime_preflight(
        Settings(
            trading_mode="LIVE",
            live_trading_enabled=True,
            live_trading_authorized=False,
            binance_base_url="https://api.binance.com",
            binance_api_key="k",
            binance_api_secret="s",
        )
    )
    assert not result.ok
    assert "LIVE trading is not explicitly authorized" in result.errors


def test_live_preflight_rejects_testnet_endpoint():
    result = validate_runtime_preflight(
        Settings(
            trading_mode="LIVE",
            live_trading_enabled=True,
            live_trading_authorized=True,
            binance_base_url="https://testnet.binance.vision",
            binance_api_key="k",
            binance_api_secret="s",
        )
    )
    assert not result.ok


def test_paper_preflight_is_valid_without_credentials():
    result = validate_runtime_preflight(Settings(trading_mode="PAPER"))
    assert result.ok


def test_live_preflight_rejects_untrusted_or_non_https_api_host():
    for url in (
        "http://api.binance.com",
        "https://example.com",
        "https://api.binance.com.attacker.invalid",
    ):
        result = validate_runtime_preflight(
            Settings(
                trading_mode="LIVE",
                live_trading_enabled=True,
                live_trading_authorized=True,
                binance_base_url=url,
                binance_api_key="k",
                binance_api_secret="s",
            )
        )
        assert not result.ok
        assert "LIVE mode requires an official HTTPS Binance Spot API host" in result.errors


def test_live_settings_reject_untrusted_api_host():
    import pytest

    settings = Settings(
        trading_mode="LIVE",
        live_trading_enabled=True,
        live_trading_authorized=True,
        binance_base_url="https://example.com",
        binance_api_key="k",
        binance_api_secret="s",
    )
    with pytest.raises(ValueError, match="official HTTPS Binance Spot API host"):
        settings.validate_binance_runtime()



def test_testnet_preflight_rejects_non_official_hosts_and_http():
    for url in (
        "http://testnet.binance.vision",
        "https://testnet.binance.vision.attacker.invalid",
        "https://attacker.invalid/testnet.binance.vision",
        "https://api.binance.com",
    ):
        result = validate_runtime_preflight(
            Settings(trading_mode="TESTNET", binance_base_url=url)
        )
        assert not result.ok
        assert "TESTNET mode requires the official HTTPS Binance Spot Testnet host" in result.errors


def test_testnet_settings_reject_non_official_hosts_and_http():
    import pytest

    for url in (
        "http://testnet.binance.vision",
        "https://testnet.binance.vision.attacker.invalid",
        "https://attacker.invalid/testnet.binance.vision",
        "https://api.binance.com",
    ):
        settings = Settings(trading_mode="TESTNET", binance_base_url=url)
        with pytest.raises(ValueError, match="official HTTPS Binance Spot Testnet host"):
            settings.validate_binance_runtime()
