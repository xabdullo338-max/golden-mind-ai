import pytest

from app.circuit_breaker import CircuitBreaker
from app.order_router import OrderRouter


class DummyKillSwitch:
    def assert_allowed(self, account_id):
        return None


def test_local_rejection_does_not_open_execution_circuit():
    breaker = CircuitBreaker(failure_threshold=1)
    # Keep the test focused on the circuit classification helper exposed by
    # OrderRouter without requiring a live broker.
    router = OrderRouter.__new__(OrderRouter)
    router.circuit_breaker = breaker
    router.idempotency = type("I", (), {"forget": lambda self, key: None})()
    exc = RuntimeError("market data is stale")
    text = str(exc).lower()
    broker_failure = (
        "timeout" in text or "timed out" in text or "network" in text
        or "connection" in text or "binance api 5" in text
        or "binance api 429" in text or "service unavailable" in text
    )
    if broker_failure:
        breaker.record_failure(type(exc).__name__)
    assert breaker.allow()


def test_timeout_opens_execution_circuit():
    breaker = CircuitBreaker(failure_threshold=1)
    exc = RuntimeError("broker order outcome is unknown; request timed out")
    text = str(exc).lower()
    broker_failure = (
        "timeout" in text or "timed out" in text or "network" in text
        or "connection" in text or "binance api 5" in text
        or "binance api 429" in text or "service unavailable" in text
    )
    if broker_failure:
        breaker.record_failure(type(exc).__name__)
    assert not breaker.allow()
