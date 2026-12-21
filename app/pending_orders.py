from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .storage import data_path


@dataclass(frozen=True)
class PendingOrder:
    broker: str
    account_id: str
    client_order_id: str
    symbol: str
    side: str
    quantity: float


class PendingOrderStore:
    """Durable registry for orders whose broker outcome is temporarily unknown."""

    def __init__(self, path: str | None = None):
        self.path = path or data_path("golden_mind_pending_orders.db")
        if self.path != ":memory:":
            db_path = Path(self.path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path) if self.path == ":memory:" else None
        db = self._connect()
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS pending_orders (
                    broker TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    client_order_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    PRIMARY KEY (broker, account_id, client_order_id)
                )
            """)
            db.commit()
        finally:
            self._close(db)

    def _connect(self):
        return self._db if self._db is not None else sqlite3.connect(self.path)

    def _close(self, db):
        if self._db is None:
            db.close()

    def mark(self, order: PendingOrder) -> None:
        broker = str(order.broker).strip().upper()
        account_id = str(order.account_id).strip()
        client_order_id = str(order.client_order_id).strip()
        symbol = str(order.symbol).strip().upper()
        side = str(order.side).strip().upper()
        if not all((broker, account_id, client_order_id, symbol)):
            raise ValueError("pending order identity fields must not be empty")
        if side not in {"BUY", "SELL"}:
            raise ValueError("pending order side must be BUY or SELL")
        if isinstance(order.quantity, bool):
            raise ValueError("pending order quantity must be a finite positive number")
        try:
            quantity = float(order.quantity)
        except (TypeError, ValueError):
            raise ValueError("pending order quantity must be a finite positive number") from None
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("pending order quantity must be a finite positive number")

        expected = (broker, account_id, client_order_id, symbol, side, quantity)
        db = self._connect()
        try:
            # Never replace an existing unresolved order: doing so could silently
            # mutate its symbol, side or size under the same broker idempotency key.
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                INSERT INTO pending_orders
                (broker, account_id, client_order_id, symbol, side, quantity)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT (broker, account_id, client_order_id) DO NOTHING
            """, expected)
            existing = db.execute("""
                SELECT broker, account_id, client_order_id, symbol, side, quantity
                FROM pending_orders
                WHERE broker=? AND account_id=? AND client_order_id=?
            """, (broker, account_id, client_order_id)).fetchone()
            if existing is None or (
                existing[:5] != expected[:5]
                or not math.isclose(float(existing[5]), quantity, rel_tol=1e-12, abs_tol=0.0)
            ):
                raise ValueError(
                    "pending order id already exists with different immutable order details"
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            self._close(db)

    def resolve(self, account_id: str, client_order_id: str, broker: str) -> None:
        db = self._connect()
        try:
            db.execute("""
                DELETE FROM pending_orders
                WHERE broker=? AND account_id=? AND client_order_id=?
            """, (broker.upper(), account_id, client_order_id))
            db.commit()
        finally:
            self._close(db)

    def list_account(self, account_id: str, broker: str) -> list[PendingOrder]:
        db = self._connect()
        try:
            rows = db.execute("""
                SELECT broker, account_id, client_order_id, symbol, side, quantity
                FROM pending_orders
                WHERE broker=? AND account_id=?
                ORDER BY client_order_id
            """, (broker.upper(), account_id)).fetchall()
            return [PendingOrder(*row) for row in rows]
        finally:
            self._close(db)
