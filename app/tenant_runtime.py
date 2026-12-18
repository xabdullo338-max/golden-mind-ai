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

    def ensure_registered(
        self, *, account_ref: str, tenant_id: str, owner_username: str,
        broker: str, mode: str,
    ) -> dict:
        """Idempotently mirror an already-stored account without starting it."""
        ref = account_ref.strip()
        existing = self._slots.get(ref)
        if existing is None:
            return self.register(
                account_ref=ref, tenant_id=tenant_id,
                owner_username=owner_username, broker=broker, mode=mode,
            )
        expected = (
            tenant_id.strip(), owner_username.strip(), broker.strip().upper(),
            mode.strip().upper(),
        )
        actual = (
            existing.account.tenant_id, existing.account.owner_username,
            existing.account.broker, existing.account.mode,
        )
        if expected != actual:
            raise PermissionError("stored broker account metadata does not match runtime owner")
        if existing.state == RuntimeState.REVOKED:
            raise RuntimeError("revoked runtime account cannot be re-registered")
        return self.snapshot(ref, tenant_id=tenant_id, owner_username=owner_username)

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
