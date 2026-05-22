import asyncio

import pytest

from src.orchestrator.scheduler import PriorityQueue, QueueCapacityError, TaskScheduler


def test_enqueue_releases_capacity_when_queue_push_rolls_back(monkeypatch):
    scheduler = TaskScheduler(queue_capacity_limits={"default": 1})
    queue = PriorityQueue()
    scheduler._queues["default"] = queue
    real_push = queue.push
    calls = 0

    def flaky_push(item, priority=0):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transaction failed")
        real_push(item, priority)

    monkeypatch.setattr(queue, "push", flaky_push)
    task = {"type": "rollback"}

    with pytest.raises(RuntimeError, match="transaction failed"):
        scheduler.enqueue(task)

    assert scheduler.queue_capacity_used("default") == 0
    assert "id" not in task
    assert "enqueued_at" not in task
    assert task["last_enqueue_decision"] == {
        "reason": "enqueue_rollback",
        "queue": "default",
        "capacity_limited": True,
        "limit": 1,
        "used": 0,
    }

    task_id = scheduler.enqueue(task)

    assert scheduler.queue_capacity_used("default") == 1
    assert task["id"] == task_id
    assert task["last_enqueue_decision"]["reason"] == "enqueued"


def test_queue_capacity_rejects_without_task_lifecycle_mutation_and_reopens_on_dequeue():
    scheduler = TaskScheduler(queue_capacity_limits={"default": 1})
    first_id = scheduler.enqueue({"type": "first"})
    second = {"type": "second"}

    with pytest.raises(QueueCapacityError):
        scheduler.enqueue(second)

    assert scheduler.queue_capacity_used("default") == 1
    assert "id" not in second
    assert "enqueued_at" not in second
    assert second["last_enqueue_decision"] == {
        "reason": "queue_capacity_limit",
        "queue": "default",
        "capacity_limited": True,
        "limit": 1,
        "used": 1,
    }

    task = asyncio.run(scheduler.dequeue())

    assert task["id"] == first_id
    assert scheduler.queue_capacity_used("default") == 0
    assert scheduler.enqueue(second) == second["id"]
