"""
YERB Suite — SkeletonRow shimmer widget (Sprint 3 / C10).

200 ms+ süren yüklemelerde içerik yerine gösterilen animasyonlu
«placeholder» satırı.  QPropertyAnimation opacity loop ile shimmer efekti.

Kullanım
--------
::

    from utils.skeleton_row import SkeletonRow, SkeletonContainer

    # Tek satır (kendi içinde timer yok; SkeletonContainer ile kullan)
    row = SkeletonRow(widths=[200, 80, 120])   # 3 blok

    # Birden fazla satır — animasyonu toplu yönetir
    placeholder = SkeletonContainer(rows=5, row_height=20)
    layout.addWidget(placeholder)
    placeholder.start()

    # Yükleme bitince
    placeholder.stop()
    placeholder.setVisible(False)

API
---
SkeletonRow:
  - ``widths``   — blok genişlikleri listesi (int px).  Son eleman 0 ise esnek.
  - ``height``   — blok yüksekliği (varsayılan 14 px).
  - ``set_opacity(float)`` — animasyon callback için.
  - ``apply_theme()``      — PALETTE renk güncellemesi.

SkeletonContainer:
  - ``rows``       — satır sayısı (varsayılan 4).
  - ``row_height`` — her satır yüksekliği (varsayılan 14 px).
  - ``start()``  — shimmer animasyonunu başlat.
  - ``stop()``   — animasyonu durdur.
  - ``apply_theme()``
"""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QPropertyAnimation,
    Qt,
    QTimer,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, register_theme_refresh_callback

_SHIMMER_DURATION_MS = 900   # yarım periyot; toplam: ~1.8 s

class SkeletonBlock(QFrame):
    """Tek shimmer bloğu — renk + boyut."""

    def __init__(self, width: int, height: int, flexible: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        if flexible:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedWidth(max(1, width))
        self.setObjectName("skeletonBlock")
        self._apply_color()

    def _apply_color(self) -> None:
        color = PALETTE.get("bg_card2", "#131327")
        self.setStyleSheet(
            f"QFrame#skeletonBlock {{ background:{color}; border-radius:4px; border:none; }}"
        )

    def apply_theme(self) -> None:
        self._apply_color()

class SkeletonRow(QWidget):
    """Tek iskelet satırı: yatay blok dizisi.

    ``widths`` listesinin son elemanı 0 ise o blok esnek (Expanding) olur.
    """

    def __init__(
        self,
        widths: list[int] | None = None,
        height: int = 14,
        parent=None,
    ) -> None:
        super().__init__(parent)
        if widths is None:
            widths = [0]   # tek esnek blok

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(8)

        self._blocks: list[SkeletonBlock] = []
        for i, w in enumerate(widths):
            flexible = (w == 0)
            block = SkeletonBlock(w, height, flexible=flexible, parent=self)
            self._blocks.append(block)
            layout.addWidget(block, 1 if flexible else 0)

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity_effect)
        self._opacity_effect.setOpacity(1.0)

    def set_opacity(self, value: float) -> None:
        self._opacity_effect.setOpacity(max(0.0, min(1.0, value)))

    def apply_theme(self) -> None:
        for b in self._blocks:
            b.apply_theme()

class SkeletonContainer(QWidget):
    """N adet `SkeletonRow` içeren ve animasyonu toplu yöneten sarmalayıcı.

    Motion-profile farkında değil; `stop()` çağrılana kadar döngü sürer.
    """

    def __init__(
        self,
        rows: int = 4,
        row_height: int = 14,
        widths: list[int] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._anims: list[QPropertyAnimation] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._rows: list[SkeletonRow] = []
        for i in range(max(1, rows)):
            row_widths = widths if widths else [0]
            row = SkeletonRow(widths=row_widths, height=row_height, parent=self)
            self._rows.append(row)
            layout.addWidget(row)

        register_theme_refresh_callback(self.apply_theme)

    # ── Animation ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Shimmer animasyonunu başlat. Her satır için ayrı, faz kaymalı anim."""
        self.stop()
        self._anims.clear()
        for idx, row in enumerate(self._rows):
            anim = QPropertyAnimation(parent=self)
            anim.setTargetObject(row._opacity_effect)
            anim.setPropertyName(b"opacity")
            anim.setDuration(_SHIMMER_DURATION_MS)
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.SineCurve)
            anim.setLoopCount(-1)   # sonsuz
            self._anims.append(anim)

        # Satırlar arasında 120ms faz kayması → dalga efekti
        for i, anim in enumerate(self._anims):
            delay = i * 120
            if delay > 0:
                QTimer.singleShot(delay, anim.start)
            else:
                anim.start()

    def stop(self) -> None:
        """Shimmer animasyonunu durdur; opacity sıfırla."""
        for anim in self._anims:
            if anim.state() == QAbstractAnimation.State.Running:
                anim.stop()
        self._anims.clear()
        for row in self._rows:
            row.set_opacity(1.0)

    def apply_theme(self) -> None:
        for row in self._rows:
            row.apply_theme()
