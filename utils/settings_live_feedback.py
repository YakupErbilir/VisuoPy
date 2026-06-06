"""
Canli ayar degisikligi yardimcilari.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

class LiveSettingsHelper(QObject):
    """Ayar guncelleme + opsiyonel debounce bilgilendirme yardimcisi."""

    def __init__(
        self,
        load_settings: Callable[[], dict],
        save_settings: Callable[[dict], None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._load = load_settings
        self._save = save_settings
        self._timers: dict[str, QTimer] = {}

    def update(self, values: dict) -> dict:
        settings = self._load()
        settings.update(values)
        self._save(settings)
        return settings

    def debounce(self, key: str, interval_ms: int, callback: Callable[[], None]) -> None:
        timer = self._timers.get(key)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(callback)
            self._timers[key] = timer
        timer.start(max(1, int(interval_ms)))
