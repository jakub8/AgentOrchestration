import pytest

from src.common.migration_guard import MigrationJobGuard, MigrationSpec


def test_concurrent_migration_jobs_cannot_acquire_same_lock():
    guard = MigrationJobGuard()
    spec = MigrationSpec("20260521_add_index")

    first = guard.acquire(spec, owner="deploy-a")
    second = guard.acquire(spec, owner="deploy-b")

    assert first.status == "acquired"
    assert first.lock_owner == "deploy-a"
    assert second.status == "denied"
    assert second.reason == "locked"
    assert second.lock_owner == "deploy-a"
    assert guard.lock_owner("20260521_add_index") == "deploy-a"


def test_completed_single_run_migration_is_not_executed_twice():
    guard = MigrationJobGuard()
    spec = MigrationSpec("20260521_backfill_accounts", single_run=True)

    assert guard.acquire(spec, owner="deploy-a").status == "acquired"
    assert guard.complete(spec.migration_id, owner="deploy-a").status == "completed"
    retry = guard.acquire(spec, owner="deploy-b")

    assert retry.status == "skipped"
    assert retry.reason == "already_completed"
    assert retry.lock_owner == "deploy-a"
    assert guard.is_completed(spec.migration_id)


def test_deployment_retry_resumes_from_recorded_migration_state():
    guard = MigrationJobGuard()
    completed = MigrationSpec("001_create_users")
    pending = MigrationSpec("002_add_email_index")
    executed = []

    guard.acquire(completed, owner="deploy-a")
    guard.complete(completed.migration_id, owner="deploy-a")

    decisions = guard.run_pending(
        [completed, pending],
        owner="deploy-b",
        runner=lambda spec: executed.append(spec.migration_id),
    )

    assert executed == ["002_add_email_index"]
    assert [decision.status for decision in decisions] == [
        "skipped",
        "acquired",
        "completed",
    ]
    assert guard.is_completed(completed.migration_id)
    assert guard.is_completed(pending.migration_id)
    assert guard.lock_owner(pending.migration_id) is None


def test_migration_specs_must_declare_idempotency_or_single_run_behavior():
    guard = MigrationJobGuard()
    spec = MigrationSpec("003_ambiguous", idempotent=False, single_run=False)

    with pytest.raises(ValueError, match="idempotent or single_run"):
        guard.acquire(spec, owner="deploy-a")
