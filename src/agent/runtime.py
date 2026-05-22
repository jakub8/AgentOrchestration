"""Agent Runtime — Manages agent process lifecycle."""

import json
import os
import signal
import subprocess
import logging
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)


class RuntimeState(Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    CRASHED = "crashed"


class TraceAggregationError(RuntimeError):
    pass


class TraceAggregator:
    def __init__(self, max_trace_bytes: int = 1024 * 1024):
        if max_trace_bytes < 1:
            raise ValueError("max trace bytes must be positive")
        self.max_trace_bytes = max_trace_bytes
        self._traces: Dict[str, List[Dict[str, Any]]] = {}
        self._outcomes: Dict[str, Dict[str, Any]] = {}

    def aggregate(self, trace_id: str, spans: Iterable[Dict[str, Any]], attempt_id: str) -> Dict[str, Any]:
        accepted: List[Dict[str, Any]] = []
        total_bytes = 0
        span_count = 0

        for span in spans:
            span_count += 1
            span_size = self._span_size(span)
            if total_bytes + span_size > self.max_trace_bytes:
                self._record_outcome(attempt_id, trace_id, "rejected", total_bytes, span_count)
                raise TraceAggregationError("trace aggregation memory limit exceeded")
            accepted.append(dict(span))
            total_bytes += span_size

        self._traces[trace_id] = accepted
        self._record_outcome(attempt_id, trace_id, "completed", total_bytes, span_count)
        return {
            "trace_id": trace_id,
            "span_count": len(accepted),
            "bytes": total_bytes,
        }

    def outcome(self, attempt_id: str) -> Optional[Dict[str, Any]]:
        outcome = self._outcomes.get(attempt_id)
        return dict(outcome) if outcome else None

    def trace_span_count(self, trace_id: str) -> int:
        return len(self._traces.get(trace_id, ()))

    def _span_size(self, span: Dict[str, Any]) -> int:
        return len(json.dumps(span, sort_keys=True, default=str).encode("utf-8"))

    def _record_outcome(
        self,
        attempt_id: str,
        trace_id: str,
        status: str,
        bytes_used: int,
        span_count: int,
    ) -> None:
        self._outcomes[attempt_id] = {
            "attempt_id": attempt_id,
            "trace_id": trace_id,
            "status": status,
            "bytes": bytes_used,
            "span_count": span_count,
            "limit": self.max_trace_bytes,
        }


class AgentRuntime:
    def __init__(self, max_trace_bytes: int = 1024 * 1024):
        self._processes: Dict[str, subprocess.Popen] = {}
        self._states: Dict[str, RuntimeState] = {}
        self._trace_aggregator = TraceAggregator(max_trace_bytes=max_trace_bytes)

    def start(self, agent_id: str, command: list, env: Optional[Dict] = None) -> bool:
        if agent_id in self._processes and self._processes[agent_id].poll() is None:
            logger.warning(f"Agent {agent_id} is already running")
            return False

        self._states[agent_id] = RuntimeState.STARTING
        process_env = os.environ.copy()
        if env:
            process_env.update(env)
        process_env["AO_AGENT_ID"] = agent_id

        try:
            proc = subprocess.Popen(
                command,
                env=process_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self._processes[agent_id] = proc
            self._states[agent_id] = RuntimeState.RUNNING
            logger.info(f"Agent {agent_id} started (PID: {proc.pid})")
            return True
        except Exception as e:
            self._states[agent_id] = RuntimeState.CRASHED
            logger.error(f"Failed to start agent {agent_id}: {e}")
            return False

    def stop(self, agent_id: str, timeout: int = 10) -> bool:
        proc = self._processes.get(agent_id)
        if not proc or proc.poll() is not None:
            return False

        self._states[agent_id] = RuntimeState.STOPPING
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

        self._states[agent_id] = RuntimeState.STOPPED
        logger.info(f"Agent {agent_id} stopped")
        return True

    def get_state(self, agent_id: str) -> RuntimeState:
        proc = self._processes.get(agent_id)
        if proc and proc.poll() is not None:
            self._states[agent_id] = RuntimeState.CRASHED
        return self._states.get(agent_id, RuntimeState.STOPPED)

    def is_running(self, agent_id: str) -> bool:
        proc = self._processes.get(agent_id)
        return proc is not None and proc.poll() is None

    def aggregate_trace(self, trace_id: str, spans: Iterable[Dict[str, Any]], attempt_id: str) -> Dict[str, Any]:
        return self._trace_aggregator.aggregate(trace_id, spans, attempt_id)

    def trace_aggregation_outcome(self, attempt_id: str) -> Optional[Dict[str, Any]]:
        return self._trace_aggregator.outcome(attempt_id)

    def trace_span_count(self, trace_id: str) -> int:
        return self._trace_aggregator.trace_span_count(trace_id)

# 2019-01-11T10:56:26 update

# 2019-01-22T16:22:30 update

# 2019-03-06T18:13:59 update

# 2019-03-15T11:30:26 update

# 2019-03-18T11:22:04 update

# 2019-03-29T09:30:22 update

# 2019-05-06T17:17:42 update

# 2019-07-08T10:46:12 update

# 2019-10-30T15:01:34 update

# 2019-11-21T11:46:57 update

# 2019-12-09T13:23:07 update

# 2020-02-18T14:01:01 update

# 2020-02-19T11:51:07 update

# 2020-02-27T18:21:42 update

# 2020-03-11T12:29:19 update

# 2020-04-13T09:40:09 update

# 2020-06-16T14:21:27 update

# 2020-08-12T12:56:50 update

# 2020-08-13T09:41:21 update

# 2020-09-10T08:08:18 update

# 2020-10-02T12:22:16 update

# 2020-10-14T13:05:00 update

# 2020-10-19T14:32:13 update

# 2021-02-11T08:23:22 update

# 2021-02-19T19:20:29 update

# 2021-03-24T19:22:02 update

# 2021-09-03T16:39:23 update

# 2021-10-11T10:52:21 update

# 2021-12-13T09:33:23 update

# 2022-01-04T11:11:07 update

# 2022-07-31T15:24:35 update

# 2022-08-05T19:33:09 update

# 2022-10-07T20:08:25 update

# 2022-10-20T09:57:32 update

# 2023-01-06T17:26:45 update

# 2023-01-12T18:21:36 update

# 2023-03-30T19:52:43 update

# 2023-06-06T16:53:33 update

# 2023-09-21T18:21:37 update

# 2024-01-02T10:34:11 update

# 2024-01-04T10:43:54 update

# 2024-03-28T11:14:49 update

# 2024-04-22T10:30:24 update

# 2024-05-16T14:19:27 update

# 2024-06-04T10:50:47 update

# 2024-08-08T20:51:15 update

# 2024-10-14T18:24:05 update

# 2024-10-28T09:06:13 update

# 2024-12-27T18:03:47 update

# 2025-01-03T09:46:58 update

# 2025-01-20T08:28:48 update

# 2025-02-21T20:23:27 update

# 2025-04-25T13:08:47 update

# 2025-06-11T20:55:12 update

# 2025-06-16T17:35:40 update

# 2025-08-01T19:25:37 update

# 2025-08-27T20:53:40 update

# 2026-01-15T13:31:14 update

# 2026-02-06T16:29:56 update

# 2026-04-02T10:52:38 update
