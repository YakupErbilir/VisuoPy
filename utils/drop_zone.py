"""
YERB Suite — DropZone widget (Sprint 3 / C12).

Dosya/klasör sürükle-bırak kabul eden, tıklanabilir placeholder alanı.

Kullanım
--------
::

    from utils.drop_zone import DropZone

    zone = DropZone(
        label="Dosyaları buraya sürükleyin",
        hint="veya tıklayın",
        accept_dirs=True,
        accept_files=True,
        file_filter="*.png *.jpg *.jpeg *.webp",
    )
    zone.paths_dropped.connect(self._on_files_dropped)  # List[str]
    zone.clicked.connect(self._browse_files)

Özellikler
----------
- Sürükle üstüne gelince aktif vurgu (dragEnterEvent).
- ``paths_dropped(list[str])`` — drop edilen tüm geçerli yollar.
- ``clicked()`` — kullanıcı zone'a tıklayınca (browse tetiklenir).
- ``set_active(bool)`` — etkin/devre dışı görsel durum.
- ``apply_theme()`` — tema değişiminde renk güncelle.
- ``file_filter`` — uzantı filtresi ("*.png *.jpg") veya "" (tümü).
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import (
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, register_theme_refresh_callback

class DropZone(QWidget):
    """Sürükle-bırak + tıkla dosya seçimi alanı.

    ``paths_dropped`` sinyali geçerli yolların listesini verir.
    ``clicked`` sinyali browse diyaloğu açmak için kullanılır.
    """

    paths_dropped = Signal(list)   # List[str]
    clicked = Signal()

    def __init__(
        self,
        *,
        label: str = "Dosyaları buraya sürükleyin",
        hint: str = "veya tıklayın",
        accept_dirs: bool = False,
        accept_files: bool = True,
        file_filter: str = "",
        min_height: int = 120,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._accept_dirs = accept_dirs
        self._accept_files = accept_files
        self._file_filter = file_filter.lower().split() if file_filter else []
        self._drag_over = False
        self._active = True

        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(min_height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(4)
        layout.addStretch(1)

        self._icon_lbl = QLabel()
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setFixedHeight(36)
        layout.addWidget(self._icon_lbl)

        self._label = QLabel(label)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setWordWrap(True)
        layout.addWidget(self._label)

        self._hint = QLabel(hint)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._hint)

        layout.addStretch(1)

        self._apply_style()
        self._refresh_icon()
        register_theme_refresh_callback(self.apply_theme)

    # ── Public API ───────────────────────────────────────────────────────────

    def set_label(self, text: str) -> None:
        self._label.setText(text)

    def set_hint(self, text: str) -> None:
        self._hint.setText(text)

    def set_active(self, active: bool) -> None:
        """Aktif/devre dışı görsel durum."""
        self._active = active
        self.setEnabled(active)
        self._apply_style()

    def apply_theme(self) -> None:
        self._apply_style()
        self._refresh_icon()

    # ── Drag & Drop ──────────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self._active:
            event.ignore()
            return
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls()]
            if any(self._path_accepted(p) for p in paths):
                event.acceptProposedAction()
                self._drag_over = True
                self._apply_style()
                return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._drag_over = False
        self._apply_style()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._drag_over = False
        self._apply_style()
        if not self._active:
            event.ignore()
            return
        paths: List[str] = []
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if self._path_accepted(p):
                paths.append(p)
        if paths:
            event.acceptProposedAction()
            self.paths_dropped.emit(paths)
        else:
            event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._active and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    # ── Internal ────────────────────────────────────────────────────────────

    def _path_accepted(self, path: str) -> bool:
        p = Path(path)
        if p.is_dir():
            return self._accept_dirs
        if p.is_file():
            if not self._accept_files:
                return False
            if not self._file_filter:
                return True
            suffix = p.suffix.lower()
            for pat in self._file_filter:
                ext = pat.lstrip("*")
                if suffix == ext or suffix == pat:
                    return True
            return False
        return False

    def _apply_style(self) -> None:
        border = PALETTE.get("accent_blue", "#38BDF8") if self._drag_over \
            else PALETTE.get("border", "#29324A")
        bg = PALETTE.get("bg_card", "#12122A")
        text = PALETTE.get("text_primary", "#E2E8F0")
        dim = PALETTE.get("text_dim", "#64748B")
        accent = PALETTE.get("accent_blue", "#38BDF8")
        disabled_alpha = "88"

        if not self._active:
            text = text + disabled_alpha if len(text) == 7 else text
            border = PALETTE.get("border", "#29324A")

        self.setStyleSheet(
            f"""
            DropZone {{
                background: {bg};
                border: 2px dashed {border};
                border-radius: 10px;
            }}
            DropZone:hover {{
                border-color: {accent};
            }}
            """
        )
        self._label.setStyleSheet(
            f"color:{text};font-size:13px;font-weight:600;"
            "background:transparent;border:none;"
        )
        self._hint.setStyleSheet(
            f"color:{dim};font-size:11px;"
            "background:transparent;border:none;"
        )

    def _refresh_icon(self) -> None:
        color = PALETTE.get("accent_blue", "#38BDF8") if self._drag_over \
            else PALETTE.get("text_dim", "#64748B")
        icon_name = "folder-open" if self._accept_dirs else "upload-cloud"
        try:
            from utils.ui_components import qicon_svg
            pix = qicon_svg(icon_name, color, 28).pixmap(28, 28)
            self._icon_lbl.setPixmap(pix)
        except Exception:
            self._icon_lbl.setText("📂" if self._accept_dirs else "⬆")
            self._icon_lbl.setStyleSheet(
                f"color:{color};font-size:22px;background:transparent;border:none;"
            )
