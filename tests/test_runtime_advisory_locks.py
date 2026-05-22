import pytest

from src.agent.runtime import AdvisoryLockError, AgentRuntime


def test_advisory_lock_released_when_runtime_operation_raises_and_retry_can_acquire():
    runtime = AgentRuntime()

    def failing_operation():
        assert runtime.is_advisory_lock_held("agent:alpha")
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        runtime.run_with_advisory_lock("agent:alpha", "attempt-1", failing_operation)

    assert not runtime.is_advisory_lock_held("agent:alpha")
    assert runtime.advisory_lock_outcome("attempt-1") == {
        "attempt_id": "attempt-1",
        "lock_key": "agent:alpha",
        "status": "failed",
        "detail": "ValueError",
    }

    result = runtime.run_with_advisory_lock("agent:alpha", "attempt-2", lambda: "ok")

    assert result == "ok"
    assert not runtime.is_advisory_lock_held("agent:alpha")
    assert runtime.advisory_lock_outcome("attempt-2")["status"] == "completed"


def test_advisory_lock_rejects_duplicate_transition_without_orphaning_outer_lock():
    runtime = AgentRuntime()

    def outer_operation():
        with pytest.raises(AdvisoryLockError):
            runtime.run_with_advisory_lock("agent:alpha", "attempt-inner", lambda: "duplicate")
        assert runtime.is_advisory_lock_held("agent:alpha")
        return "outer"

    result = runtime.run_with_advisory_lock("agent:alpha", "attempt-outer", outer_operation)

    assert result == "outer"
    assert not runtime.is_advisory_lock_held("agent:alpha")
    assert runtime.advisory_lock_outcome("attempt-inner") == {
        "attempt_id": "attempt-inner",
        "lock_key": "agent:alpha",
        "status": "rejected",
        "detail": "lock already held",
    }
    assert runtime.advisory_lock_outcome("attempt-outer")["status"] == "completed"
