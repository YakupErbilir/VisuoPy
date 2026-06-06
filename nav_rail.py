"""
YERB Suite - Navigation Rail (Sol Menü)
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QSize,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import QIcon, QColor, QCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from utils.svg_icon import render_svg_icon
from utils.ui_components import PALETTE
from utils.translations import tr
from utils.motion_profile import motion_duration, normalize_motion_profile
from application.services.profile_service import (
    create_user,
    get_active_user,
    get_users,
    is_profile_password_enabled,
    set_active_user,
    set_profile_password,
    verify_profile_password,
)

_TOOLTIP_DELAY_MS = 600

class NavItem(QWidget):
    """Nav rail item: line SVG icon + label (label hidden when rail collapsed)."""
    clicked = Signal(int)
    nav_key_pressed = Signal(int)

    def __init__(self, icon_id: str, label: str, index: int, parent=None):
        super().__init__(parent)
        self._index = index
        self._icon_id = icon_id
        self._active = False
        self._hover = False
        self._collapsed = False
        self._base_icon_size = 24
        self._tooltip_timer = QTimer(self)
        self._tooltip_timer.setSingleShot(True)
        self._tooltip_timer.setInterval(_TOOLTIP_DELAY_MS)
        self._tooltip_timer.timeout.connect(self._show_collapse_tooltip)
        self.setFixedHeight(56)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(label)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(8)

        self._bar = QWidget()
        self._bar.setFixedWidth(3)
        self._bar.setMinimumHeight(20)
        self._bar.setMaximumHeight(32)
        self._bar.setStyleSheet("background: transparent; border-radius: 2px;")

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(36, 36)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setStyleSheet(
            "background: transparent; border: none; padding: 0;")

        self._text_lbl = QLabel(label)
        self._text_lbl.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._text_lbl.setStyleSheet(
            f"color: {PALETTE['text_secondary']}; font-size: 11px;"
            "background: transparent; border: none;")

        lay.addWidget(self._bar)
        lay.addWidget(self._icon_lbl)
        lay.addWidget(self._text_lbl, 1)

        self._apply_style(False, False)

    def set_active(self, val: bool):
        self._active = val
        self._apply_style(val, self._hover)

    def set_text_visible(self, visible: bool):
        self._text_lbl.setVisible(visible)

    def set_label(self, label: str):
        """Etiket metnini güncelle (dil değişikliği için)"""
        self._text_lbl.setText(label)
        self.setAccessibleName(label)

    def set_collapsed(self, collapsed: bool) -> None:
        """Collapse durumunu bildir — True iken hover'da tooltip gösterilir."""
        self._collapsed = collapsed

    def _show_collapse_tooltip(self) -> None:
        if self._collapsed and self._hover:
            QToolTip.showText(
                QCursor.pos(),
                self._text_lbl.text(),
                self,
            )

    def _sync_icon(self, active: bool, hover: bool) -> None:
        p = PALETTE
        if active:
            color = p["accent_blue"]
        elif hover:
            color = p["text_primary"]
        else:
            color = p["text_secondary"]
        icon_size = self._base_icon_size + (2 if hover else 0)
        if active and hover:
            icon_size += 1
        self._icon_lbl.setPixmap(
            render_svg_icon(self._icon_id, color, size=icon_size, catalog="nav")
        )

    @staticmethod
    def _active_glow_rgba() -> tuple[str, int, int]:
        """Theme-aware glow color/alpha: darker themes get slightly stronger glow."""
        bg = QColor(PALETTE.get("bg_panel", "#111827"))
        base = QColor(PALETTE.get("accent_cyan", "#38bdf8"))
        lightness = bg.lightness()
        if lightness < 70:
            core_alpha, edge_alpha = 56, 18
        elif lightness < 120:
            core_alpha, edge_alpha = 46, 14
        else:
            core_alpha, edge_alpha = 32, 10
        return f"{base.red()}, {base.green()}, {base.blue()}", core_alpha, edge_alpha

    def _apply_style(self, active: bool, hover: bool):
        p = PALETTE
        focus_border = (
            f"border: 1px solid {p['accent_blue']};"
            if self.hasFocus()
            else "border: none;"
        )
        if active:
            glow_rgb, glow_core_a, glow_edge_a = self._active_glow_rgba()
            self.setStyleSheet(
                f"QWidget {{ background: {p['nav_active_bg']}; border-radius: 8px; {focus_border} }}")
            self._bar.setStyleSheet(
                f"background: {p['nav_active_border']}; border-radius: 2px;")
            self._icon_lbl.setStyleSheet(
                "background: qradialgradient("
                "cx:0.5, cy:0.5, radius:0.9, fx:0.5, fy:0.5,"
                f"stop:0 rgba({glow_rgb}, {glow_core_a}),"
                f"stop:1 rgba({glow_rgb}, {glow_edge_a}));"
                f"border: 1px solid {p['accent_cyan']};"
                "border-radius: 8px; padding: 0;"
            )
            self._text_lbl.setStyleSheet(
                f"color: {p['text_primary']}; font-size: 11px; font-weight: 700;"
                "background: transparent; border: none;")
        elif hover:
            self.setStyleSheet(
                f"QWidget {{ background: {p['bg_card']}; border-radius: 8px; {focus_border} }}")
            self._bar.setStyleSheet("background: transparent; border-radius: 2px;")
            self._icon_lbl.setStyleSheet(
                f"background: {p.get('bg_card2', p['bg_card'])};"
                f"border: 1px solid {p.get('glass_border_soft', p['border'])}; border-radius: 8px; padding: 0;"
            )
            self._text_lbl.setStyleSheet(
                f"color: {p['text_primary']}; font-size: 11px;"
                "background: transparent; border: none;")
        else:
            self.setStyleSheet(f"QWidget {{ background: transparent; border-radius: 8px; {focus_border} }}")
            self._bar.setStyleSheet("background: transparent; border-radius: 2px;")
            self._icon_lbl.setStyleSheet(
                "background: transparent; border: none; border-radius: 8px; padding: 0;"
            )
            self._text_lbl.setStyleSheet(
                f"color: {p['text_secondary']}; font-size: 11px;"
                "background: transparent; border: none;")
        self._sync_icon(active, hover)

    def enterEvent(self, e):
        self._hover = True
        self._apply_style(self._active, True)
        if self._collapsed:
            self._tooltip_timer.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._tooltip_timer.stop()
        QToolTip.hideText()
        self._apply_style(self._active, False)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._index)
        super().mousePressEvent(e)

    def focusInEvent(self, e):
        self._apply_style(self._active, self._hover)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._apply_style(self._active, self._hover)
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
            self.nav_key_pressed.emit(e.key())
            e.accept()
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self._index)
            e.accept()
            return
        super().keyPressEvent(e)

