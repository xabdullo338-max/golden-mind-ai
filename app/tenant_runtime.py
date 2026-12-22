from __future__ import annotations

import asyncio
import math
from dataclasses import asdict, dataclass, replace
from enum import Enum
from typing import Any, Awaitable, Callable

SAFE_BROKERS = {"BINANCE", "IBKR"}
SAFE_MODES = {"PAPER", "TESTNET", "DEMO"}


class RuntimeState(str, Enum):
    DISABLED = "disabled"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"
    REVOKED = "revoked"



@dataclass(frozen=True)
class TenantRiskConfig:
    """Hard-bounded per-account risk profile for PAPER/TESTNET/DEMO."""

    risk_per_trade_pct: float = 0.25
    max_position_pct: float = 25.0
    daily_loss_limit_pct: float = 1.5
    max_total_exposure_pct: float = 50.0
    max_open_positions: int = 3
    max_consecutive_losses: int = 4
    max_trades_per_hour: int = 100

    def __post_init__(self) -> None:
        numeric = (
            self.risk_per_trade_pct, self.max_position_pct,
            self.daily_loss_limit_pct, self.max_total_exposure_pct,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in numeric
        ):
            raise ValueError("risk percentages must be finite numbers")
        if not 0 < self.risk_per_trade_pct <= 0.25:
            raise ValueError("risk_per_trade_pct must be between 0 and 0.25")
        if not 0 < self.max_position_pct <= 25.0:
            raise ValueError("max_position_pct must be between 0 and 25")
        if not 0 < self.daily_loss_limit_pct <= 1.5:
            raise ValueError("daily_loss_limit_pct must be between 0 and 1.5")
        if not 0 < self.max_total_exposure_pct <= 50.0:
            raise ValueError("max_total_exposure_pct must be between 0 and 50")
        if isinstance(self.max_open_positions, bool) or not isinstance(self.max_open_positions, int) or not 1 <= self.max_open_positions <= 3:
            raise ValueError("max_open_positions must be between 1 and 3")
        if isinstance(self.max_consecutive_losses, bool) or not isinstance(self.max_consecutive_losses, int) or not 1 <= self.max_consecutive_losses <= 4:
            raise ValueError("max_consecutive_losses must be between 1 and 4")
        if isinstance(self.max_trades_per_hour, bool) or not isinstance(self.max_trades_per_hour, int) or not 1 <= self.max_trades_per_hour <= 100:
            raise ValueError("max_trades_per_hour must be between 1 and 100")

    def risk_budget(self, balance: float) -> float:
        if isinstance(balance, bool) or not isinstance(balance, (int, float)) or not math.isfinite(balance) or balance <= 0:
            raise ValueError("balance must be a positive finite number")
        return balance * self.risk_per_trade_pct / 100.0

    def validate_order(
        self, *, balance: float, notional: float,
        current_exposure_pct: float = 0.0, daily_loss_pct: float = 0.0,
        open_positions: int = 0, consecutive_losses: int = 0,
        trades_last_hour: int = 0,
    ) -> tuple[bool, str]:
        values = (balance, notional, current_exposure_pct, daily_loss_pct)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
            return False, "Risk inputs must be finite numbers"
        counters = (open_positions, consecutive_losses, trades_last_hour)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in counters
        ):
            return False, "Risk counters must be non-negative integers"
        if balance <= 0 or notional <= 0 or current_exposure_pct < 0 or daily_loss_pct < 0:
            return False, "Invalid balance, order notional, or risk state"
        if notional > balance * self.max_position_pct / 100.0:
            return False, "Position exceeds per-account limit"
        added_exposure = notional / balance * 100.0
        if current_exposure_pct + added_exposure > self.max_total_exposure_pct:
            return False, "Total exposure exceeds per-account limit"
        if daily_loss_pct >= self.daily_loss_limit_pct:
            return False, "Per-account daily loss limit reached"
        if open_positions >= self.max_open_positions:
            return False, "Per-account open position limit reached"
        if consecutive_losses >= self.max_consecutive_losses:
            return False, "Per-account consecutive loss limit reached"
        if trades_last_hour >= self.max_trades_per_hour:
            return False, "Per-account hourly trade limit reached"
        return True, "OK"


@dataclass(frozen=True)
class TenantRuntimeAccount:
    account_ref: str
    tenant_id: str
    owner_username: str
    broker: str
    mode: str
    risk_config: TenantRiskConfig = TenantRiskConfig()


@dataclass
class RuntimeSlot:
    account: TenantRuntimeAccount
    state: RuntimeState = RuntimeState.DISABLED
    runtime: Any | None = None
    last_error: str | None = None


