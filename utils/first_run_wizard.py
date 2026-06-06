"""
YERB Suite — First-Run Wizard (Sprint 4 / C8).

Uygulamayı ilk kez başlatan kullanıcıya 3 adımlı kurulum sihirbazı sunar.

Adımlar
-------
1. **Tema**        — Koyu / Açık seçimi (veya sistem varsayılanı).
2. **Profil**      — İsim + renk seçimi; otomatik profil oluşturur.
3. **İlk Klasör** — Görüntü klasörü yolu girişi (isteğe bağlı).

Kullanım
--------
::

    from utils.first_run_wizard import maybe_show_first_run_wizard

    # yerb_suite.py __init__ sonunda çağır:
    maybe_show_first_run_wizard(parent=self)

    # Sihirbaz tamamlanınca veya atlanınca `first_run_done=True` kaydeder.

API
---
- ``FirstRunWizard(parent)``          — QDialog, ``exec()`` ile çalıştır.
- ``maybe_show_first_run_wizard(parent)`` — done flag yoksa göster.
- ``mark_first_run_done()``           — flag'i kaydet (test yardımcısı).
- ``is_first_run_done()``             — bool.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from utils.ui_components import PALETTE, THEME_IDS, apply_appearance_from_settings
from utils.translations import tr
from application.services.settings_service import get_settings, save_settings
from application.services.profile_service import create_user, get_users, set_active_user

# ── Flag yardımcıları ─────────────────────────────────────────────────────────

def is_first_run_done() -> bool:
    return bool(get_settings().get("first_run_done", False))

def mark_first_run_done() -> None:
    s = get_settings()
    s["first_run_done"] = True
    save_settings(s)

def maybe_show_first_run_wizard(parent: Optional[QWidget] = None) -> None:
    """Eğer `first_run_done` değilse sihirbazı göster; tamamlanınca flag'i kaydet."""
    if is_first_run_done():
        return
    dlg = FirstRunWizard(parent)
    dlg.exec()

# ── Renk seçenekleri (profil avatar renkleri) ─────────────────────────────────

_AVATAR_COLORS = [
    ("#6366F1", "İndigo"),
    ("#38BDF8", "Mavi"),
    ("#4ADE80", "Yeşil"),
    ("#FB923C", "Turuncu"),
    ("#F472B6", "Pembe"),
    ("#A78BFA", "Mor"),
    ("#FACC15", "Sarı"),
    ("#94A3B8", "Gri"),
]

