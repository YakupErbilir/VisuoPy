"""
YERB Suite — ThemeGrid (Sprint 5 / B1).

QComboBox yerine renk swatch'lı görsel tema seçici.
Standard ve Experimental gruplara ayrılır.

Kullanım
--------
::

    from utils.theme_grid import ThemeGrid

    grid = ThemeGrid(current_theme_id="dark", parent=self)
    grid.theme_selected.connect(lambda tid: print("Seçilen:", tid))

API
---
- ``ThemeGrid(current_theme_id, parent)``
- ``theme_selected(str)``   — Signal, tema id'si
- ``current_theme() -> str``
- ``set_current(theme_id: str)``
- ``apply_theme()``
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, THEMES_META, THEME_IDS

class _ThemeSwatch(QPushButton):
    """Tek bir tema için renk dairesel düğme + isim etiketi."""

    _SIZE = 36

    def __init__(self, theme_id: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme_id = theme_id
        meta = THEMES_META.get(theme_id, {})
        self._accent = meta.get("accent", "#38BDF8")
        self._label  = meta.get("label", theme_id)
        self._is_exp = meta.get("category", "standard") == "experimental"

        self.setCheckable(True)
        self.setFixedSize(self._SIZE, self._SIZE)
        self.setToolTip(self._label + (" ⚗" if self._is_exp else ""))
        self._update_style()

    # ── Public ────────────────────────────────────────────────────────────────

    def theme_id(self) -> str:
        return self._theme_id

    def refresh_style(self) -> None:
        self._update_style()

    # ── Internal ─────────────────────────────────────────────────────────────

    def _update_style(self) -> None:
        border_col = "#FFFFFF" if self.isChecked() else "transparent"
        self.setStyleSheet(
            f"QPushButton {{"
            f"  background: {self._accent};"
            f"  border-radius: {self._SIZE // 2}px;"
            f"  border: 2px solid {border_col};"
            f"}}"
            f"QPushButton:hover {{"
            f"  border: 2px solid rgba(255,255,255,150);"
            f"}}"
        )

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._is_exp:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 120))
            r = self._SIZE // 2
            # Küçük "⚗" göstergesi — sağ alt köşeye küçük nokta
            painter.drawEllipse(self._SIZE - 9, self._SIZE - 9, 7, 7)
            painter.setBrush(QColor("#F59E0B"))
            painter.drawEllipse(self._SIZE - 8, self._SIZE - 8, 5, 5)
            painter.end()

    def nextCheckState(self) -> None:
        pass  # Sadece dışarıdan set edilebilsin

class ThemeGrid(QWidget):
    """Görsel tema seçici — Standard + Experimental gruplar."""

    theme_selected = Signal(str)

    def __init__(
        self,
        current_theme_id: str = "dark",
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._current = current_theme_id
        self._swatches: dict[str, _ThemeSwatch] = {}
        self._build_ui()
        self.set_current(current_theme_id)

    # ── Public API ────────────────────────────────────────────────────────────

    def current_theme(self) -> str:
        return self._current

    def set_current(self, theme_id: str) -> None:
        if theme_id not in self._swatches:
            return
        for tid, sw in self._swatches.items():
            sw.setChecked(tid == theme_id)
            sw.refresh_style()
        self._current = theme_id
        self._update_selected_label(theme_id)

    def apply_theme(self) -> None:
        for sw in self._swatches.values():
            sw.refresh_style()
        self._update_selected_label(self._current)

    # ── Internal ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)

        # Seçili tema adı
        self._selected_lbl = QLabel()
        self._selected_lbl.setStyleSheet(
            f"color:{PALETTE['accent_blue']};font-size:11px;font-weight:700;"
        )
        outer.addWidget(self._selected_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMaximumHeight(220)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 0, 0)
        inner_lay.setSpacing(10)

        std_ids  = [t for t in THEME_IDS if THEMES_META.get(t, {}).get("category") == "standard"]
        exp_ids  = [t for t in THEME_IDS if THEMES_META.get(t, {}).get("category") == "experimental"]

        inner_lay.addWidget(self._make_group("Standard", std_ids))
        inner_lay.addWidget(self._make_group("Experimental ⚗", exp_ids))
        inner_lay.addStretch()

        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def _make_group(self, title: str, ids: list[str]) -> QWidget:
        grp = QWidget()
        lay = QVBoxLayout(grp)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        lbl = QLabel(title)
        lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:10px;"
            f"font-weight:700;letter-spacing:0.5px;"
        )
        lay.addWidget(lbl)

        row_widget = QWidget()
        row_lay = QHBoxLayout(row_widget)
        row_lay.setContentsMargins(0, 0, 0, 0)
        row_lay.setSpacing(6)
        row_lay.setAlignment(Qt.AlignmentFlag.AlignLeft)

        for tid in ids:
            sw = _ThemeSwatch(tid)
            sw.clicked.connect(lambda _checked, t=tid: self._on_swatch_clicked(t))
            self._swatches[tid] = sw
            row_lay.addWidget(sw)

        lay.addWidget(row_widget)
        return grp

    def _on_swatch_clicked(self, theme_id: str) -> None:
        self.set_current(theme_id)
        self.theme_selected.emit(theme_id)

    def _update_selected_label(self, theme_id: str) -> None:
        meta = THEMES_META.get(theme_id, {})
        lbl  = meta.get("label", theme_id)
        cat  = meta.get("category", "standard")
        suffix = " (Experimental)" if cat == "experimental" else ""
        self._selected_lbl.setText(f"Seçili: {lbl}{suffix}")
