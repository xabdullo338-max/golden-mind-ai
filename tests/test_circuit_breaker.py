from app.circuit_breaker import CircuitBreaker


def test_circuit_opens_after_threshold():
    breaker = CircuitBreaker(failure_threshold=2)
    assert breaker.allow()
    breaker.record_failure("timeout")
    assert breaker.allow()
    breaker.record_failure("timeout")
    assert not breaker.allow()
    assert breaker.state.reason == "timeout"


def test_circuit_reset_is_explicit():
    breaker = CircuitBreaker(failure_threshold=1)
    breaker.record_failure("network")
    assert not breaker.allow()
    breaker.reset()
    assert breaker.allow()
    assert breaker.state.failures == 0
