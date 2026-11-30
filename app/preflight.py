from __future__ import annotations

from dataclasses import dataclass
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
        checks["production_endpoint"] = "testnet.binance.vision" not in str(
            getattr(settings, "binance_base_url", "")
        ).lower()
        checks["credentials_present"] = bool(
            getattr(settings, "binance_api_key", "") and
            getattr(settings, "binance_api_secret", "")
        )
        if not checks["live_enabled"]:
            errors.append("LIVE trading is disabled")
        if not checks["live_authorized"]:
            errors.append("LIVE trading is not explicitly authorized")
        if not checks["production_endpoint"]:
            errors.append("LIVE mode cannot use Binance TESTNET endpoint")
        if not checks["credentials_present"]:
            errors.append("LIVE mode requires Binance API credentials")

    if mode == "TESTNET":
        checks["sandbox_endpoint"] = "testnet.binance.vision" in str(
            getattr(settings, "binance_base_url", "")
        ).lower()
        if not checks["sandbox_endpoint"]:
            errors.append("TESTNET mode requires Binance TESTNET endpoint")

    return PreflightResult(not errors, checks, tuple(errors))
