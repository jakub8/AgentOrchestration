import inspect

import pytest

from src.orchestrator.task_state import TaskStateScopeError, TaskStateStore


def test_task_state_ids_collide_safely_across_workspaces():
    store = TaskStateStore()

    alpha = store.upsert(
        workspace_id="workspace-alpha",
        task_id="task-123",
        state="running",
        data={"attempt": 1},
    )
    beta = store.upsert(
        workspace_id="workspace-beta",
        task_id="task-123",
        state="queued",
        data={"attempt": 0},
    )

    assert alpha.workspace_id == "workspace-alpha"
    assert beta.workspace_id == "workspace-beta"
    assert store.get(workspace_id="workspace-alpha", task_id="task-123").state == "running"
    assert store.get(workspace_id="workspace-beta", task_id="task-123").state == "queued"


def test_missing_workspace_scope_is_rejected_before_lookup_or_write():
    store = TaskStateStore()
    store.upsert(workspace_id="workspace-alpha", task_id="task-123", state="running")

    with pytest.raises(TaskStateScopeError, match="workspace_id is required"):
        store.get(workspace_id="", task_id="task-123")
    with pytest.raises(TaskStateScopeError, match="workspace_id is required"):
        store.upsert(workspace_id=" ", task_id="task-123", state="completed")

    assert store.get(workspace_id="workspace-alpha", task_id="task-123").state == "running"


def test_task_state_reads_do_not_fall_back_to_other_workspaces():
    store = TaskStateStore()
    store.upsert(workspace_id="workspace-alpha", task_id="task-123", state="failed")

    assert store.get(workspace_id="workspace-beta", task_id="task-123") is None
    assert store.list_for_workspace(workspace_id="workspace-beta") == []


def test_unscoped_access_is_blocked_by_method_signatures():
    store = TaskStateStore()
    store.upsert(workspace_id="workspace-alpha", task_id="task-123", state="running")

    with pytest.raises(TypeError):
        store.get(task_id="task-123")
    with pytest.raises(TypeError):
        store.upsert(task_id="task-123", state="completed")

    assert store.get(workspace_id="workspace-alpha", task_id="task-123").state == "running"
    assert not hasattr(store, "get_unscoped")
    assert not hasattr(store, "update_unscoped")


def test_public_task_id_operations_require_workspace_scope_in_signature():
    for name, method in inspect.getmembers(TaskStateStore, inspect.isfunction):
        if name.startswith("_") or name.endswith("_unscoped"):
            continue
        signature = inspect.signature(method)
        if "task_id" in signature.parameters:
            assert "workspace_id" in signature.parameters
            assert signature.parameters["workspace_id"].kind is inspect.Parameter.KEYWORD_ONLY
