"""Thread-safe background job registry for the YERB Suite FastAPI sidecar."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
TERMINAL_STATUSES: frozenset[str] = frozenset({"completed", "failed", "cancelled"})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class JobRecord:
    job_id: str
    kind: str
    status: JobStatus = "queued"
    progress: float = 0.0  # 0.0 .. 1.0
    message: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    cancel_requested: bool = False
    created_at: str = field(default_factory=_utc_now_iso)
    updated_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class JobManager:
    """Manage long-running background operations with cooperative cancellation."""

    def __init__(
        self,
        *,
        on_event: Callable[[str, str, str], None] | None = None,
        on_finish: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, JobRecord] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._order: list[str] = []
        self._on_event = on_event
        self._on_finish = on_finish

    def _emit_event(self, level: str, source: str, message: str) -> None:
        cb = self._on_event
        if cb is None:
            return
        try:
            cb(level, source, message)
        except Exception:  # noqa: BLE001, S110
            pass

    def create_job(
        self,
        kind: str,
        *,
        payload: dict[str, Any] | None = None,
        message: str = "",
    ) -> JobRecord:
        job_id = uuid.uuid4().hex
        record = JobRecord(
            job_id=job_id,
            kind=kind,
            status="queued",
            progress=0.0,
            message=message,
            payload=dict(payload or {}),
        )
        with self._lock:
            self._jobs[job_id] = record
            self._cancel_events[job_id] = threading.Event()
            self._order.append(job_id)
        self._emit_event("info", kind, message or f"Queued {kind}")
        return JobRecord(**record.to_dict())

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return rec.to_dict() if rec is not None else None

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                self._jobs[jid].to_dict()
                for jid in reversed(self._order)
                if jid in self._jobs
            ]

    def update_progress(
        self,
        job_id: str,
        progress: float,
        message: str = "",
        *,
        status: JobStatus | None = None,
        extra_result: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None or rec.status in TERMINAL_STATUSES:
                return None
            rec.progress = max(0.0, min(1.0, float(progress)))
            if message:
                rec.message = message
            if status is not None:
                rec.status = status
            elif rec.status == "queued":
                rec.status = "running"
            if extra_result:
                merged = dict(rec.result or {})
                merged.update(extra_result)
                rec.result = merged
            rec.updated_at = _utc_now_iso()
            return rec.to_dict()

    def finish_job(
        self,
        job_id: str,
        *,
        status: JobStatus = "completed",
        result: dict[str, Any] | None = None,
        error: str | None = None,
        message: str = "",
    ) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                return None
            rec.status = status
            if status == "completed":
                rec.progress = 1.0
            if result is not None:
                rec.result = dict(result)
            if error is not None:
                rec.error = error
            if message:
                rec.message = message
            rec.updated_at = _utc_now_iso()
            snapshot = rec.to_dict()
        level = "success" if status == "completed" else "error" if status == "failed" else "warn"
        self._emit_event(level, snapshot["kind"], message or error or status)
        cb_finish = self._on_finish
        if cb_finish is not None:
            try:
                cb_finish(snapshot)
            except Exception:  # noqa: BLE001, S110
                pass
        return snapshot

    def request_cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            evt = self._cancel_events.get(job_id)
            if rec is None:
                return None
            rec.cancel_requested = True
            if evt is not None:
                evt.set()
            if rec.status == "queued":
                rec.status = "cancelled"
                rec.message = "Cancelled before start"
            rec.updated_at = _utc_now_iso()
            snapshot = rec.to_dict()
        self._emit_event("warn", snapshot["kind"], f"Cancel requested for {snapshot['kind']}")
        return snapshot

    def is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            evt = self._cancel_events.get(job_id)
            return bool(evt.is_set()) if evt is not None else False

    def run_in_thread(
        self,
        job_id: str,
        target: Callable[[str], Any],
    ) -> threading.Thread:
        def _runner() -> None:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                if rec.cancel_requested or rec.status == "cancelled":
                    rec.status = "cancelled"
                    rec.updated_at = _utc_now_iso()
                    return
                rec.status = "running"
                rec.updated_at = _utc_now_iso()
            try:
                target(job_id)
            except Exception as exc:
                self.finish_job(
                    job_id,
                    status="failed",
                    error=str(exc),
                    message=f"Job failed: {exc}",
                )

        t = threading.Thread(
            target=_runner,
            name=f"yerb-job-{job_id[:8]}",
            daemon=True,
        )
        t.start()
        return t


__all__ = ["TERMINAL_STATUSES", "JobManager", "JobRecord", "JobStatus"]
