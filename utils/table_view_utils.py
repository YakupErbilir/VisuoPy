"""
QTableView yardımcıları:
- Sütun genişliği kalıcılığı (debounce + settings)
- Kırpma/boş durum bilgi etiketleri
- Tablo başlık + görünüm stilleri
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QLabel, QTableView

from application.services.settings_service import get_settings, save_settings
from utils.translations import tr
from utils.ui_components import PALETTE

class TableHintController:
    """Table title + empty/cap hint etiketlerini tek noktadan yönetir."""

    def __init__(
        self,
        title_label: QLabel,
        empty_label: QLabel,
        cap_label: QLabel,
        *,
        title_tr_key: str | None = None,
        empty_tr_key: str | None = None,
        header_refresh_callback: Callable[[], None] | None = None,
    ):
        self._title = title_label
        self._empty = empty_label
        self._cap = cap_label
        self._title_key = title_tr_key
        self._empty_key = empty_tr_key
        self._header_refresh_callback = header_refresh_callback

    def apply_styles(self) -> None:
        apply_table_title_style(self._title)
        apply_table_empty_hint_style(self._empty)
        apply_table_cap_hint_style(self._cap)

    def sync_empty(self, row_count: int) -> None:
        sync_table_empty_hint(self._empty, row_count)

    def sync_cap(self, trunc_info: tuple[int, int] | None) -> None:
        sync_table_cap_hint(self._cap, trunc_info)

    def refresh_texts(self) -> None:
        """Dil değişiminde title + empty hint metinlerini günceller."""
        if self._title_key:
            self._title.setText(tr(self._title_key))
        if self._empty_key:
            self._empty.setText(tr(self._empty_key))
        if self._header_refresh_callback:
            self._header_refresh_callback()

def apply_table_title_style(label: QLabel) -> None:
    label.setStyleSheet(
        f"font-size:12px;font-weight:600;color:{PALETTE['text_secondary']};"
        "background:transparent;border:none;"
    )

def apply_table_empty_hint_style(label: QLabel) -> None:
    label.setStyleSheet(
        f"color:{PALETTE['text_dim']};font-size:12px;padding:2px 4px 8px 4px;"
        "background:transparent;border:none;"
    )

def apply_table_cap_hint_style(label: QLabel) -> None:
    label.setStyleSheet(
        f"color:{PALETTE['accent_yellow']};font-size:11px;padding:4px 4px 0 4px;"
        "background:transparent;border:none;"
    )

def apply_table_view_style(table: QTableView) -> None:
    table.setStyleSheet(
        f"QTableView {{ alternate-background-color: {PALETTE['bg_card2']}; }}"
    )

def sync_table_empty_hint(label: QLabel, row_count: int) -> None:
    """Boş durum etiketi görünürlüğünü satır sayısına göre ayarlar."""
    label.setVisible(int(row_count) == 0)

def sync_table_cap_hint(label: QLabel, trunc_info: tuple[int, int] | None) -> None:
    if trunc_info:
        shown, total = trunc_info
        label.setText(tr("table_display_truncated").format(shown=shown, total=total))
        label.setVisible(True)
    else:
        label.clear()
        label.setVisible(False)

class ColumnWidthPersistence:
    """QHeaderView section genişliklerini settings'te saklar."""

    def __init__(self, table: QTableView, settings_key: str, min_width: int = 48, interval_ms: int = 400):
        self._table = table
        self._key = settings_key
        self._min = min_width
        self._timer = QTimer(table)
        self._timer.setSingleShot(True)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.save)
        self._table.horizontalHeader().sectionResized.connect(lambda *_: self._timer.start())

    def restore(self) -> None:
        raw = get_settings().get(self._key)
        if not isinstance(raw, list) or not raw:
            return
        hdr = self._table.horizontalHeader()
        n = self._table.model().columnCount() if self._table.model() else 0
        with QSignalBlocker(hdr):
            for i in range(min(n, len(raw))):
                w = raw[i]
                if isinstance(w, (int, float)) and w >= self._min:
                    hdr.resizeSection(i, int(w))

    def save(self) -> None:
        hdr = self._table.horizontalHeader()
        n = self._table.model().columnCount() if self._table.model() else 0
        widths = [hdr.sectionSize(i) for i in range(n)]
        s = dict(get_settings())
        s[self._key] = widths
        save_settings(s)
