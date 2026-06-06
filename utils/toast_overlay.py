"""
Hafif toast katmanı — ana içerik alanının alt-ortasında, tıklamayı engellemez.

A6 / Sprint 3:
  - FIFO kuyruk: en fazla QUEUE_CAP (3) mesaj bekler; aşan mesajlar silinir.
  - Mevcut toast biterken kuyruktaki sonraki otomatik gösterilir.
  - ``show_message()`` → ``enqueue()``'ya delegate eder (geriye dönük uyumlu).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque

from PySide6.QtCore import QAbstractAnimation, Qt, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from utils.motion_profile import motion_duration, normalize_motion_profile
from utils.ui_components import PALETTE, register_theme_refresh_callback
from utils.translations import tr

QUEUE_CAP: int = 3

@dataclass
class _ToastItem:
    message: str
    level: str = "info"
    duration_ms: int = 3800
    motion_profile: str = "normal"
    animations_enabled: bool = True

class ToastOverlay(QWidget):
    """Şeffaf üst widget; yalnızca QLabel görünür. Parent boyutuna göre konumlanır.

    A6: FIFO kuyruğu (maks QUEUE_CAP=3). `enqueue()` kullan; `show_message()`
    geriye dönük uyumluluk için korunur.
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._last_level = "info"
        self._label = QLabel(self)
        self._label.setObjectName("toastLabel")
        self._label.setWordWrap(True)
        self._label.setMaximumWidth(440)
        self._label.hide()

        self._opacity = QGraphicsOpacityEffect(self._label)
        self._label.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)

        self._fade_anim: QPropertyAnimation | None = None
        self._current_motion_profile = "normal"
        self._animations_enabled = True
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._start_fade_out)

        # A6: FIFO kuyruk
        self._queue: Deque[_ToastItem] = deque()
        self._showing = False

        register_theme_refresh_callback(self._on_theme_changed)

    def _on_theme_changed(self) -> None:
        self._apply_border_style()

    def _apply_border_style(self) -> None:
        colors = {
            "ok": PALETTE.get("accent_green", "#4ADE80"),
            "warn": PALETTE.get("accent_yellow", "#FCD34D"),
            "err": PALETTE.get("error", "#F87171"),
            "info": PALETTE.get("accent_blue", "#38BDF8"),
        }
        border = colors.get(self._last_level, colors["info"])
        self._label.setStyleSheet(
            f"""
            QLabel#toastLabel {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 12px;
            }}
            """
        )

    # ── Public API ────────────────────────────────────────────────────────

    def enqueue(
        self,
        message: str,
        level: str = "info",
        duration_ms: int = 3800,
        *,
        motion_profile: str = "normal",
        animations_enabled: bool = True,
    ) -> None:
        """Mesajı FIFO kuyruğuna ekle (maks QUEUE_CAP=3). Kuyruk doluysa en eski düşer."""
        if len(self._queue) >= QUEUE_CAP:
            self._queue.popleft()
        self._queue.append(
            _ToastItem(
                message=message,
                level=level if level in ("ok", "warn", "err", "info") else "info",
                duration_ms=max(1200, int(duration_ms)),
                motion_profile=normalize_motion_profile(motion_profile),
                animations_enabled=bool(animations_enabled),
            )
        )
        if not self._showing:
            self._show_next()

    def show_message(
        self,
        message: str,
        level: str = "info",
        duration_ms: int = 3800,
        *,
        motion_profile: str = "normal",
        animations_enabled: bool = True,
    ) -> None:
        """Geriye dönük uyumlu; `enqueue()` delegate eder."""
        self.enqueue(
            message, level, duration_ms,
            motion_profile=motion_profile,
            animations_enabled=animations_enabled,
        )

    def queue_size(self) -> int:
        """Bekleyen mesaj sayısı (gösterilen dahil değil)."""
        return len(self._queue)

    def clear_queue(self) -> None:
        """Tüm bekleyen mesajları iptal et (gösterilen tamamlanır)."""
        self._queue.clear()

    # ── Internal ──────────────────────────────────────────────────────────

    def _show_next(self) -> None:
        if not self._queue:
            self._showing = False
            return
        item = self._queue.popleft()
        self._showing = True
        self._hide_timer.stop()
        if self._fade_anim and self._fade_anim.state() == QAbstractAnimation.State.Running:
            self._fade_anim.stop()
            try:
                self._fade_anim.finished.disconnect()
            except TypeError:
                pass

        self._last_level = item.level
        self._apply_border_style()
        self._label.setText(item.message)
        self._label.adjustSize()
        self._label.show()
        self._opacity.setOpacity(1.0)
        self._reposition()
        self.raise_()
        self._current_motion_profile = item.motion_profile
        self._animations_enabled = item.animations_enabled
        self._hide_timer.start(item.duration_ms)

    def _start_fade_out(self) -> None:
        if self._fade_anim and self._fade_anim.state() == QAbstractAnimation.State.Running:
            self._fade_anim.stop()
        fade_ms = motion_duration(
            200,
            getattr(self, "_current_motion_profile", "normal"),
            animations_enabled=getattr(self, "_animations_enabled", True),
            minimum_ms=80,
        )
        if fade_ms <= 0:
            self._on_fade_finished()
            return
        self._fade_anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade_anim.setDuration(fade_ms)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self._on_fade_finished)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        self._label.hide()
        self._opacity.setOpacity(0.0)
        self._showing = False
        if self._fade_anim is not None:
            try:
                self._fade_anim.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
        # Kuyrukta bekleyen mesaj varsa otomatik göster
        if self._queue:
            self._show_next()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition()

    def _reposition(self) -> None:
        if not self._label.isVisible():
            return
        margin = 16
        max_w = max(200, self.width() - 2 * margin)
        self._label.setMaximumWidth(max_w)
        self._label.adjustSize()
        x = max(margin, (self.width() - self._label.width()) // 2)
        y = self.height() - self._label.height() - margin
        y = max(margin, y)
        self._label.move(x, y)

def panel_label_for_toast(panel_id: str) -> str:
    """event_bus payload 'panel' teknik id → menü başlığı."""
    keys = {
        "hash": "menu_hash",
        "analyzer": "menu_analyzer",
        "image_quality_enhancer": "menu_image_quality_enhancer",
        "renamer": "menu_renamer",
        "resizer": "menu_resizer",
        "editor": "menu_editor",
        "home": "menu_home",
        "profile": "menu_profile",
        "settings": "menu_settings",
        "scenario": "toast_panel_scenario",
    }
    key = keys.get(panel_id, "")
    return tr(key) if key else panel_id
