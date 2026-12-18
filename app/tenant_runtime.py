from __future__ import annotations

import asyncio
from dataclasses import dataclass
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
class TenantRuntimeAccount:
    account_ref: str
    tenant_id: str
    owner_username: str
    broker: str
    mode: str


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
        broker: str, mode: str,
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
        account = TenantRuntimeAccount(ref, tenant, owner, broker_name, account_mode)
        self._slots[ref] = RuntimeSlot(account=account)
        return self.snapshot(ref, tenant_id=tenant, owner_username=owner)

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
