"""
YERB Suite — NotificationCenter (Sprint 3 / C5).

Status bar'daki 🔔 butona tıklanınca açılan hafif bildirim popover'ı.

Kullanım
--------
::

    from utils.notification_center import NotificationCenter

    nc = NotificationCenter(parent=main_window)
    nc.push("Hash tamamlandı", level="ok")
    nc.push("Model yüklenemedi", level="err")

    # Status bar butonu
    btn.clicked.connect(nc.toggle)

API
---
- ``push(message, *, level, timestamp)`` — yeni bildirim ekle (en fazla MAX_NOTIFS).
- ``toggle()``                            — popover'ı aç/kapat.
- ``show_popover()`` / ``hide_popover()``
- ``clear()``                             — tüm bildirimleri sil.
- ``unread_count`` property               — okunmamış sayısı.
- ``unread_changed(int)`` Signal          — buton rozeti için.

Seviyeler: ``"ok"`` · ``"warn"`` · ``"err"`` · ``"info"`` (varsayılan).
"""

from __future__ import annotations

from datetime import datetime
from typing import List

from PySide6.QtCore import Qt, QPoint, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, register_theme_refresh_callback

MAX_NOTIFS = 50

_LEVEL_ICONS = {
    "ok":   "✓",
    "warn": "⚠",
    "err":  "✕",
    "info": "ℹ",
}
_LEVEL_COLORS = {
    "ok":   "accent_green",
    "warn": "accent_yellow",
    "err":  "error",
    "info": "accent_blue",
}

class _NotifItem:
    __slots__ = ("message", "level", "ts", "read")

    def __init__(self, message: str, level: str) -> None:
        self.message = message
        self.level   = level if level in _LEVEL_ICONS else "info"
        self.ts      = datetime.now().strftime("%H:%M:%S")
        self.read    = False

