"""
QTableView tabanlı ortak modeller (Hash / Renamer).
"""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from utils.translations import tr
from utils.ui_components import PALETTE

class HashReportModel(QAbstractTableModel):
    """Hash sonuçları için model tabanlı görünüm."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._headers = []
        self._col_keys = []
        self._rows: list[dict] = []
        self.refresh_headers()

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._headers)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole or not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if row < 0 or row >= len(self._rows) or col < 0 or col >= len(self._col_keys):
            return None
        return str(self._rows[row].get(self._col_keys[col], ""))

    def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._headers):
            return self._headers[section]
        return section + 1

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def clear(self) -> None:
        self.set_rows([])

    def refresh_headers(self) -> None:
        self._headers = [
            tr("hash_header_original"),
            tr("hash_header_copy"),
            tr("hash_header_type"),
            tr("hash_header_md5"),
            tr("hash_header_sha256"),
            tr("hash_header_similarity"),
            tr("hash_header_action"),
        ]
        self._col_keys = [
            tr("col_original"),
            tr("col_copy"),
            tr("col_type"),
            tr("col_md5"),
            tr("col_sha256"),
            tr("col_similarity"),
            tr("col_action"),
        ]
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self._headers) - 1)

class PreviewPairsModel(QAbstractTableModel):
    """Renamer önizleme çiftleri için hafif model (QTableView)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._headers = [tr("renamer_old_name"), tr("renamer_new_name")]
        self._rows: list[tuple[str, str]] = []

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return 2

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if row < 0 or row >= len(self._rows) or col < 0 or col >= 2:
            return None
        old, new = self._rows[row]
        if role == Qt.ItemDataRole.DisplayRole:
            return old if col == 0 else new
        if role == Qt.ItemDataRole.ForegroundRole and col == 1:
            return QColor(PALETTE["accent_green"])
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < 2:
            return self._headers[section]
        return section + 1

    def set_pairs(self, pairs: list[tuple[str, str]]) -> None:
        self.beginResetModel()
        self._rows = [(str(old), str(new)) for old, new in pairs]
        self.endResetModel()

    def clear(self) -> None:
        self.set_pairs([])

    def refresh_headers(self) -> None:
        self._headers = [tr("renamer_old_name"), tr("renamer_new_name")]
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, 1)