RuntimeFactory = Callable[[TenantRuntimeAccount], Awaitable[Any]]


class TenantRuntimeRegistry:
    """Owns isolated per-account runtime lifecycles.

    The registry never loads credentials or exposes secrets. A trusted server
    integration must inject a runtime factory; without one, start is impossible.
    Only PAPER/TESTNET/DEMO accounts are accepted. This class is not wired to
    public API routes and does not itself submit broker orders.
    """

    def __init__(self, runtime_factory: RuntimeFactory | None = None):
        self._runtime_factory = runtime_factory
        self._slots: dict[str, RuntimeSlot] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _principal(slot: RuntimeSlot, tenant_id: str, owner_username: str) -> None:
        if (
            tenant_id.strip() != slot.account.tenant_id
            or owner_username.strip() != slot.account.owner_username
        ):
            raise PermissionError("broker runtime is not owned by this tenant user")

    def register(
        self, *, account_ref: str, tenant_id: str, owner_username: str,
        broker: str, mode: str, risk_config: TenantRiskConfig | None = None,
    ) -> dict:
        ref = account_ref.strip()
        tenant = tenant_id.strip()
        owner = owner_username.strip()
        broker_name = broker.strip().upper()
        account_mode = mode.strip().upper()
        if not ref or len(ref) > 100:
            raise ValueError("account_ref is invalid")
        if not tenant or len(tenant) > 100 or not owner or len(owner) > 80:
            raise ValueError("tenant and owner identity are required")
        if broker_name not in SAFE_BROKERS:
            raise ValueError("broker must be BINANCE or IBKR")
        if account_mode not in SAFE_MODES:
            raise ValueError("tenant runtimes may only use PAPER, TESTNET, or DEMO")
        if ref in self._slots:
            raise ValueError("runtime account is already registered")
        profile = risk_config or TenantRiskConfig()
        if not isinstance(profile, TenantRiskConfig):
            raise ValueError("risk_config must be a validated TenantRiskConfig")
        account = TenantRuntimeAccount(ref, tenant, owner, broker_name, account_mode, profile)
        self._slots[ref] = RuntimeSlot(account=account)
        return self.snapshot(ref, tenant_id=tenant, owner_username=owner)

    def ensure_registered(
        self, *, account_ref: str, tenant_id: str, owner_username: str,
        broker: str, mode: str, risk_config: TenantRiskConfig | None = None,
    ) -> dict:
        """Idempotently mirror an already-stored account without starting it."""
        ref = account_ref.strip()
        existing = self._slots.get(ref)
        if existing is None:
            return self.register(
                account_ref=ref, tenant_id=tenant_id,
                owner_username=owner_username, broker=broker, mode=mode,
                risk_config=risk_config,
            )
        expected = (
            tenant_id.strip(), owner_username.strip(), broker.strip().upper(),
            mode.strip().upper(),
        )
        actual = (
            existing.account.tenant_id, existing.account.owner_username,
            existing.account.broker, existing.account.mode,
        )
        if risk_config is not None and existing.account.risk_config != risk_config:
            raise PermissionError("stored broker account risk profile does not match runtime profile")
        if expected != actual:
            raise PermissionError("stored broker account metadata does not match runtime owner")
        if existing.state == RuntimeState.REVOKED:
            raise RuntimeError("revoked runtime account cannot be re-registered")
        return self.snapshot(ref, tenant_id=tenant_id, owner_username=owner_username)

    def configure_risk(
        self, account_ref: str, *, tenant_id: str, owner_username: str,
        risk_config: TenantRiskConfig,
    ) -> dict:
        """Set an account's isolated risk profile; changes require a stopped runtime."""
        slot = self._slots.get(account_ref)
        if slot is None:
            raise KeyError(account_ref)
        self._principal(slot, tenant_id, owner_username)
        if slot.state in {RuntimeState.RUNNING, RuntimeState.STARTING, RuntimeState.STOPPING}:
            raise RuntimeError("stop the account runtime before changing its risk profile")
        if slot.state == RuntimeState.REVOKED:
            raise RuntimeError("revoked broker account risk profile is immutable")
        if not isinstance(risk_config, TenantRiskConfig):
            raise ValueError("risk_config must be a validated TenantRiskConfig")
        slot.account = replace(slot.account, risk_config=risk_config)
        return self.snapshot(account_ref, tenant_id=tenant_id, owner_username=owner_username)

    async def sync_owned_accounts(
        self, accounts: list[dict], *, tenant_id: str, owner_username: str
    ) -> list[dict]:
        """Reconcile in-memory slots against this owner's persisted account metadata."""
        snapshots = []
        for account in accounts:
            ref = account["account_ref"]
            if account.get("status") == "stored":
                snapshots.append(self.ensure_registered(
                    account_ref=ref, tenant_id=tenant_id,
                    owner_username=owner_username, broker=account["broker"],
                    mode=account["mode"],
                    risk_config=TenantRiskConfig(**account["risk_config"])
                    if account.get("risk_config") else None,
                ))
            elif account.get("status") == "revoked" and ref in self._slots:
                snapshots.append(await self.revoke_if_registered(
                    ref, tenant_id=tenant_id, owner_username=owner_username
                ))
        return snapshots

    async def revoke_if_registered(
        self, account_ref: str, *, tenant_id: str, owner_username: str
    ) -> dict | None:
        if account_ref not in self._slots:
            return None
        return await self.revoke(
            account_ref, tenant_id=tenant_id, owner_username=owner_username
        )

    def snapshot(
        self, account_ref: str, *, tenant_id: str, owner_username: str
    ) -> dict:
        slot = self._slots.get(account_ref)
        if slot is None:
            raise KeyError(account_ref)
        self._principal(slot, tenant_id, owner_username)
        return {
            "account_ref": slot.account.account_ref,
            "broker": slot.account.broker,
            "mode": slot.account.mode,
            "state": slot.state.value,
            "last_error": slot.last_error,
            "risk_config": asdict(slot.account.risk_config),
        }

    def list_owned(self, *, tenant_id: str, owner_username: str) -> list[dict]:
        rows = []
        for ref, slot in self._slots.items():
            if (
                slot.account.tenant_id == tenant_id.strip()
                and slot.account.owner_username == owner_username.strip()
            ):
                rows.append(self.snapshot(
                    ref, tenant_id=tenant_id, owner_username=owner_username
                ))
        return rows

    async def start(
        self, account_ref: str, *, tenant_id: str, owner_username: str
    ) -> dict:
        async with self._lock:
            slot = self._slots.get(account_ref)
            if slot is None:
                raise KeyError(account_ref)
            self._principal(slot, tenant_id, owner_username)
            if slot.state == RuntimeState.REVOKED:
                raise RuntimeError("revoked broker account cannot be started")
            if slot.state == RuntimeState.RUNNING:
                return self.snapshot(
                    account_ref, tenant_id=tenant_id, owner_username=owner_username
                )
            if self._runtime_factory is None:
                raise RuntimeError("tenant runtime integration is not configured")
            if slot.state in {RuntimeState.STARTING, RuntimeState.STOPPING}:
                raise RuntimeError("runtime lifecycle transition is already in progress")

            slot.state = RuntimeState.STARTING
            slot.last_error = None
            try:
                runtime = await self._runtime_factory(slot.account)
                await runtime.start()
                slot.runtime = runtime
                slot.state = RuntimeState.RUNNING
            except Exception as exc:
                slot.runtime = None
                slot.state = RuntimeState.FAILED
                slot.last_error = type(exc).__name__
                raise
            return self.snapshot(
                account_ref, tenant_id=tenant_id, owner_username=owner_username
            )

    async def stop(
        self, account_ref: str, *, tenant_id: str, owner_username: str
    ) -> dict:
        async with self._lock:
            slot = self._slots.get(account_ref)
            if slot is None:
                raise KeyError(account_ref)
            self._principal(slot, tenant_id, owner_username)
            if slot.state == RuntimeState.REVOKED:
                return self.snapshot(
                    account_ref, tenant_id=tenant_id, owner_username=owner_username
                )
            if slot.runtime is not None:
                slot.state = RuntimeState.STOPPING
                try:
                    await slot.runtime.stop()
                except Exception as exc:
                    slot.state = RuntimeState.FAILED
                    slot.last_error = type(exc).__name__
                    raise
            slot.runtime = None
            slot.state = RuntimeState.DISABLED
            return self.snapshot(
                account_ref, tenant_id=tenant_id, owner_username=owner_username
            )

    async def revoke(
        self, account_ref: str, *, tenant_id: str, owner_username: str
    ) -> dict:
        async with self._lock:
            slot = self._slots.get(account_ref)
            if slot is None:
                raise KeyError(account_ref)
            self._principal(slot, tenant_id, owner_username)
            if slot.runtime is not None:
                slot.state = RuntimeState.STOPPING
                try:
                    await slot.runtime.stop()
                except Exception as exc:
                    slot.state = RuntimeState.FAILED
                    slot.last_error = type(exc).__name__
                    raise
            slot.runtime = None
            slot.state = RuntimeState.REVOKED
            slot.last_error = None
            return self.snapshot(
                account_ref, tenant_id=tenant_id, owner_username=owner_username
            )
