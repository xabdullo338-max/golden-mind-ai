from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse
from typing import Any


@dataclass(frozen=True)
class PreflightResult:
    ok: bool
    checks: dict[str, bool]
    errors: tuple[str, ...]


def validate_runtime_preflight(settings: Any) -> PreflightResult:
    checks: dict[str, bool] = {}
    errors: list[str] = []

    mode = str(getattr(settings, "trading_mode", "PAPER")).upper()
    checks["known_mode"] = mode in {"PAPER", "TESTNET", "DEMO", "LIVE"}
    if not checks["known_mode"]:
        errors.append(f"unsupported trading mode: {mode}")

    if mode == "LIVE":
        checks["live_enabled"] = bool(getattr(settings, "live_trading_enabled", False))
        checks["live_authorized"] = bool(getattr(settings, "live_trading_authorized", False))
        live_url = urlparse(str(getattr(settings, "binance_base_url", "")))
        checks["production_endpoint"] = (
            live_url.scheme == "https"
            and live_url.hostname in {
                "api.binance.com",
                "api1.binance.com",
                "api2.binance.com",
                "api3.binance.com",
                "api4.binance.com",
            }
        )
        checks["credentials_present"] = bool(
            getattr(settings, "binance_api_key", "") and
            getattr(settings, "binance_api_secret", "")
        )
        if not checks["live_enabled"]:
            errors.append("LIVE trading is disabled")
        if not checks["live_authorized"]:
            errors.append("LIVE trading is not explicitly authorized")
        if not checks["production_endpoint"]:
            errors.append("LIVE mode requires an official HTTPS Binance Spot API host")
        if not checks["credentials_present"]:
            errors.append("LIVE mode requires Binance API credentials")

    if mode == "TESTNET":
        testnet_url = urlparse(str(getattr(settings, "binance_base_url", "")))
        checks["sandbox_endpoint"] = (
            testnet_url.scheme == "https"
            and testnet_url.hostname == "testnet.binance.vision"
        )
        if not checks["sandbox_endpoint"]:
            errors.append("TESTNET mode requires the official HTTPS Binance Spot Testnet host")

    return PreflightResult(not errors, checks, tuple(errors))
