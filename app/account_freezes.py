from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from .storage import data_path


class AccountFreezeStore:
    """Independent durable fail-closed account freeze journal."""

    def __init__(self, path: str | None = None):
        self.path = path or data_path("golden_mind_account_freezes.db")
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path) if self.path == ":memory:" else None
        db = self._connect()
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS account_freezes (
                    account_id TEXT PRIMARY KEY,
                    reason TEXT NOT NULL,
                    frozen_at TEXT NOT NULL
                )
            """)
            db.commit()
        finally:
            self._close(db)

    def _connect(self):
        return self._db if self._db is not None else sqlite3.connect(self.path, timeout=10)

    def _close(self, db):
        if self._db is None:
            db.close()

    def freeze(self, account_id: str, reason: str) -> None:
        db = self._connect()
        try:
            db.execute("""
                INSERT INTO account_freezes(account_id, reason, frozen_at)
                VALUES (?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    reason=excluded.reason, frozen_at=excluded.frozen_at
            """, (account_id, reason, datetime.now(UTC).isoformat()))
            db.commit()
        finally:
            self._close(db)

    def unfreeze(self, account_id: str) -> None:
        db = self._connect()
        try:
            db.execute("DELETE FROM account_freezes WHERE account_id=?", (account_id,))
            db.commit()
        finally:
            self._close(db)

    def is_frozen(self, account_id: str) -> bool:
        db = self._connect()
        try:
            return db.execute(
                "SELECT 1 FROM account_freezes WHERE account_id=?", (account_id,)
            ).fetchone() is not None
        finally:
            self._close(db)

    def get_reason(self, account_id: str) -> str | None:
        db = self._connect()
        try:
            row = db.execute(
                "SELECT reason FROM account_freezes WHERE account_id=?", (account_id,)
            ).fetchone()
            return row[0] if row else None
        finally:
            self._close(db)
