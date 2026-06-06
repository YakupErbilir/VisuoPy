"""
YERB Suite — SegmentedControl (Sprint 4 / D3).

QTabWidget yerine kullanılabilen hafif segmentli kontrol widgeti.
Her segment bir seçenek; aktif segment vurgulanır.

Kullanım
--------
::

    from utils.segmented_control import SegmentedControl

    seg = SegmentedControl(["Temel", "Model"], parent=self)
    seg.current_changed.connect(lambda i: print("Seçili:", i))
    # Mevcut index
    print(seg.current_index())
    # Programatik değiştir
    seg.set_current(1)

API
---
- ``SegmentedControl(labels, *, current=0, parent)``
- ``current_changed(int)``      — Signal
- ``current_index() -> int``
- ``set_current(int)``
- ``set_labels(list[str])``     — label metinlerini güncelle
- ``apply_theme()``             — PALETTE değişince yenile
"""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget

from utils.ui_components import PALETTE

class SegmentedControl(QWidget):
    """Yatay segmentli sekme kontrolü — QTabWidget'ın görsel alternatifi."""

    current_changed = Signal(int)

    def __init__(
        self,
        labels: List[str],
        *,
        current: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._current = -1
        self._btns: List[QPushButton] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        for i, label in enumerate(labels):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(32)
            btn.clicked.connect(lambda _checked, idx=i: self.set_current(idx))
            self._btns.append(btn)
            lay.addWidget(btn)

        self._apply_btn_styles()
        self.set_current(max(0, min(current, len(self._btns) - 1)))

    # ── Public API ────────────────────────────────────────────────────────────

    def current_index(self) -> int:
        return self._current

    def set_current(self, index: int) -> None:
        if index == self._current:
            return
        if not (0 <= index < len(self._btns)):
            return
        self._current = index
        for i, btn in enumerate(self._btns):
            btn.setChecked(i == index)
        self._apply_btn_styles()
        self.current_changed.emit(index)

    def set_labels(self, labels: List[str]) -> None:
        for i, btn in enumerate(self._btns):
            if i < len(labels):
                btn.setText(labels[i])

    def apply_theme(self) -> None:
        self._apply_btn_styles()

    # ── Internal ─────────────────────────────────────────────────────────────

    def _apply_btn_styles(self) -> None:
        p = PALETTE
        bg_active   = p.get("nav_active_bg",   "#1E2235")
        bg_inactive = p.get("bg_card",         "#12122A")
        border      = p.get("border",          "#29324A")
        text_active = p.get("text_primary",    "#E2E8F0")
        text_dim    = p.get("text_secondary",  "#94A3B8")
        accent      = p.get("accent_blue",     "#38BDF8")
        n = len(self._btns)

        for i, btn in enumerate(self._btns):
            is_active = (i == self._current)
            # Köşe yuvarlatma — sadece uç butonlar
            if n == 1:
                radius = "8px"
            elif i == 0:
                radius = "8px 0 0 8px"
            elif i == n - 1:
                radius = "0 8px 8px 0"
            else:
                radius = "0"

            left_border = "" if i == 0 else f"border-left: 1px solid {border};"

            if is_active:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  background: {bg_active};"
                    f"  color: {text_active};"
                    f"  border: 2px solid {accent};"
                    f"  {left_border}"
                    f"  border-radius: {radius};"
                    f"  font-size: 12px; font-weight: 700;"
                    f"  padding: 0 14px;"
                    f"}}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  background: {bg_inactive};"
                    f"  color: {text_dim};"
                    f"  border: 1px solid {border};"
                    f"  {left_border}"
                    f"  border-radius: {radius};"
                    f"  font-size: 12px;"
                    f"  padding: 0 14px;"
                    f"}}"
                    f"QPushButton:hover {{"
                    f"  color: {text_active};"
                    f"  background: {p.get('bg_card2', '#131327')};"
                    f"}}"
                )
