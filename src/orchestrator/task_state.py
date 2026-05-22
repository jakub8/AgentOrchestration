"""Workspace-scoped task state storage."""

import time
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Dict, List, Optional, Tuple


class TaskStateScopeError(ValueError):
    """Raised when task state access is attempted without a valid workspace."""


@dataclass(frozen=True)
class TaskStateRecord:
    workspace_id: str
    task_id: str
    state: str
    data: Dict[str, Any] = field(default_factory=dict)
    version: int = 1
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "task_id": self.task_id,
            "state": self.state,
            "data": dict(self.data),
            "version": self.version,
            "updated_at": self.updated_at,
        }


class TaskStateStore:
    """Task state repository that makes workspace scope part of every key."""

    def __init__(self):
        self._records: Dict[Tuple[str, str], TaskStateRecord] = {}
        self._lock = RLock()

    def upsert(
        self,
        *,
        workspace_id: str,
        task_id: str,
        state: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> TaskStateRecord:
        key = self._scoped_key(workspace_id, task_id)
        self._validate_identifier("state", state)

        with self._lock:
            current = self._records.get(key)
            version = current.version + 1 if current else 1
            record = TaskStateRecord(
                workspace_id=key[0],
                task_id=key[1],
                state=state.strip(),
                data=dict(data or {}),
                version=version,
            )
            self._records[key] = record
            return record

    def get(self, *, workspace_id: str, task_id: str) -> Optional[TaskStateRecord]:
        key = self._scoped_key(workspace_id, task_id)
        with self._lock:
            return self._records.get(key)

    def delete(self, *, workspace_id: str, task_id: str) -> bool:
        key = self._scoped_key(workspace_id, task_id)
        with self._lock:
            return self._records.pop(key, None) is not None

    def list_for_workspace(self, *, workspace_id: str) -> List[TaskStateRecord]:
        workspace = self._validate_identifier("workspace_id", workspace_id)
        with self._lock:
            return [
                record
                for (record_workspace, _), record in self._records.items()
                if record_workspace == workspace
            ]

    def _scoped_key(self, workspace_id: str, task_id: str) -> Tuple[str, str]:
        return (
            self._validate_identifier("workspace_id", workspace_id),
            self._validate_identifier("task_id", task_id),
        )

    @staticmethod
    def _validate_identifier(name: str, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise TaskStateScopeError(f"{name} is required")
        return value.strip()