class FirstRunWizard(QDialog):
    """3 adımlı ilk kurulum sihirbazı."""

    finished_setup = Signal()   # tamamlandığında

    # Adım indeksleri
    _STEP_THEME   = 0
    _STEP_PROFILE = 1
    _STEP_FOLDER  = 2
    _TOTAL_STEPS  = 3

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("wizard_title"))
        self.setModal(True)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setMinimumWidth(460)
        self.setMaximumWidth(520)

        # Wizard state
        self._selected_theme: str = get_settings().get("theme", "dark")
        self._profile_name: str = ""
        self._profile_color: str = _AVATAR_COLORS[0][0]
        self._folder_path: str = ""

        self._build_ui()
        self._apply_style()
        self._goto(self._STEP_THEME)

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Üst başlık şeridi
        self._header = QWidget()
        self._header.setObjectName("wzHeader")
        hdr_lay = QVBoxLayout(self._header)
        hdr_lay.setContentsMargins(28, 24, 28, 16)
        hdr_lay.setSpacing(4)
        self._step_lbl = QLabel()
        self._step_lbl.setObjectName("wzStepLbl")
        self._title_lbl = QLabel()
        self._title_lbl.setObjectName("wzTitleLbl")
        self._desc_lbl = QLabel()
        self._desc_lbl.setObjectName("wzDescLbl")
        self._desc_lbl.setWordWrap(True)
        hdr_lay.addWidget(self._step_lbl)
        hdr_lay.addWidget(self._title_lbl)
        hdr_lay.addWidget(self._desc_lbl)
        root.addWidget(self._header)

        # İçerik alanı (stacked)
        self._stack = QStackedWidget()
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.addWidget(self._build_theme_step())
        self._stack.addWidget(self._build_profile_step())
        self._stack.addWidget(self._build_folder_step())
        root.addWidget(self._stack, 1)

        # Alt buton şeridi
        footer = QWidget()
        footer.setObjectName("wzFooter")
        foot_lay = QHBoxLayout(footer)
        foot_lay.setContentsMargins(28, 12, 28, 20)
        foot_lay.setSpacing(10)

        self._skip_btn = QPushButton(tr("wizard_skip"))
        self._skip_btn.setObjectName("wzSkipBtn")
        self._skip_btn.clicked.connect(self._on_skip)

        self._back_btn = QPushButton(tr("wizard_back"))
        self._back_btn.setObjectName("wzBackBtn")
        self._back_btn.clicked.connect(self._on_back)

        self._next_btn = QPushButton(tr("wizard_next"))
        self._next_btn.setObjectName("wzNextBtn")
        self._next_btn.setDefault(True)
        self._next_btn.clicked.connect(self._on_next)

        foot_lay.addWidget(self._skip_btn)
        foot_lay.addStretch()
        foot_lay.addWidget(self._back_btn)
        foot_lay.addWidget(self._next_btn)
        root.addWidget(footer)

    # ── Adım widget'ları ──────────────────────────────────────────────────────

    def _build_theme_step(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 8, 28, 8)
        lay.setSpacing(12)

        self._theme_btns: dict[str, QPushButton] = {}
        display_pairs = [
            ("dark",  tr("settings_theme_dark")),
            ("light", tr("settings_theme_light")),
        ]
        for tid, tlabel in display_pairs:
            btn = QPushButton(tlabel)
            btn.setCheckable(True)
            btn.setObjectName(f"wzThemeBtn_{tid}")
            btn.clicked.connect(lambda checked, t=tid: self._select_theme(t))
            self._theme_btns[tid] = btn
            lay.addWidget(btn)

        lay.addStretch()
        return w

    def _build_profile_step(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 8, 28, 8)
        lay.setSpacing(12)

        name_lbl = QLabel(tr("wizard_profile_name"))
        name_lbl.setObjectName("wzFieldLbl")
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText(tr("wizard_profile_name_placeholder"))
        self._name_edit.setObjectName("wzNameEdit")

        color_lbl = QLabel(tr("wizard_profile_color"))
        color_lbl.setObjectName("wzFieldLbl")

        color_row = QWidget()
        color_row_lay = QHBoxLayout(color_row)
        color_row_lay.setContentsMargins(0, 0, 0, 0)
        color_row_lay.setSpacing(8)

        self._color_btns: dict[str, QPushButton] = {}
        for hex_color, _ in _AVATAR_COLORS:
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setCheckable(True)
            btn.setObjectName("wzColorBtn")
            btn.setProperty("wzBgColor", hex_color)
            btn.clicked.connect(lambda checked, c=hex_color: self._select_color(c))
            self._color_btns[hex_color] = btn
            color_row_lay.addWidget(btn)
        color_row_lay.addStretch()

        lay.addWidget(name_lbl)
        lay.addWidget(self._name_edit)
        lay.addWidget(color_lbl)
        lay.addWidget(color_row)
        lay.addStretch()
        return w

    def _build_folder_step(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 8, 28, 8)
        lay.setSpacing(12)

        folder_lbl = QLabel(tr("wizard_folder_label"))
        folder_lbl.setObjectName("wzFieldLbl")
        folder_lbl.setWordWrap(True)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        self._folder_edit = QLineEdit()
        self._folder_edit.setPlaceholderText(tr("wizard_folder_placeholder"))
        self._folder_edit.setObjectName("wzFolderEdit")
        browse_btn = QPushButton(tr("wizard_browse"))
        browse_btn.setObjectName("wzBrowseBtn")
        browse_btn.clicked.connect(self._browse_folder)
        folder_row.addWidget(self._folder_edit, 1)
        folder_row.addWidget(browse_btn)

        self._folder_hint = QLabel(tr("wizard_folder_optional"))
        self._folder_hint.setObjectName("wzHintLbl")

        lay.addWidget(folder_lbl)
        lay.addLayout(folder_row)
        lay.addWidget(self._folder_hint)
        lay.addStretch()
        return w

    # ── Navigasyon ────────────────────────────────────────────────────────────

    def _goto(self, step: int) -> None:
        self._current_step = step
        self._stack.setCurrentIndex(step)
        self._update_header(step)
        self._back_btn.setVisible(step > 0)
        is_last = step == self._TOTAL_STEPS - 1
        self._next_btn.setText(
            tr("wizard_finish") if is_last else tr("wizard_next")
        )
        if step == self._STEP_THEME:
            self._refresh_theme_btns()
        elif step == self._STEP_PROFILE:
            self._refresh_color_btns()

    def _update_header(self, step: int) -> None:
        self._step_lbl.setText(
            f"{tr('wizard_step')} {step + 1} / {self._TOTAL_STEPS}"
        )
        titles = [
            tr("wizard_step1_title"),
            tr("wizard_step2_title"),
            tr("wizard_step3_title"),
        ]
        descs = [
            tr("wizard_step1_desc"),
            tr("wizard_step2_desc"),
            tr("wizard_step3_desc"),
        ]
        self._title_lbl.setText(titles[step])
        self._desc_lbl.setText(descs[step])

    def _on_next(self) -> None:
        if self._current_step == self._STEP_PROFILE:
            name = self._name_edit.text().strip()
            if not name:
                self._name_edit.setFocus()
                return
            self._profile_name = name

        if self._current_step == self._TOTAL_STEPS - 1:
            self._finish()
        else:
            self._goto(self._current_step + 1)

    def _on_back(self) -> None:
        if self._current_step > 0:
            self._goto(self._current_step - 1)

    def _on_skip(self) -> None:
        mark_first_run_done()
        self.reject()

    def _finish(self) -> None:
        self._folder_path = self._folder_edit.text().strip()
        self._apply_choices()
        mark_first_run_done()
        self.finished_setup.emit()
        self.accept()

    # ── Seçim işleyicileri ────────────────────────────────────────────────────

    def _select_theme(self, theme_id: str) -> None:
        self._selected_theme = theme_id
        self._refresh_theme_btns()
        s = get_settings()
        s["theme"] = theme_id
        save_settings(s)
        apply_appearance_from_settings(s)
        self._apply_style()

    def _select_color(self, hex_color: str) -> None:
        self._profile_color = hex_color
        self._refresh_color_btns()

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, tr("wizard_browse"), str(Path.home())
        )
        if path:
            self._folder_edit.setText(path)

    def _refresh_theme_btns(self) -> None:
        for tid, btn in self._theme_btns.items():
            btn.setChecked(tid == self._selected_theme)
            accent = PALETTE.get("accent_blue", "#38BDF8")
            border = accent if btn.isChecked() else PALETTE.get("border", "#29324A")
            bg = PALETTE.get("bg_card2", "#131327") if btn.isChecked() \
                else PALETTE.get("bg_card", "#12122A")
            btn.setStyleSheet(
                f"QPushButton {{background:{bg};border:2px solid {border};"
                "border-radius:8px;padding:12px;font-size:14px;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};font-weight:600;}}"
                f"QPushButton:hover {{border-color:{accent};}}"
            )

    def _refresh_color_btns(self) -> None:
        for hex_color, btn in self._color_btns.items():
            checked = hex_color == self._profile_color
            btn.setChecked(checked)
            border = "#FFFFFF" if checked else "transparent"
            btn.setStyleSheet(
                f"QPushButton {{background:{hex_color};border-radius:14px;"
                f"border:2px solid {border};}}"
            )

    def _apply_choices(self) -> None:
        s = get_settings()
        s["theme"] = self._selected_theme
        if self._folder_path:
            s["default_input_dir"] = self._folder_path
        save_settings(s)
        apply_appearance_from_settings(s)

        if self._profile_name:
            key = self._profile_name.lower().replace(" ", "_")[:20]
            existing = get_users()
            if key not in existing:
                create_user(
                    key,
                    self._profile_name,
                    color=self._profile_color,
                )
            set_active_user(key)

    # ── Stil ─────────────────────────────────────────────────────────────────

    def _apply_style(self) -> None:
        p = PALETTE
        bg       = p.get("bg_panel",   "#0D0D1F")
        bg_hdr   = p.get("bg_deep",    "#08080F")
        border   = p.get("border",     "#29324A")
        text     = p.get("text_primary", "#E2E8F0")
        text_dim = p.get("text_dim",   "#64748B")
        text_sec = p.get("text_secondary", "#94A3B8")
        accent   = p.get("accent_blue", "#38BDF8")
        bg_input = p.get("bg_card2",   "#131327")

        self.setStyleSheet(f"""
            QDialog {{
                background: {bg};
                border: 1px solid {border};
                border-radius: 12px;
            }}
            QWidget#wzHeader {{
                background: {bg_hdr};
                border-bottom: 1px solid {border};
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
            }}
            QLabel#wzStepLbl {{
                color: {text_dim};
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#wzTitleLbl {{
                color: {text};
                font-size: 20px;
                font-weight: 800;
                background: transparent;
            }}
            QLabel#wzDescLbl {{
                color: {text_sec};
                font-size: 12px;
                background: transparent;
            }}
            QWidget#wzFooter {{
                background: {bg_hdr};
                border-top: 1px solid {border};
                border-bottom-left-radius: 12px;
                border-bottom-right-radius: 12px;
            }}
            QLabel#wzFieldLbl {{
                color: {text_sec};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#wzHintLbl {{
                color: {text_dim};
                font-size: 11px;
                background: transparent;
            }}
            QLineEdit#wzNameEdit, QLineEdit#wzFolderEdit {{
                background: {bg_input};
                border: 1.5px solid {border};
                border-radius: 7px;
                padding: 8px 12px;
                color: {text};
                font-size: 13px;
            }}
            QLineEdit#wzNameEdit:focus, QLineEdit#wzFolderEdit:focus {{
                border-color: {accent};
            }}
            QPushButton#wzNextBtn {{
                background: {accent};
                color: #000000;
                border: none;
                border-radius: 8px;
                padding: 8px 24px;
                font-size: 13px;
                font-weight: 700;
                min-width: 90px;
            }}
            QPushButton#wzNextBtn:hover {{
                background: {p.get('accent_cyan', '#22D3EE')};
            }}
            QPushButton#wzBackBtn {{
                background: {p.get('bg_card', '#12122A')};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 8px 18px;
                font-size: 13px;
            }}
            QPushButton#wzBackBtn:hover {{
                border-color: {accent};
            }}
            QPushButton#wzSkipBtn {{
                background: transparent;
                color: {text_dim};
                border: none;
                font-size: 12px;
            }}
            QPushButton#wzSkipBtn:hover {{
                color: {text};
            }}
            QPushButton#wzBrowseBtn {{
                background: {p.get('bg_card', '#12122A')};
                color: {text};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 8px 14px;
                font-size: 12px;
            }}
        """)