class NavRail(QWidget):
    page_changed = Signal(int)

    COLLAPSED_W = 64
    EXPANDED_W  = 210

    def __init__(
        self,
        parent=None,
        animations_enabled_getter: Callable[[], bool] | None = None,
        motion_profile_getter: Callable[[], str] | None = None,
    ):
        super().__init__(parent)
        self._animations_enabled_getter = animations_enabled_getter
        self._motion_profile_getter = motion_profile_getter
        self.setFixedWidth(self.COLLAPSED_W)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._expanded = False
        # Genişlerken etiketler animasyon bitene kadar gizli (dock kaydırması)
        self._rail_content_visible = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Header / Hamburger ──────────────────────────────────────────────
        self._hdr = QWidget()
        self._hdr.setFixedHeight(56)
        hdr_lay = QHBoxLayout(self._hdr)
        hdr_lay.setContentsMargins(8, 8, 8, 8)

        self._menu_btn = QPushButton()
        self._menu_btn.setFixedSize(44, 44)
        self._menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._menu_btn.setToolTip("Menüyü Aç / Kapat")
        self._menu_btn.setAccessibleName("NavRail menu toggle")
        self._update_menu_btn_appearance()
        self._menu_btn.clicked.connect(self.toggle)
        hdr_lay.addWidget(self._menu_btn)
        hdr_lay.addStretch()
        outer.addWidget(self._hdr)

        # ── Profile Selector ────────────────────────────────────────────────
        self._profile_widget = QWidget()
        profile_lay = QHBoxLayout(self._profile_widget)
        profile_lay.setContentsMargins(8, 4, 8, 4)
        profile_lay.setSpacing(4)

        self._profile_combo = QComboBox()
        self._profile_combo.setAccessibleName("Profile selector")
        self._profile_combo.setStyleSheet(f"""
            QComboBox {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
            }}
            QComboBox::drop-down {{ border: none; width: 20px; }}
            QComboBox QAbstractItemView {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                selection-background-color: {PALETTE['accent_blue']};
            }}
        """)
        self._profile_combo.setMinimumWidth(100)
        self._profile_combo.setMaximumWidth(180)
        self._profile_combo.currentTextChanged.connect(self._on_profile_changed)

        self._new_profile_btn = QPushButton("+")
        self._new_profile_btn.setFixedSize(24, 24)
        self._new_profile_btn.setToolTip("Yeni Profil")
        self._new_profile_btn.setAccessibleName("Create profile")
        self._update_profile_button_color()
        self._new_profile_btn.clicked.connect(self._on_new_profile)

        profile_lay.addWidget(self._new_profile_btn)
        profile_lay.addWidget(self._profile_combo, 1)
        outer.addWidget(self._profile_widget)

        self._refresh_profile_list()

        # Subtle separator
        sep = QFrame()
        sep.setObjectName("divider")
        sep.setFrameShape(QFrame.Shape.HLine)
        outer.addWidget(sep)

        # ── Nav Items ────────────────────────────────────────────────────────
        nav_items_widget = QWidget()
        nav_items_lay    = QVBoxLayout(nav_items_widget)
        nav_items_lay.setContentsMargins(0, 8, 0, 8)
        nav_items_lay.setSpacing(2)

        # (svg stem under resources/nav_icons/, translation_key)
        self._items_data = [
            ("home", "menu_home"),
            ("hash", "menu_hash"),
            ("microscope", "menu_analyzer"),
            ("calculator", "menu_calculator"),
            ("ai-classification", "menu_ai_classification"),
            ("image-enhancer", "menu_image_quality_enhancer"),
            ("renamer", "menu_renamer"),
            ("resizer", "menu_resizer"),
            ("editor", "menu_editor"),
            ("morph", "menu_morph"),
            ("user", "menu_profile"),
            ("settings", "menu_settings"),
            ("package", "menu_about"),
        ]
        self._items: list[NavItem] = []
        for idx, (icon_id, key) in enumerate(self._items_data):
            item = NavItem(icon_id, tr(key), idx)
            item.clicked.connect(self._on_item_clicked)
            item.nav_key_pressed.connect(self._on_item_nav_key)
            self._items.append(item)

        bottom_keys = {"menu_settings", "menu_about"}
        top_items: list[NavItem] = []
        bottom_items: list[NavItem] = []
        for idx, (_icon_id, key) in enumerate(self._items_data):
            target = bottom_items if key in bottom_keys else top_items
            target.append(self._items[idx])

        for item in top_items:
            nav_items_lay.addWidget(item)
        nav_items_lay.addStretch()

        bottom_sep = QFrame()
        bottom_sep.setObjectName("divider")
        bottom_sep.setFrameShape(QFrame.Shape.HLine)
        nav_items_lay.addWidget(bottom_sep)

        for item in bottom_items:
            nav_items_lay.addWidget(item)
        outer.addWidget(nav_items_widget, 1)

        # ── Bottom email label ────────────────────────────────────────────────
        self._email_lbl = QLabel("yakuperbilir\n@gmail.com")
        self._email_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._email_lbl.setStyleSheet(
            f"color:{PALETTE['text_dim']};font-size:9px;padding:8px 4px;"
            "background:transparent;border:none;"
        )
        self._email_lbl.setVisible(False)
        outer.addWidget(self._email_lbl)

        self._dock_anim_base_ms = 280
        self._width_anim = QParallelAnimationGroup(self)
        self._anim_min = QPropertyAnimation(self, b"minimumWidth", self)
        self._anim_max = QPropertyAnimation(self, b"maximumWidth", self)
        for a in (self._anim_min, self._anim_max):
            a.setDuration(self._dock_anim_base_ms)
        self._width_anim.addAnimation(self._anim_min)
        self._width_anim.addAnimation(self._anim_max)
        self._width_anim.finished.connect(self._on_dock_width_anim_finished)

        # Styling
        self.setStyleSheet(f"""
            NavRail {{
                background: {PALETTE['bg_panel']};
                border-right: 1px solid {PALETTE['border']};
            }}
        """)

        # Activate first item
        self._set_active(0)
        
        # Dil değişikliği callback'ini kaydet
        from utils.translations import register_language_change_callback
        register_language_change_callback(self._refresh_labels)

        self._apply_rail_expansion_state()

    def _apply_rail_expansion_state(self) -> None:
        """Dar modda yalnızca ikonlar; genişlerken metinler animasyon sonuna kadar bekler."""
        show = self._expanded and self._rail_content_visible
        collapsed = not self._expanded
        self._profile_combo.setVisible(show)
        self._email_lbl.setVisible(show)
        for item in self._items:
            item.set_text_visible(show)
            item.set_collapsed(collapsed)

    def _on_dock_width_anim_finished(self) -> None:
        """Genişleme tamamlanınca etiketleri göster; daralma için ek iş yok."""
        if self._expanded:
            self._rail_content_visible = True
            self._apply_rail_expansion_state()
        self.updateGeometry()

    def _update_menu_btn_appearance(self) -> None:
        pix = render_svg_icon("menu", PALETTE.get("text_primary", "#FFFFFF"), size=22, catalog="nav")
        self._menu_btn.setIcon(QIcon(pix))
        self._menu_btn.setIconSize(QSize(22, 22))
        ac = PALETTE.get("accent_blue", "#3b82f6")
        ac_light = PALETTE.get("accent_cyan", "#60a5fa")
        ac_hover = PALETTE.get("accent_cyan", "#08b6ff")
        ac_hover_light = PALETTE.get("accent_blue", "#93c5fd")
        ac_pressed = PALETTE.get("accent_blue", "#1e3a5f")
        self._menu_btn.setStyleSheet(f"""
            QPushButton {{
                background: {ac};
                border: 2px solid {ac_light};
                border-radius: 12px;
                padding: 4px;
            }}
            QPushButton:hover {{
                background: {ac_hover};
                border: 2px solid {ac_hover_light};
            }}
            QPushButton:pressed {{
                background: {ac_pressed};
                border: 2px solid {ac};
            }}
        """)

    def _set_active(self, idx: int):
        for i, item in enumerate(self._items):
            item.set_active(i == idx)
            if i == idx:
                item.setFocus(Qt.FocusReason.OtherFocusReason)

    def _on_item_clicked(self, idx: int):
        self._set_active(idx)
        self.page_changed.emit(idx)

    def _on_item_nav_key(self, key_code: int) -> None:
        curr = next((i for i, it in enumerate(self._items) if it.hasFocus()), 0)
        if key_code in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            self._items[(curr + 1) % len(self._items)].setFocus(Qt.FocusReason.TabFocusReason)
            return
        if key_code in (Qt.Key.Key_Up, Qt.Key.Key_Left):
            self._items[(curr - 1) % len(self._items)].setFocus(Qt.FocusReason.BacktabFocusReason)
            return
        if key_code == Qt.Key.Key_Home:
            self._items[0].setFocus(Qt.FocusReason.TabFocusReason)
            return
        if key_code == Qt.Key.Key_End:
            self._items[-1].setFocus(Qt.FocusReason.TabFocusReason)

    def keyPressEvent(self, e):
        curr = next((i for i, it in enumerate(self._items) if it._active), 0)
        if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            nxt = (curr + 1) % len(self._items)
            self._items[nxt].setFocus(Qt.FocusReason.TabFocusReason)
            e.accept()
            return
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Left):
            prv = (curr - 1) % len(self._items)
            self._items[prv].setFocus(Qt.FocusReason.BacktabFocusReason)
            e.accept()
            return
        if e.key() == Qt.Key.Key_Home:
            self._items[0].setFocus(Qt.FocusReason.TabFocusReason)
            e.accept()
            return
        if e.key() == Qt.Key.Key_End:
            self._items[-1].setFocus(Qt.FocusReason.TabFocusReason)
            e.accept()
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            fw = self.focusWidget()
            for item in self._items:
                if fw is item:
                    self._on_item_clicked(item._index)
                    e.accept()
                    return
        super().keyPressEvent(e)

    def _dock_animations_enabled(self) -> bool:
        if self._animations_enabled_getter is None:
            return True
        try:
            return bool(self._animations_enabled_getter())
        except Exception:
            return True

    def _motion_profile(self) -> str:
        if self._motion_profile_getter is None:
            return "normal"
        try:
            return normalize_motion_profile(self._motion_profile_getter())
        except Exception:
            return "normal"

    def toggle(self):
        self._expanded = not self._expanded
        opening = self._expanded
        target_w = self.EXPANDED_W if opening else self.COLLAPSED_W

        if not self._dock_animations_enabled():
            self._width_anim.stop()
            if opening:
                self._rail_content_visible = True
            else:
                self._rail_content_visible = False
            self._apply_rail_expansion_state()
            self.setFixedWidth(target_w)
            self.updateGeometry()
            return

        self._width_anim.stop()

        if opening:
            # Önce içerik gizli, panel genişler; bitince _on_dock_width_anim_finished
            self._rail_content_visible = False
            easing = QEasingCurve.Type.OutCubic
        else:
            # Daralırken önce yazıları kaldır, sonra genişlik küçülür (dock içe çekilir)
            self._rail_content_visible = False
            easing = QEasingCurve.Type.InCubic

        self._apply_rail_expansion_state()

        w0 = self.width()
        anim_ms = motion_duration(
            self._dock_anim_base_ms,
            self._motion_profile(),
            animations_enabled=True,
            minimum_ms=90,
        )
        if anim_ms <= 0:
            self.setFixedWidth(target_w)
            if opening:
                self._rail_content_visible = True
            self._apply_rail_expansion_state()
            self.updateGeometry()
            return
        for anim in (self._anim_min, self._anim_max):
            anim.setEasingCurve(easing)
            anim.setDuration(anim_ms)
            anim.setStartValue(w0)
            anim.setEndValue(target_w)

        self._width_anim.start()

    def _update_profile_button_color(self):
        """+ butonunun ve renk dairesinin rengini aktif profil rengine göre ayarlar."""
        active = get_active_user()
        users = get_users()
        color = users.get(active, {}).get("color", PALETTE['accent_green'])
        
        # + butonu rengi
        self._new_profile_btn.setStyleSheet(f"""
            QPushButton {{
                background: {color};
                color: white;
                border: none;
                border-radius: 12px;
                font-weight: bold;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background: {PALETTE['accent_green']};
            }}
        """)
        

    def _refresh_profile_list(self):
        """Kullanıcı profillerini combobox'a yükler."""
        users = get_users()
        active = get_active_user()

        self._profile_combo.blockSignals(True)
        self._profile_combo.clear()

        for key, data in users.items():
            display = data.get("display_name", key)
            self._profile_combo.addItem(display, key)

        for i in range(self._profile_combo.count()):
            if self._profile_combo.itemData(i) == active:
                self._profile_combo.setCurrentIndex(i)
                break

        self._profile_combo.blockSignals(False)
        self._update_profile_button_color()
        display = users.get(active, {}).get("display_name", active)
        self._new_profile_btn.setToolTip(
            tr("settings_new_profile")
            + "\n\n"
            + tr("nav_profile_dot_tip").format(name=display)
        )

    def _on_profile_changed(self, display_name: str):
        """Profil değiştiğinde çağrılır."""
        idx = self._profile_combo.currentIndex()
        if idx < 0:
            return
        user_key = self._profile_combo.itemData(idx)
        if not user_key:
            return

        current = get_active_user()
        if user_key != current:
            from PySide6.QtWidgets import QMessageBox, QInputDialog, QLineEdit
            if is_profile_password_enabled(user_key):
                pwd, ok = QInputDialog.getText(
                    self,
                    tr("profile_confirm_title"),
                    f"'{display_name}' profili şifreli. Şifre:",
                    QLineEdit.EchoMode.Password,
                    "",
                )
                if not ok or not verify_profile_password(user_key, pwd):
                    QMessageBox.warning(self, tr("profile_error_title"), "Şifre doğrulanamadı.")
                    self._refresh_profile_list()
                    return
            set_active_user(user_key)
            QMessageBox.information(
                self,
                tr("info_title"),
                tr("profile_activated").format(name=display_name) + "\n" +
                tr("settings_restore_info")
            )

    def _on_new_profile(self):
        """Yeni profil oluşturma dialogu."""
        from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox
        import random

        name, ok = QInputDialog.getText(
            self, tr("settings_new_profile"),
            tr("settings_profile_name"),
            QLineEdit.EchoMode.Normal,
            ""
        )
        if not ok or not name.strip():
            return

        key = name.strip().replace(" ", "_").lower()
        users = get_users()

        base_key = key
        counter = 1
        while key in users:
            key = f"{base_key}_{counter}"
            counter += 1

        colors = ["#6366F1", "#22C55E", "#F97316", "#8B5CF6", "#06B6D4", "#EC4899"]
        color = random.choice(colors)

        create_user(key, name.strip(), f"{name.strip()} çalışma alanı", color)
        add_pwd = QMessageBox.question(
            self,
            tr("profile_confirm_title"),
            "Bu profile şifre eklemek ister misiniz?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if add_pwd == QMessageBox.StandardButton.Yes:
            pwd, pwd_ok = QInputDialog.getText(
                self,
                tr("profile_confirm_title"),
                "Profil şifresi:",
                QLineEdit.EchoMode.Password,
                "",
            )
            if pwd_ok and pwd:
                set_profile_password(key, pwd)
        set_active_user(key)
        self._refresh_profile_list()

        QMessageBox.information(
            self,
            tr("success_title"),
            tr("profile_created").format(name=name.strip())
        )

    def refresh_theme(self):
        """Tema değişikliğinde tüm stil bileşenlerini güncelle"""
        # Ana arka plan
        self.setStyleSheet(f"""
            NavRail {{
                background: {PALETTE['bg_panel']};
                border-right: 1px solid {PALETTE['border']};
            }}
        """)
        self._update_menu_btn_appearance()
        # Profile combo
        self._profile_combo.setStyleSheet(f"""
            QComboBox {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
            }}
            QComboBox::drop-down {{ border: none; width: 20px; }}
            QComboBox QAbstractItemView {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                selection-background-color: {PALETTE['accent_blue']};
            }}
        """)
        # Nav item'ları yeni temaya göre güncelle
        for item in self._items:
            item._apply_style(item._active, False)
        self._refresh_labels()

    def _refresh_labels(self):
        """Dil değişikliğinde navigasyon etiketlerini yenile"""
        for idx, (_icon_id, key) in enumerate(self._items_data):
            if idx < len(self._items):
                self._items[idx].set_label(tr(key))
