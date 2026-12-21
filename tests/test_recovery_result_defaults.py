from app.recovery import RecoveryResult


def test_recovery_result_defaults_to_an_independent_empty_execution_list():
    first = RecoveryResult("A", {}, [], [], False)
    second = RecoveryResult("B", {}, [], [], False)

    assert first.broker_executions == []
    assert second.broker_executions == []
    assert first.broker_executions is not second.broker_executions

    first.broker_executions.append({"id": "execution-1"})
    assert second.broker_executions == []
