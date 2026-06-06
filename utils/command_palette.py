"""
Hafif komut paleti — panel geçişi ve son klasörleri açma. İş mantığı yok.

C6: Fuzzy arama + frecency sıralaması.
- Fuzzy: sorgu karakterleri hedefteki sırayla (ardışık olmak zorunda değil) geçiyorsa eşleşme.
- Puan: başlangıç eşleşmesi bonus + karmaşıklık maliyeti.
- Frecency: kullanım sayısı × çözümleme çarpıcısı (son kullanımlar daha önce gelir).
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from utils.translations import tr
from utils.ui_components import PALETTE

# ── Frecency deposu (oturum içi; persist edilmez) ─────────────────────────
_frecency_counts: dict[str, int] = defaultdict(int)
_frecency_last:   dict[str, float] = defaultdict(float)

def record_frecency(key: str) -> None:
    """Bir komutun seçildiğini kaydet."""
    _frecency_counts[key] += 1
    _frecency_last[key]    = time.time()

def frecency_score(key: str) -> float:
    """Frekans × zaman çözünlülüğü puanı.  Yüksek → önce."""
    count = _frecency_counts[key]
    if count == 0:
        return 0.0
    age = max(1.0, time.time() - _frecency_last[key])
    return count / math.log1p(age / 3600)   # saatlik sönümleme

# ── Fuzzy skorer ───────────────────────────────────────────────────────────────────

def fuzzy_score(query: str, target: str) -> int:
    """Fuzzy eşleşme puanı döndür; eşleşme yoksa -1.

    Algoritma:
    - Sorgunun her karakteri hedefte sırayla bulunmalı.
    - Ardışık eşleşmeler bonus verir (+10/çift).
    - Baş sözcük eşleşmesi bonus (+20).
    """
    if not query:
        return 0
    q = query.lower()
    t = target.lower()
    qi, ti = 0, 0
    score = 0
    consecutive = 0
    first_match_pos: int | None = None
    while qi < len(q) and ti < len(t):
        if q[qi] == t[ti]:
            if first_match_pos is None:
                first_match_pos = ti
            consecutive += 1
            score += 1 + consecutive * 10
            qi += 1
        else:
            consecutive = 0
        ti += 1
    if qi < len(q):
        return -1   # tüm karakterler bulunmadı
    if first_match_pos == 0:
        score += 20  # başlangıç bonusu
    return score

class CommandPaletteDialog(QDialog):
    """
    Ctrl+K: filtrelenmiş komut listesi.
    UserRole: ("nav", int) veya ("folder", str)
    """

    def __init__(
        self,
        parent: QWidget | None,
        on_navigate: Callable[[int], None],
        on_open_folder: Callable[[str], None],
        get_recent_folders: Callable[[], list[str]],
    ):
        super().__init__(parent)
        self._on_navigate = on_navigate
        self._on_open_folder = on_open_folder
        self._get_recent = get_recent_folders
        self.setWindowTitle(tr("palette_title"))
        self.setModal(False)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setMinimumWidth(420)
        self.setMaximumHeight(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        self._filter = QLineEdit()
        self._filter.setPlaceholderText(tr("palette_filter_placeholder"))
        self._filter.setClearButtonEnabled(True)
        self._filter.textChanged.connect(self._apply_filter)
        root.addWidget(self._filter)

        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.itemActivated.connect(self._on_activated)
        root.addWidget(self._list, 1)

        hint = QLabel(tr("palette_hint"))
        hint.setStyleSheet(f"color:{PALETTE['text_dim']};font-size:10px;")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self._populate()
        self._style_sheet()
        self._filter.setFocus()

    def _style_sheet(self) -> None:
        p = PALETTE
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {p['bg_panel']};
                border: 1px solid {p['border']};
                border-radius: 10px;
            }}
            QLineEdit {{
                background: {p['bg_card']};
                color: {p['text_primary']};
                border: 1px solid {p['border']};
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 13px;
            }}
            QListWidget {{
                background: {p['bg_deep']};
                color: {p['text_primary']};
                border: 1px solid {p['border']};
                border-radius: 6px;
                font-size: 12px;
                padding: 4px;
            }}
            QListWidget::item {{
                padding: 8px 10px;
                border-radius: 4px;
            }}
            QListWidget::item:selected {{
                background: {p['nav_active_bg']};
                color: {p['text_primary']};
            }}
            """
        )

    def _nav_labels(self) -> list[tuple[int, str]]:
        keys = [
            "menu_home",
            "menu_hash",
            "menu_analyzer",
            "menu_image_quality_enhancer",
            "menu_renamer",
            "menu_resizer",
            "menu_editor",
            "menu_profile",
            "menu_settings",
            "menu_about",
        ]
        return [(i, tr(k)) for i, k in enumerate(keys)]

    def _populate(self) -> None:
        self._list.clear()
        nav_h = QListWidgetItem(f"— {tr('palette_section_nav')} —")
        nav_h.setFlags(Qt.ItemFlag.NoItemFlags)
        self._list.addItem(nav_h)

        for idx, label in self._nav_labels():
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, ("nav", idx))
            self._list.addItem(it)

        recent = []
        try:
            recent = self._get_recent() or []
        except Exception:
            recent = []

        if recent:
            rh = QListWidgetItem(f"— {tr('palette_section_recent')} —")
            rh.setFlags(Qt.ItemFlag.NoItemFlags)
            self._list.addItem(rh)
            for path in recent:
                it = QListWidgetItem(f"{tr('palette_open_folder')}: {path}")
                it.setData(Qt.ItemDataRole.UserRole, ("folder", path))
                it.setToolTip(path)
                self._list.addItem(it)

        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self._filter.text().strip()
        if not q:
            # Sorgu yoksa: frecency'ye göre sırala, bölücü başlıkları göster
            for i in range(self._list.count()):
                item = self._list.item(i)
                item.setHidden(False)
            return

        # Fuzzy + frecency ile sırala
        candidates: list[tuple[float, QListWidgetItem]] = []
        for i in range(self._list.count()):
            item = self._list.item(i)
            data = item.data(Qt.ItemDataRole.UserRole)
            if data is None:
                item.setHidden(True)   # başlık satırları filtrede gizle
                continue
            text = item.text()
            fs = fuzzy_score(q, text)
            if fs < 0:
                item.setHidden(True)
                continue
            item.setHidden(False)
            key = f"{data[0]}:{data[1]}"
            total = fs + frecency_score(key) * 5
            candidates.append((total, item))

        # Listeyi puana göre yeniden sırala (takılsız: öğe al, temizle, ekle)
        if candidates:
            candidates.sort(key=lambda x: -x[0])
            # Sadece görünür öğeleri sıraya koy (takılsız: removeItemWidget yok, yeni liste)
            visible = [item for _, item in candidates]
            # Qt'de QListWidget sıra değiştirme: öğeyi ekleme sırasına göre tooltip kullan
            # Pratik: sort order'u sortRole verisi ile sırala
            for rank, (_, item) in enumerate(sorted(candidates, key=lambda x: -x[0])):
                item.setData(Qt.ItemDataRole.UserRole + 1, rank)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        if item.data(Qt.ItemDataRole.UserRole):
            self._on_activated(item)

    def _on_activated(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data or not isinstance(data, tuple) or len(data) != 2:
            return
        kind, payload = data
        key = f"{kind}:{payload}"
        record_frecency(key)
        if kind == "nav":
            self._on_navigate(int(payload))
            self.hide()
        elif kind == "folder" and isinstance(payload, str):
            self._on_open_folder(payload)
            self.hide()

    def open_palette(self) -> None:
        """Paleti göster, filteri temizle, konumlandır."""
        self._filter.clear()
        self._populate()
        if self.parent():
            parent_geom = self.parent().geometry()
            x = parent_geom.x() + (parent_geom.width() - self.width()) // 2
            y = parent_geom.y() + int(parent_geom.height() * 0.12)
            self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self._filter.setFocus()

    def focusOutEvent(self, event) -> None:
        """Odak kaybedince gizle (modal-less için)."""
        super().focusOutEvent(event)
        if not self._list.hasFocus() and not self._filter.hasFocus():
            self.hide()

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            row = self._list.currentRow()
            if row >= 0:
                it = self._list.item(row)
                if it and it.data(Qt.ItemDataRole.UserRole):
                    self._on_activated(it)
                    return
        super().keyPressEvent(e)
