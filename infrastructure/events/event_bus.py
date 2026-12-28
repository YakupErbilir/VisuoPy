from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable

_logger = logging.getLogger(__name__)

@dataclass
class AppEvent:
    topic: str
    payload: dict[str, Any]

class EventBus:
    """Simple in-process pub/sub for decoupled UI-service communication."""

    def __init__(self) -> None:
        self._subs: dict[str, list[Callable[[AppEvent], None]]] = defaultdict(list)

    def subscribe(self, topic: str, callback: Callable[[AppEvent], None]) -> None:
        if callback not in self._subs[topic]:
            self._subs[topic].append(callback)

    def unsubscribe(self, topic: str, callback: Callable[[AppEvent], None]) -> None:
        if topic in self._subs and callback in self._subs[topic]:
            self._subs[topic].remove(callback)

    def publish(self, topic: str, payload: dict[str, Any] | None = None) -> None:
        event = AppEvent(topic=topic, payload=payload or {})
        for callback in list(self._subs.get(topic, [])):
            try:
                callback(event)
            except Exception:
                # Event delivery should not crash UI flow, but log for observability.
                _logger.exception("EventBus subscriber failed for topic=%s", topic)

event_bus = EventBus()

def settings_updated_payload(
    keys: list[str],
    values: dict[str, Any],
    *,
    source: str = "unknown",
) -> dict[str, Any]:
    """`settings.updated` payload semasi icin yardimci."""
    safe_keys = [str(k) for k in keys]
    safe_values = {str(k): v for k, v in values.items()}
    return {
        "source": str(source),
        "keys": safe_keys,
        "values": safe_values,
    }

