import asyncio
import dataclasses

from src.common.event_retention import EventRetentionPipeline, RetentionPolicy
from src.orchestrator.engine import OrchestrationEngine


class Clock:
    def __init__(self, value=0.0):
        self.value = value

    def __call__(self):
        return self.value


def test_operational_cleanup_does_not_prune_audit_records():
    clock = Clock()
    pipeline = EventRetentionPipeline(
        RetentionPolicy(
            operational_log_ttl_seconds=10,
            audit_record_ttl_seconds=1000,
        ),
        clock=clock,
    )

    pipeline.record_task_event("task.started", "task-old", {"workspace": "alpha"})
    clock.value = 20
    pipeline.record_task_event("task.started", "task-new", {"workspace": "alpha"})

    pruned = pipeline.cleanup_operational_logs(now=20)

    assert pruned == 1
    assert [record.task_id for record in pipeline.operational_logs.records()] == ["task-new"]
    assert [record.task_id for record in pipeline.audit_records.records()] == [
        "task-old",
        "task-new",
    ]
    assert pipeline.audit_records.verify_integrity()


def test_audit_records_are_digest_chained_and_append_only():
    clock = Clock(100)
    pipeline = EventRetentionPipeline(clock=clock)

    first = pipeline.record_task_event("task.started", "task-1", {"agent": "agent-a"})
    clock.value = 101
    pipeline.record_task_event("task.completed", "task-1", {"status": "ok"})

    audit_records = pipeline.audit_records.records()
    assert audit_records[0].previous_digest is None
    assert audit_records[1].previous_digest == audit_records[0].digest
    assert audit_records[0].digest != audit_records[1].digest
    assert first.payload == {"agent": "agent-a"}
    assert pipeline.audit_records.verify_integrity()

    tampered = dataclasses.replace(audit_records[0], payload_json='{"agent":"other"}')
    pipeline.audit_records._records[0] = tampered
    assert not pipeline.audit_records.verify_integrity()


def test_retention_policy_rejects_shorter_audit_retention():
    try:
        RetentionPolicy(operational_log_ttl_seconds=100, audit_record_ttl_seconds=10)
    except ValueError as exc:
        assert "audit retention" in str(exc)
    else:
        raise AssertionError("expected retention policy validation to fail")


def test_engine_records_task_lifecycle_to_operational_and_audit_stores():
    clock = Clock(200)
    pipeline = EventRetentionPipeline(clock=clock)
    engine = OrchestrationEngine(event_retention=pipeline)
    agent_id = engine.registry.register("worker", "python")

    asyncio.run(engine._execute_task({"id": "task-1", "target_agent": agent_id, "type": "demo"}))

    operational_events = [record.event_type for record in pipeline.operational_logs.records()]
    audit_events = [record.event_type for record in pipeline.audit_records.records()]
    assert operational_events == ["task.execution_started", "task.execution_completed"]
    assert audit_events == operational_events
    assert pipeline.audit_records.verify_integrity()
