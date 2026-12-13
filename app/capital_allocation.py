from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sqlite3
from threading import RLock


@dataclass(frozen=True)
class AllocationSnapshot:
    account_id: str
    equity: float
    allocated_budget: float
    protected_reserve: float
    reserved_notional: float
    deployed_notional: float
    available_budget: float
    allocation_pct: float


class CapitalAllocationBook:
    """Thread-safe account budget with a protected reserve and atomic reservations.

    This is process-local state. On restart, callers must rebuild deployed exposure
    from broker-reconciled positions before allowing new reservations.
    """

    def __init__(self, db_path: str | None = None) -> None:
        self._lock = RLock()
        self._allocations: dict[str, tuple[float, float]] = {}
        self._reservations: dict[tuple[str, str], float] = {}
        self._deployed: dict[tuple[str, str], float] = {}
        self._db_path = db_path
        if self._db_path:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self._db_path) as db:
                db.execute("""
                    CREATE TABLE IF NOT EXISTS capital_allocation (
                        account_id TEXT PRIMARY KEY,
                        equity REAL NOT NULL,
                        allocated_budget REAL NOT NULL
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS capital_reservation (
                        account_id TEXT NOT NULL,
                        reservation_id TEXT NOT NULL,
                        notional REAL NOT NULL,
                        PRIMARY KEY(account_id, reservation_id)
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS capital_deployed (
                        account_id TEXT NOT NULL,
                        position_id TEXT NOT NULL,
                        notional REAL NOT NULL,
                        PRIMARY KEY(account_id, position_id)
                    )
                """)
                self._allocations = {
                    aid: (float(equity), float(budget))
                    for aid, equity, budget in db.execute(
                        "SELECT account_id, equity, allocated_budget FROM capital_allocation"
                    )
                }
                self._reservations = {
                    (aid, rid): float(amount)
                    for aid, rid, amount in db.execute(
                        "SELECT account_id, reservation_id, notional FROM capital_reservation"
                    )
                }
                self._deployed = {
                    (aid, pid): float(amount)
                    for aid, pid, amount in db.execute(
                        "SELECT account_id, position_id, notional FROM capital_deployed"
                    )
                }

    def _persist(self) -> None:
        if not self._db_path:
            return
        # One SQLite transaction keeps each in-memory snapshot durable across restarts.
        with sqlite3.connect(self._db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM capital_allocation")
            db.executemany(
                "INSERT INTO capital_allocation VALUES (?, ?, ?)",
                [(aid, equity, budget) for aid, (equity, budget) in self._allocations.items()],
            )
            db.execute("DELETE FROM capital_reservation")
            db.executemany(
                "INSERT INTO capital_reservation VALUES (?, ?, ?)",
                [(aid, rid, amount) for (aid, rid), amount in self._reservations.items()],
            )
            db.execute("DELETE FROM capital_deployed")
            db.executemany(
                "INSERT INTO capital_deployed VALUES (?, ?, ?)",
                [(aid, pid, amount) for (aid, pid), amount in self._deployed.items()],
            )
            db.commit()

    @staticmethod
    def _positive(value: float, name: str) -> float:
        value = float(value)
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite positive number")
        return value

    def configure(
        self,
        account_id: str,
        equity: float,
        *,
        allocation_amount: float | None = None,
        allocation_pct: float | None = None,
        confirmed: bool = False,
    ) -> AllocationSnapshot:
        if not account_id or not account_id.strip():
            raise ValueError("account_id is required")
        equity = self._positive(equity, "equity")
        if (allocation_amount is None) == (allocation_pct is None):
            raise ValueError("provide exactly one of allocation_amount or allocation_pct")
        if allocation_pct is not None:
            allocation_pct = float(allocation_pct)
            if not isfinite(allocation_pct) or not 0 < allocation_pct <= 100:
                raise ValueError("allocation_pct must be in (0, 100]")
            budget = equity * allocation_pct / 100.0
        else:
            budget = self._positive(allocation_amount, "allocation_amount")
        if budget > equity + 1e-9:
            raise ValueError("allocated budget cannot exceed account equity")

        with self._lock:
            existing = self._allocations.get(account_id)
            used = self._used(account_id)
            if existing is not None and not confirmed:
                raise PermissionError("allocation changes require explicit confirmation")
            if budget + 1e-9 < used:
                raise ValueError("new allocation cannot be below reserved and deployed capital")
            self._allocations[account_id] = (equity, budget)
            self._persist()
            return self.snapshot(account_id)

    def _used(self, account_id: str) -> float:
        reserved = sum(v for (aid, _), v in self._reservations.items() if aid == account_id)
        deployed = sum(v for (aid, _), v in self._deployed.items() if aid == account_id)
        return reserved + deployed

    def snapshot(self, account_id: str) -> AllocationSnapshot:
        with self._lock:
            if account_id not in self._allocations:
                raise KeyError(f"allocation is not configured for {account_id}")
            equity, budget = self._allocations[account_id]
            reserved = sum(v for (aid, _), v in self._reservations.items() if aid == account_id)
            deployed = sum(v for (aid, _), v in self._deployed.items() if aid == account_id)
            available = max(0.0, budget - reserved - deployed)
            return AllocationSnapshot(
                account_id=account_id,
                equity=equity,
                allocated_budget=budget,
                protected_reserve=equity - budget,
                reserved_notional=reserved,
                deployed_notional=deployed,
                available_budget=available,
                allocation_pct=budget / equity * 100.0,
            )

    def reserve(self, account_id: str, reservation_id: str, notional: float) -> AllocationSnapshot:
        notional = self._positive(notional, "notional")
        if not reservation_id or not reservation_id.strip():
            raise ValueError("reservation_id is required")
        with self._lock:
            before = self.snapshot(account_id)
            key = (account_id, reservation_id)
            if key in self._reservations:
                if abs(self._reservations[key] - notional) > 1e-9:
                    raise ValueError("reservation_id already exists with a different amount")
                return before
            if notional > before.available_budget + 1e-9:
                raise ValueError("insufficient deployable budget; protected reserve is unavailable")
            self._reservations[key] = notional
            self._persist()
            return self.snapshot(account_id)

    def commit(self, account_id: str, reservation_id: str, position_id: str,
               actual_notional: float | None = None) -> AllocationSnapshot:
        if not position_id or not position_id.strip():
            raise ValueError("position_id is required")
        with self._lock:
            key = (account_id, reservation_id)
            if key not in self._reservations:
                raise KeyError("reservation not found")
            reserved = self._reservations[key]
            actual = reserved if actual_notional is None else self._positive(actual_notional, "actual_notional")
            if actual > reserved + 1e-9:
                raise ValueError("actual notional cannot exceed reserved amount")
            position_key = (account_id, position_id)
            if position_key in self._deployed:
                raise ValueError("position_id already exists")
            del self._reservations[key]
            self._deployed[position_key] = actual
            self._persist()
            return self.snapshot(account_id)

    def release(self, account_id: str, reservation_id: str) -> AllocationSnapshot:
        with self._lock:
            self._reservations.pop((account_id, reservation_id), None)
            self._persist()
            return self.snapshot(account_id)

    def close_position(self, account_id: str, position_id: str) -> AllocationSnapshot:
        with self._lock:
            self._deployed.pop((account_id, position_id), None)
            self._persist()
            return self.snapshot(account_id)

    def reconcile_deployed(self, account_id: str, positions: dict[str, float]) -> AllocationSnapshot:
        """Replace local deployed notional from broker-confirmed position values."""
        normalized: dict[tuple[str, str], float] = {}
        for position_id, notional in positions.items():
            normalized[(account_id, str(position_id))] = self._positive(notional, "position notional")
        with self._lock:
            if account_id not in self._allocations:
                raise KeyError(f"allocation is not configured for {account_id}")
            other_reserved = sum(v for (aid, _), v in self._reservations.items() if aid == account_id)
            equity, budget = self._allocations[account_id]
            if sum(normalized.values()) + other_reserved > budget + 1e-9:
                raise ValueError("reconciled positions exceed allocated budget; new entries must remain blocked")
            for key in [key for key in self._deployed if key[0] == account_id]:
                del self._deployed[key]
            self._deployed.update(normalized)
            self._persist()
            return self.snapshot(account_id)
