import pytest

from src.agent.runtime import AgentRuntime, TraceAggregationError


def test_trace_aggregation_rejects_before_storing_spans_when_memory_limit_exceeded():
    runtime = AgentRuntime(max_trace_bytes=80)
    spans = [
        {"name": "small", "payload": "a"},
        {"name": "too-large", "payload": "x" * 120},
    ]

    with pytest.raises(TraceAggregationError, match="memory limit"):
        runtime.aggregate_trace("trace-1", spans, "attempt-1")

    assert runtime.trace_span_count("trace-1") == 0
    outcome = runtime.trace_aggregation_outcome("attempt-1")
    assert outcome["status"] == "rejected"
    assert outcome["trace_id"] == "trace-1"
    assert outcome["limit"] == 80
    assert outcome["span_count"] == 2
    assert outcome["bytes"] <= 80


def test_trace_aggregation_records_completed_outcome_within_limit():
    runtime = AgentRuntime(max_trace_bytes=200)
    spans = [
        {"name": "start", "duration_ms": 3},
        {"name": "finish", "duration_ms": 5},
    ]

    summary = runtime.aggregate_trace("trace-ok", spans, "attempt-ok")

    assert summary["trace_id"] == "trace-ok"
    assert summary["span_count"] == 2
    assert runtime.trace_span_count("trace-ok") == 2
    assert runtime.trace_aggregation_outcome("attempt-ok") == {
        "attempt_id": "attempt-ok",
        "trace_id": "trace-ok",
        "status": "completed",
        "bytes": summary["bytes"],
        "span_count": 2,
        "limit": 200,
    }


def test_trace_aggregation_retry_can_succeed_after_rejected_attempt():
    runtime = AgentRuntime(max_trace_bytes=90)

    with pytest.raises(TraceAggregationError):
        runtime.aggregate_trace("trace-retry", [{"payload": "x" * 120}], "attempt-large")

    summary = runtime.aggregate_trace("trace-retry", [{"payload": "ok"}], "attempt-small")

    assert summary["span_count"] == 1
    assert runtime.trace_span_count("trace-retry") == 1
    assert runtime.trace_aggregation_outcome("attempt-large")["status"] == "rejected"
    assert runtime.trace_aggregation_outcome("attempt-small")["status"] == "completed"