class NotificationCenter(QWidget):
    """Status bar 🔔 butonu + açılır bildirim listesi."""

    unread_changed = Signal(int)   # buton rozetini güncellemek için

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._notifs: List[_NotifItem] = []
        self._popover_visible = False
        self._popover: QWidget | None = None

        self._btn = QPushButton("🔔")
        self._btn.setFixedSize(28, 24)
        self._btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn.setFlat(True)
        self._btn.clicked.connect(self.toggle)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._btn)

        self._apply_btn_style()
        register_theme_refresh_callback(self.apply_theme)

    # ── Public API ───────────────────────────────────────────────────────────

    def push(self, message: str, *, level: str = "info") -> None:
        """Yeni bildirim ekle."""
        item = _NotifItem(message, level)
        self._notifs.insert(0, item)
        if len(self._notifs) > MAX_NOTIFS:
            self._notifs = self._notifs[:MAX_NOTIFS]
        self._update_btn_badge()
        if self._popover and self._popover_visible:
            self._rebuild_popover_content()
        self.unread_changed.emit(self.unread_count)

    def toggle(self) -> None:
        if self._popover_visible:
            self.hide_popover()
        else:
            self.show_popover()

    def show_popover(self) -> None:
        if self._popover is None:
            self._popover = self._build_popover()
        else:
            self._rebuild_popover_content()
        self._position_popover()
        self._popover.show()
        self._popover.raise_()
        self._popover_visible = True
        for n in self._notifs:
            n.read = True
        self._update_btn_badge()
        self.unread_changed.emit(0)

    def hide_popover(self) -> None:
        if self._popover:
            self._popover.hide()
        self._popover_visible = False

    def clear(self) -> None:
        self._notifs.clear()
        self._update_btn_badge()
        if self._popover and self._popover_visible:
            self._rebuild_popover_content()
        self.unread_changed.emit(0)

    @property
    def unread_count(self) -> int:
        return sum(1 for n in self._notifs if not n.read)

    def button(self) -> QPushButton:
        """Status bar'a eklenmek üzere buton widget'ı."""
        return self._btn

    def apply_theme(self) -> None:
        self._apply_btn_style()
        if self._popover:
            self._popover.setStyleSheet(self._popover_stylesheet())
            self._rebuild_popover_content()

    # ── Internal ────────────────────────────────────────────────────────────

    def _update_btn_badge(self) -> None:
        count = self.unread_count
        label = f"🔔{count}" if count > 0 else "🔔"
        self._btn.setText(label)
        self._apply_btn_style(unread=count > 0)

    def _apply_btn_style(self, unread: bool = False) -> None:
        accent = PALETTE.get("accent_blue", "#38BDF8") if unread \
            else PALETTE.get("text_dim", "#64748B")
        self._btn.setStyleSheet(
            f"QPushButton {{color:{accent};background:transparent;"
            "border:none;font-size:13px;padding:0 2px;}}"
            f"QPushButton:hover {{color:{PALETTE.get('text_primary','#E2E8F0')};}}"
        )

    def _build_popover(self) -> QWidget:
        pop = QWidget(self.parent())
        pop.setWindowFlags(Qt.WindowType.Popup)
        pop.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        pop.setMinimumWidth(320)
        pop.setMaximumHeight(400)

        outer = QVBoxLayout(pop)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Başlık
        hdr = QWidget()
        hdr.setObjectName("ncHeader")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 8, 8, 8)
        hdr_lbl = QLabel("Bildirimler")
        hdr_lbl.setObjectName("ncHeaderLbl")
        clr_btn = QPushButton("Temizle")
        clr_btn.setObjectName("ncClearBtn")
        clr_btn.setFlat(True)
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.clicked.connect(self.clear)
        hdr_lay.addWidget(hdr_lbl, 1)
        hdr_lay.addWidget(clr_btn)
        outer.addWidget(hdr)

        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setObjectName("ncDivider")
        outer.addWidget(div)

        # Scroll alanı
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._notif_container = QWidget()
        self._notif_layout = QVBoxLayout(self._notif_container)
        self._notif_layout.setContentsMargins(0, 0, 0, 0)
        self._notif_layout.setSpacing(0)
        self._notif_layout.addStretch()
        scroll.setWidget(self._notif_container)
        outer.addWidget(scroll, 1)

        pop.setStyleSheet(self._popover_stylesheet())
        self._rebuild_popover_content()
        return pop

    def _rebuild_popover_content(self) -> None:
        if not hasattr(self, "_notif_layout"):
            return
        while self._notif_layout.count() > 1:   # son stretch kalır
            item = self._notif_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self._notifs:
            empty = QLabel("Bildirim yok")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                f"color:{PALETTE.get('text_dim','#64748B')};font-size:12px;"
                "padding:16px;background:transparent;"
            )
            self._notif_layout.insertWidget(0, empty)
            return

        for notif in self._notifs:
            row = self._make_notif_row(notif)
            self._notif_layout.insertWidget(
                self._notif_layout.count() - 1, row
            )

    def _make_notif_row(self, notif: _NotifItem) -> QWidget:
        color_key = _LEVEL_COLORS.get(notif.level, "accent_blue")
        color = PALETTE.get(color_key, "#38BDF8")
        bg = PALETTE.get("bg_card", "#12122A")
        text = PALETTE.get("text_primary", "#E2E8F0")
        dim = PALETTE.get("text_dim", "#64748B")

        row = QWidget()
        row.setStyleSheet(
            f"QWidget {{background:{bg};border:none;}}"
            f"QWidget:hover {{background:{PALETTE.get('bg_card2','#131327')};}}"
        )
        lay = QHBoxLayout(row)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)

        icon_lbl = QLabel(_LEVEL_ICONS.get(notif.level, "ℹ"))
        icon_lbl.setFixedWidth(16)
        icon_lbl.setStyleSheet(
            f"color:{color};font-size:13px;font-weight:700;"
            "background:transparent;"
        )

        msg_lbl = QLabel(notif.message)
        msg_lbl.setWordWrap(True)
        msg_lbl.setStyleSheet(
            f"color:{text};font-size:12px;background:transparent;"
        )
        msg_lbl.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        ts_lbl = QLabel(notif.ts)
        ts_lbl.setStyleSheet(
            f"color:{dim};font-size:10px;background:transparent;"
        )

        lay.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(msg_lbl, 1)
        lay.addWidget(ts_lbl, 0, Qt.AlignmentFlag.AlignTop)

        # Alt çizgi
        line = QFrame(row)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(
            f"background:{PALETTE.get('border','#29324A')};max-height:1px;"
        )

        wrapper = QWidget()
        wrapper.setStyleSheet("background:transparent;")
        wlay = QVBoxLayout(wrapper)
        wlay.setContentsMargins(0, 0, 0, 0)
        wlay.setSpacing(0)
        wlay.addWidget(row)
        wlay.addWidget(line)
        return wrapper

    def _popover_stylesheet(self) -> str:
        bg = PALETTE.get("bg_panel", "#0D0D1F")
        border = PALETTE.get("border", "#29324A")
        text = PALETTE.get("text_primary", "#E2E8F0")
        dim = PALETTE.get("text_dim", "#64748B")
        return f"""
            QWidget {{
                background: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QLabel#ncHeaderLbl {{
                color: {text};
                font-size: 13px;
                font-weight: 700;
                background: transparent;
                border: none;
            }}
            QPushButton#ncClearBtn {{
                color: {dim};
                font-size: 11px;
                background: transparent;
                border: none;
            }}
            QPushButton#ncClearBtn:hover {{
                color: {text};
            }}
            QFrame#ncDivider {{
                background: {border};
                max-height: 1px;
            }}
        """

    def _position_popover(self) -> None:
        if not self._popover:
            return
        btn_global = self._btn.mapToGlobal(QPoint(0, 0))
        pop_h = self._popover.sizeHint().height()
        x = btn_global.x() - self._popover.minimumWidth() + self._btn.width()
        y = btn_global.y() - max(pop_h, 200) - 4
        self._popover.move(max(0, x), max(0, y))
