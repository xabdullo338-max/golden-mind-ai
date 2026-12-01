from app.circuit_breaker import CircuitBreaker
from app.order_router import OrderRouter


def test_local_rejection_does_not_open_execution_circuit():
    breaker = CircuitBreaker(failure_threshold=1)
    assert not OrderRouter._is_broker_failure(RuntimeError("market data is stale"))
    assert breaker.allow()


def test_timeout_is_classified_as_broker_failure():
    breaker = CircuitBreaker(failure_threshold=1)
    exc = RuntimeError("broker order outcome is unknown; request timed out")
    assert OrderRouter._is_broker_failure(exc)
    breaker.record_failure(type(exc).__name__)
    assert not breaker.allow()


def test_api_validation_error_does_not_trip_broker_failure_classifier():
    assert not OrderRouter._is_broker_failure(
        ValueError("quantity below minQty for BTCUSDT")
    )
