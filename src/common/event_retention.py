"""Lifecycle event retention with separate operational and audit stores."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple


JsonDict = Dict[str, Any]


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _copy_payload(payload: Optional[JsonDict]) -> JsonDict:
    if payload is None:
        return {}
    return json.loads(_canonical_json(payload))


@dataclass(frozen=True)
class RetentionPolicy:
    operational_log_ttl_seconds: float = 7 * 24 * 60 * 60
    audit_record_ttl_seconds: Optional[float] = 365 * 24 * 60 * 60

    def __post_init__(self) -> None:
        if self.operational_log_ttl_seconds <= 0:
            raise ValueError("operational_log_ttl_seconds must be positive")
        if self.audit_record_ttl_seconds is not None:
            if self.audit_record_ttl_seconds <= 0:
                raise ValueError("audit_record_ttl_seconds must be positive")
            if self.audit_record_ttl_seconds < self.operational_log_ttl_seconds:
                raise ValueError("audit retention must not be shorter than operational retention")


@dataclass(frozen=True)
class LifecycleEvent:
    event_type: str
    task_id: str
    source: str
    timestamp: float
    payload_json: str

    @classmethod
    def create(
        cls,
        event_type: str,
        task_id: str,
        source: str,
        payload: Optional[JsonDict] = None,
        timestamp: Optional[float] = None,
    ) -> "LifecycleEvent":
        return cls(
            event_type=event_type,
            task_id=task_id,
            source=source,
            timestamp=time.time() if timestamp is None else timestamp,
            payload_json=_canonical_json(_copy_payload(payload)),
        )

    @property
    def payload(self) -> JsonDict:
        return json.loads(self.payload_json)

    def material(self) -> JsonDict:
        return {
            "event_type": self.event_type,
            "payload": self.payload,
            "source": self.source,
            "task_id": self.task_id,
            "timestamp": self.timestamp,
        }


@dataclass(frozen=True)
class OperationalLogRecord:
    event_type: str
    task_id: str
    source: str
    timestamp: float
    payload_json: str

    @classmethod
    def from_event(cls, event: LifecycleEvent) -> "OperationalLogRecord":
        return cls(
            event_type=event.event_type,
            task_id=event.task_id,
            source=event.source,
            timestamp=event.timestamp,
            payload_json=event.payload_json,
        )

    @property
    def payload(self) -> JsonDict:
        return json.loads(self.payload_json)


@dataclass(frozen=True)
class AuditRecord:
    sequence: int
    event_type: str
    task_id: str
    source: str
    timestamp: float
    payload_json: str
    previous_digest: Optional[str]
    digest: str

    @property
    def payload(self) -> JsonDict:
        return json.loads(self.payload_json)

    def material(self) -> JsonDict:
        return {
            "event": {
                "event_type": self.event_type,
                "payload": self.payload,
                "source": self.source,
                "task_id": self.task_id,
                "timestamp": self.timestamp,
            },
            "previous_digest": self.previous_digest,
            "sequence": self.sequence,
        }


class OperationalLogStore:
    def __init__(self) -> None:
        self._records: List[OperationalLogRecord] = []

    def append(self, event: LifecycleEvent) -> OperationalLogRecord:
        record = OperationalLogRecord.from_event(event)
        self._records.append(record)
        return record

    def records(self) -> Tuple[OperationalLogRecord, ...]:
        return tuple(self._records)

    def compact_before(self, cutoff_timestamp: float) -> int:
        original_count = len(self._records)
        self._records = [
            record for record in self._records
            if record.timestamp >= cutoff_timestamp
        ]
        return original_count - len(self._records)


class AuditRecordStore:
    def __init__(self) -> None:
        self._records: List[AuditRecord] = []

    def append(self, event: LifecycleEvent) -> AuditRecord:
        previous_digest = self._records[-1].digest if self._records else None
        sequence = len(self._records) + 1
        material = {
            "event": event.material(),
            "previous_digest": previous_digest,
            "sequence": sequence,
        }
        digest = hashlib.sha256(_canonical_json(material).encode("utf-8")).hexdigest()
        record = AuditRecord(
            sequence=sequence,
            event_type=event.event_type,
            task_id=event.task_id,
            source=event.source,
            timestamp=event.timestamp,
            payload_json=event.payload_json,
            previous_digest=previous_digest,
            digest=digest,
        )
        self._records.append(record)
        return record

    def records(self) -> Tuple[AuditRecord, ...]:
        return tuple(self._records)

    def verify_integrity(self) -> bool:
        previous_digest: Optional[str] = None
        for sequence, record in enumerate(self._records, start=1):
            if record.sequence != sequence or record.previous_digest != previous_digest:
                return False
            expected = hashlib.sha256(
                _canonical_json(record.material()).encode("utf-8")
            ).hexdigest()
            if record.digest != expected:
                return False
            previous_digest = record.digest
        return True


class EventRetentionPipeline:
    def __init__(
        self,
        policy: Optional[RetentionPolicy] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.policy = policy or RetentionPolicy()
        self.clock = clock
        self.operational_logs = OperationalLogStore()
        self.audit_records = AuditRecordStore()

    def record_task_event(
        self,
        event_type: str,
        task_id: str,
        payload: Optional[JsonDict] = None,
        source: str = "orchestrator",
    ) -> LifecycleEvent:
        event = LifecycleEvent.create(
            event_type=event_type,
            task_id=task_id,
            source=source,
            payload=payload,
            timestamp=self.clock(),
        )
        self.operational_logs.append(event)
        self.audit_records.append(event)
        return event

    def cleanup_operational_logs(self, now: Optional[float] = None) -> int:
        cleanup_time = self.clock() if now is None else now
        cutoff = cleanup_time - self.policy.operational_log_ttl_seconds
        return self.operational_logs.compact_before(cutoff)

    def export_audit_records(self) -> Iterable[AuditRecord]:
        return self.audit_records.records()
