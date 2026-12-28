"""Thread-safe in-memory ring buffer log store for the YERB Suite FastAPI sidecar."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal

LogLevel = Literal["info", "success", "warn", "error"]
_VALID_LEVELS: frozenset[str] = frozenset({"info", "success", "warn", "error"})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class LogEntry:
    id: int
    timestamp: str
    level: LogLevel
    source: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LogStore:
    """Thread-safe bounded ring buffer capturing sidecar and job lifecycle logs."""

    def __init__(self, max_entries: int = 500) -> None:
        self._lock = threading.RLock()
        self._entries: deque[LogEntry] = deque(maxlen=max(10, int(max_entries)))
        self._next_id = 1

    def append(self, level: LogLevel, source: str, message: str) -> dict[str, Any]:
        norm_level: LogLevel = level if level in _VALID_LEVELS else "info"
        with self._lock:
            entry = LogEntry(
                id=self._next_id,
                timestamp=_utc_now_iso(),
                level=norm_level,
                source=(source or "sidecar").strip() or "sidecar",
                message=str(message or ""),
            )
            self._next_id += 1
            self._entries.append(entry)
            return entry.to_dict()

    def list_entries(
        self,
        *,
        level: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        cap = max(1, min(int(limit), 500))
        norm_filter = (level or "").strip().lower()
        with self._lock:
            items = list(reversed(self._entries))
        if norm_filter and norm_filter in _VALID_LEVELS:
            items = [item for item in items if item.level == norm_filter]
        return [item.to_dict() for item in items[:cap]]

    def clear(self) -> int:
        with self._lock:
            count = len(self._entries)
            self._entries.clear()
            return count


__all__ = ["LogEntry", "LogLevel", "LogStore"]
