"""Migration execution guard for deployment retries."""

import time
from dataclasses import dataclass
from threading import RLock
from typing import Callable, Dict, Iterable, List, Optional


@dataclass(frozen=True)
class MigrationSpec:
    migration_id: str
    idempotent: bool = False
    single_run: bool = True


@dataclass(frozen=True)
class MigrationDecision:
    migration_id: str
    owner: str
    status: str
    reason: str
    lock_owner: Optional[str] = None


class MigrationJobGuard:
    """Tracks migration locks and durable completion state."""

    def __init__(self):
        self._lock = RLock()
        self._locks: Dict[str, str] = {}
        self._completed: Dict[str, Dict[str, object]] = {}
        self._audit_log: List[Dict[str, object]] = []

    def acquire(self, spec: MigrationSpec, owner: str) -> MigrationDecision:
        migration_id = self._validate_spec(spec)
        owner = self._validate_owner(owner)
        with self._lock:
            if migration_id in self._completed and spec.single_run:
                return self._decision(
                    migration_id,
                    owner,
                    "skipped",
                    "already_completed",
                    self._completed[migration_id]["owner"],
                )
            lock_owner = self._locks.get(migration_id)
            if lock_owner and lock_owner != owner:
                return self._decision(
                    migration_id,
                    owner,
                    "denied",
                    "locked",
                    lock_owner,
                )
            self._locks[migration_id] = owner
            return self._decision(migration_id, owner, "acquired", "lock_acquired", owner)

    def complete(self, migration_id: str, owner: str) -> MigrationDecision:
        migration_id = self._validate_id(migration_id)
        owner = self._validate_owner(owner)
        with self._lock:
            lock_owner = self._locks.get(migration_id)
            if lock_owner != owner:
                return self._decision(
                    migration_id,
                    owner,
                    "denied",
                    "lock_owner_mismatch",
                    lock_owner,
                )
            self._completed[migration_id] = {
                "migration_id": migration_id,
                "owner": owner,
                "completed_at": time.time(),
            }
            self._locks.pop(migration_id, None)
            return self._decision(migration_id, owner, "completed", "completed", owner)

    def fail(self, migration_id: str, owner: str, reason: str = "failed") -> MigrationDecision:
        migration_id = self._validate_id(migration_id)
        owner = self._validate_owner(owner)
        with self._lock:
            lock_owner = self._locks.get(migration_id)
            if lock_owner != owner:
                return self._decision(
                    migration_id,
                    owner,
                    "denied",
                    "lock_owner_mismatch",
                    lock_owner,
                )
            self._locks.pop(migration_id, None)
            return self._decision(migration_id, owner, "failed", self._validate_reason(reason), owner)

    def run_pending(
        self,
        specs: Iterable[MigrationSpec],
        owner: str,
        runner: Callable[[MigrationSpec], None],
    ) -> List[MigrationDecision]:
        decisions = []
        for spec in specs:
            acquired = self.acquire(spec, owner)
            decisions.append(acquired)
            if acquired.status != "acquired":
                continue
            try:
                runner(spec)
            except Exception:
                self.fail(spec.migration_id, owner, reason="runner_failed")
                raise
            decisions.append(self.complete(spec.migration_id, owner))
        return decisions

    def is_completed(self, migration_id: str) -> bool:
        migration_id = self._validate_id(migration_id)
        with self._lock:
            return migration_id in self._completed

    def lock_owner(self, migration_id: str) -> Optional[str]:
        migration_id = self._validate_id(migration_id)
        with self._lock:
            return self._locks.get(migration_id)

    def audit_log(self) -> List[Dict[str, object]]:
        with self._lock:
            return [dict(entry) for entry in self._audit_log]

    def _decision(
        self,
        migration_id: str,
        owner: str,
        status: str,
        reason: str,
        lock_owner: Optional[str],
    ) -> MigrationDecision:
        decision = MigrationDecision(migration_id, owner, status, reason, lock_owner)
        self._audit_log.append(
            {
                "migration_id": migration_id,
                "owner": owner,
                "status": status,
                "reason": reason,
                "lock_owner": lock_owner,
            }
        )
        return decision

    def _validate_spec(self, spec: MigrationSpec) -> str:
        if not isinstance(spec, MigrationSpec):
            raise ValueError("migration spec is required")
        if not spec.idempotent and not spec.single_run:
            raise ValueError("migration must declare idempotent or single_run behavior")
        return self._validate_id(spec.migration_id)

    @staticmethod
    def _validate_id(migration_id: str) -> str:
        if not isinstance(migration_id, str) or not migration_id.strip():
            raise ValueError("migration_id is required")
        return migration_id.strip()

    @staticmethod
    def _validate_owner(owner: str) -> str:
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("owner is required")
        return owner.strip()

    @staticmethod
    def _validate_reason(reason: str) -> str:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason is required")
        return reason.strip()
