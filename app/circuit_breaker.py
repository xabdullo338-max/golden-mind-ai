from __future__ import annotations

from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class CircuitState:
    open: bool
    failures: int
    opened_at: float | None = None
    reason: str | None = None


class CircuitBreaker:
    """Fail-closed breaker for repeated broker/network failures.

    Opening the circuit never authorizes execution; explicit recovery is
    required before trading can resume.
    """

    def __init__(self, *, failure_threshold: int = 3, reset_after_seconds: float = 60.0):
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if reset_after_seconds <= 0:
            raise ValueError("reset_after_seconds must be > 0")
        self.failure_threshold = failure_threshold
        self.reset_after_seconds = reset_after_seconds
        self._failures = 0
        self._opened_at: float | None = None
        self._reason: str | None = None

    @property
    def state(self) -> CircuitState:
        return CircuitState(self.is_open(), self._failures, self._opened_at, self._reason)

    def is_open(self) -> bool:
        return self._opened_at is not None

    def allow(self) -> bool:
        return not self.is_open()

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None
        self._reason = None

    def record_failure(self, reason: str = "broker failure") -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold and self._opened_at is None:
            self._opened_at = monotonic()
            self._reason = reason

    def reset(self) -> None:
        self.record_success()

    def force_open(self, reason: str = "manual safety trip") -> None:
        self._opened_at = monotonic()
        self._reason = reason
        self._failures = max(self._failures, self.failure_threshold)

    def snapshot(self) -> dict[str, object]:
        state = self.state
        return {
            "open": state.open,
            "failures": state.failures,
            "opened_at": state.opened_at,
            "reason": state.reason,
        }
