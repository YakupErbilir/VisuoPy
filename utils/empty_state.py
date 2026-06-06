"""
YERB Suite — EmptyState widget (Sprint 3 / C7).

Boş tablo, liste veya herhangi bir içerik alanı için standart
"henüz içerik yok" görünümü.

Kullanım
--------
::

    from utils.empty_state import EmptyState

    # Tablo üzerine overlay:
    self._empty = EmptyState(
        icon="folder-open",
        title=tr("no_results"),
        body=tr("no_results_hint"),
        parent=self._table,
    )

    # Görünürlük yönetimi:
    self._empty.set_visible(self._table.rowCount() == 0)

    # Aksiyon butonu (opsiyonel):
    self._empty = EmptyState(
        icon="plus-circle",
        title="Henüz görüntü yok",
        body="Kaynak klasör seçerek başlayın.",
        action_text="Klasör Seç",
    )
    self._empty.action_clicked.connect(self._browse_folder)

API
---
- ``set_visible(bool)`` — göster/gizle.
- ``set_texts(title, body)`` — dil değişikliğinde metinleri güncelle.
- ``action_clicked`` Signal — aksiyon butonuna basıldığında.
- ``_apply_theme()`` — tema değişiminde otomatik çağrılır.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, register_theme_refresh_callback

class EmptyState(QWidget):
    """Boş durum göstergesi: ikon + başlık + açıklama + opsiyonel aksiyon butonu.

    Herhangi bir QWidget'ın üzerine konumlanabilir (overlay olarak kullanmak
    için parent'ı hedef widget'a set etmek yeterlidir).
    """

    action_clicked = Signal()

    def __init__(
        self,
        *,
        icon: str = "inbox",
        title: str = "",
        body: str = "",
        action_text: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon
        self._title_text = title
        self._body_text = body
        self._action_text = action_text

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(0)
        outer.addStretch(1)

        inner = QVBoxLayout()
        inner.setSpacing(8)
        inner.setContentsMargins(0, 0, 0, 0)

        # İkon satırı
        icon_row = QHBoxLayout()
        icon_row.addStretch(1)
        self._icon_lbl = QLabel()
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setFixedSize(48, 48)
        icon_row.addWidget(self._icon_lbl)
        icon_row.addStretch(1)
        inner.addLayout(icon_row)

        inner.addSpacing(4)

        # Başlık
        self._title_lbl = QLabel(title)
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_lbl.setWordWrap(True)
        inner.addWidget(self._title_lbl)

        # Açıklama
        self._body_lbl = QLabel(body)
        self._body_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._body_lbl.setWordWrap(True)
        inner.addWidget(self._body_lbl)

        # Aksiyon butonu (opsiyonel)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self._action_btn = QPushButton(action_text)
        self._action_btn.setVisible(bool(action_text))
        self._action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._action_btn.clicked.connect(self.action_clicked)
        btn_row.addWidget(self._action_btn)
        btn_row.addStretch(1)
        inner.addSpacing(4)
        inner.addLayout(btn_row)

        outer.addLayout(inner)
        outer.addStretch(1)

        self._apply_theme()
        self._refresh_icon()
        register_theme_refresh_callback(self._apply_theme)

    # ── Public API ───────────────────────────────────────────────────────────

    def set_visible(self, visible: bool) -> None:
        """Göster/gizle; ``setVisible(bool)`` kısayolu."""
        self.setVisible(visible)

    def set_texts(self, title: str = "", body: str = "") -> None:
        """Başlık + açıklama metnini güncelle (dil değişikliği için)."""
        if title:
            self._title_text = title
            self._title_lbl.setText(title)
        if body:
            self._body_text = body
            self._body_lbl.setText(body)

    def set_action_text(self, text: str) -> None:
        """Aksiyon butonu metnini güncelle; boşsa butonu gizle."""
        self._action_text = text
        self._action_btn.setText(text)
        self._action_btn.setVisible(bool(text))

    def set_icon(self, icon: str) -> None:
        """İkon adını güncelle (svg id veya unicode emoji)."""
        self._icon_name = icon
        self._refresh_icon()

    # ── Theme ────────────────────────────────────────────────────────────────

    def _apply_theme(self) -> None:
        dim = PALETTE.get("text_dim", "#64748B")
        secondary = PALETTE.get("text_secondary", "#94A3B8")
        accent = PALETTE.get("accent_blue", "#38BDF8")

        self.setStyleSheet("background:transparent;")

        self._title_lbl.setStyleSheet(
            f"color:{secondary};font-size:14px;font-weight:600;"
            "background:transparent;border:none;"
        )
        self._body_lbl.setStyleSheet(
            f"color:{dim};font-size:12px;"
            "background:transparent;border:none;"
        )
        self._action_btn.setStyleSheet(
            f"""
            QPushButton {{
                color: {accent};
                background: transparent;
                border: 1px solid {accent};
                border-radius: 6px;
                padding: 6px 16px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background: {PALETTE.get('bg_card', '#1C1C30')};
            }}
            """
        )
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        """İkon etiketini güncelle."""
        dim = PALETTE.get("text_dim", "#64748B")
        try:
            from utils.ui_components import qicon_svg
            pix = qicon_svg(self._icon_name, dim, 40, catalog="nav").pixmap(40, 40)
            self._icon_lbl.setPixmap(pix)
        except Exception:
            self._icon_lbl.setText(self._icon_name or "⬜")
            self._icon_lbl.setStyleSheet(
                f"color:{dim};font-size:28px;background:transparent;border:none;"
            )
