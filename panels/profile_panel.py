"""
YERB Suite - Profile Panel
Ayrı panel olarak - Profil Ayarları, Notlar, Senaryolar sekmeleri
"""
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QMessageBox, QFileDialog, QScrollArea, QFrame,
    QLineEdit, QStackedWidget, QListWidget, QListWidgetItem, QDialog,
    QTextEdit, QDialogButtonBox, QColorDialog, QPushButton, QInputDialog,
    QSizePolicy, QCheckBox,
)
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen

import sys
import os
import json
from pathlib import Path
from datetime import datetime

from utils.ui_components import (
    PALETTE,
    build_intersect_groupbox_qss,
    Divider,
    PanelShell,
    StyledButton,
    LogPanel,
    SectionGroup,
    register_theme_refresh_callback,
)
from utils.svg_icon import qicon_svg
from utils.svg_icon import render_svg_icon
from utils.translations import tr, register_language_change_callback
from utils.segmented_control import SegmentedControl
from application.services.profile_service import (
    add_note,
    add_note_to_notebook,
    clear_profile_password,
    create_note_notebook,
    create_user,
    delete_note,
    delete_note_from_notebook,
    delete_note_notebook,
    delete_user,
    export_profile,
    export_all_presets,
    get_active_user,
    get_notes,
    get_all_presets,
    get_note_notebooks,
    get_notes_for_notebook,
    get_users,
    import_all_presets,
    import_profile,
    is_profile_password_enabled,
    set_profile_password,
    set_profile_defaults,
    set_active_user,
    update_user,
    verify_profile_password,
    get_profile_defaults,
    measure_input_bytes,
)
from application.services.scenario_service import (
    delete_scenario,
    export_scenario,
    import_scenario,
    load_scenario,
    list_scenarios,
    update_scenario_sharing,
)
from infrastructure.events import event_bus, AppEvent

def _fmt_bytes(b: int) -> str:
    """Byte sayısını okunabilir biçime çevir: B / KB / MB / GB."""
    if b >= 1_073_741_824:
        return f"{b / 1_073_741_824:.2f} GB"
    if b >= 1_048_576:
        return f"{b / 1_048_576:.1f} MB"
    if b >= 1024:
        return f"{b / 1024:.0f} KB"
    return f"{b} B"

class _ProfileSparkline(QWidget):
    """Scientific sparkline: Bezier smooth curve, gradient fill, grid lines, last-point marker."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: list[float] = []
        self.setMinimumHeight(32)

    def set_series(self, vals: list[float]) -> None:
        self._series = [float(v) for v in (vals or [])][-24:]
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect().adjusted(2, 4, -2, -4)
        if r.width() < 4 or r.height() < 4:
            return

        accent = QColor(PALETTE.get("accent_blue", "#3b82f6"))
        border_col = QColor(PALETTE.get("border", "#334155"))
        bg_col = QColor(PALETTE.get("bg_card", "#171726"))

        bg_col.setAlpha(120)
        p.setPen(QPen(border_col, 1.0))
        p.setBrush(QBrush(bg_col))
        p.drawRoundedRect(r, 5, 5)

        grid_col = QColor(PALETTE.get("text_secondary", "#94a3b8"))
        grid_col.setAlpha(28)
        p.setPen(QPen(grid_col, 1.0))
        for frac in (0.25, 0.5, 0.75):
            gy = int(r.top() + frac * r.height())
            p.drawLine(r.left() + 4, gy, r.right() - 4, gy)

        if len(self._series) < 2:
            p.end()
            return

        mn, mx = min(self._series), max(self._series)
        if abs(mx - mn) < 1e-9:
            mx = mn + 1.0

        w_usable = float(r.width() - 4)
        h_usable = float(r.height() - 4)
        n = len(self._series)

        def _pt(i: int, val: float):
            x = r.left() + 2.0 + (float(i) / float(n - 1)) * w_usable
            norm = (val - mn) / (mx - mn)
            y = r.bottom() - 2.0 - norm * h_usable
            return x, y

        pts = [_pt(i, v) for i, v in enumerate(self._series)]

        curve = QPainterPath()
        curve.moveTo(pts[0][0], pts[0][1])
        for i in range(1, len(pts)):
            x0, y0 = pts[i - 1]
            x1, y1 = pts[i]
            cx = (x0 + x1) / 2.0
            curve.cubicTo(cx, y0, cx, y1, x1, y1)

        fill_path = QPainterPath(curve)
        fill_path.lineTo(pts[-1][0], r.bottom() - 2.0)
        fill_path.lineTo(pts[0][0], r.bottom() - 2.0)
        fill_path.closeSubpath()

        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        fill_top = QColor(accent)
        fill_top.setAlpha(90)
        fill_bot = QColor(accent)
        fill_bot.setAlpha(8)
        grad.setColorAt(0.0, fill_top)
        grad.setColorAt(1.0, fill_bot)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPath(fill_path)

        line_col = QColor(accent)
        line_col.setAlpha(230)
        pen = QPen(line_col, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(curve)

        lx, ly = pts[-1]
        glow = QColor(accent)
        glow.setAlpha(40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(int(lx - 5), int(ly - 5), 10, 10)
        p.setBrush(QBrush(QColor(accent)))
        p.drawEllipse(int(lx - 3), int(ly - 3), 6, 6)
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawEllipse(int(lx - 1), int(ly - 1), 2, 2)

class _ProfileStatCard(QFrame):
    """Profile KPI mini-card: icon chip, title, large value, delta badge, scientific sparkline, accent side-bar."""

    _ACCENT_CYCLE = ["#3b82f6", "#06b6d4", "#8b5cf6", "#22c55e"]
    _inst_count = 0

    def __init__(self, title: str, icon_stem: str = "activity", parent=None):
        super().__init__(parent)
        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(20, 20)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title = QLabel(title)
        self._value = QLabel("0")
        self._delta = QLabel()
        self._delta.setVisible(False)
        self._spark = _ProfileSparkline()
        self._icon_stem = icon_stem
        self._accent_color = self._ACCENT_CYCLE[_ProfileStatCard._inst_count % len(self._ACCENT_CYCLE)]
        _ProfileStatCard._inst_count += 1

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self._title, 1)
        top.addWidget(self._delta, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(top)
        lay.addWidget(self._value)
        lay.addWidget(self._spark)
        self.setMinimumHeight(116)
        self._apply_theme()

    def set_value(self, v: str) -> None:
        self._value.setText(v)

    def set_series(self, vals: list[float]) -> None:
        self._spark.set_series(vals)
        if len(vals) >= 2:
            prev, last = vals[-2], vals[-1]
            if prev != 0:
                pct = ((last - prev) / abs(prev)) * 100.0
                sign = "▲" if pct >= 0 else "▼"
                col = PALETTE.get("success", "#22c55e") if pct >= 0 else PALETTE.get("error", "#ef4444")
                self._delta.setText(f"{sign}{abs(pct):.0f}%")
                self._delta.setStyleSheet(
                    f"color:{col};font-size:9px;font-weight:700;"
                    "background:transparent;border:none;padding:1px 3px;"
                )
                self._delta.setVisible(True)
            else:
                self._delta.setVisible(False)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = QColor(self._accent_color)
        bar_w, bar_x, bar_y = 3, 4, 8
        bar_h = self.height() - 16
        grad = QLinearGradient(bar_x, bar_y, bar_x, bar_y + bar_h)
        grad.setColorAt(0.0, accent)
        fade = QColor(accent)
        fade.setAlpha(40)
        grad.setColorAt(1.0, fade)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, 2, 2)
        p.end()

    def _apply_theme(self) -> None:
        accent = PALETTE.get("accent_blue", "#3b82f6")
        self._icon_lbl.setPixmap(render_svg_icon(self._icon_stem, accent, 16))
        self._title.setStyleSheet(
            f"font-size:11px;font-weight:700;color:{PALETTE.get('text_secondary', '#94a3b8')};"
            "background:transparent;border:none;"
        )
        self._value.setStyleSheet(
            f"font-size:22px;font-weight:800;color:{PALETTE.get('text_primary', '#f1f5f9')};"
            "background:transparent;border:none;"
        )
        self.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f"  stop:0 {PALETTE.get('bg_card', '#1f2937')},"
            f"  stop:1 {PALETTE.get('bg_card2', PALETTE.get('bg_panel', '#111827'))});"
            f"border:1px solid {PALETTE.get('border', '#334155')};"
            "border-radius:12px;"
        )

class _FavoriteToolsChart(QWidget):
    """Scientific horizontal bar chart: rounded gradient bars, zebra rows, percent labels, header line."""

    _ACCENT_COLORS = [
        "#3b82f6",  # blue
        "#06b6d4",  # cyan
        "#8b5cf6",  # purple
        "#22c55e",  # green
        "#f97316",  # orange
        "#eab308",  # yellow
        "#ec4899",  # pink
        "#ef4444",  # red
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[tuple[str, int]] = []
        self.setMinimumHeight(160)

    def set_items(self, items: list[tuple[str, int]]) -> None:
        self._items = [(str(k), int(v)) for k, v in (items or [])][:8]
        total_h = max(160, 28 + len(self._items) * 30)
        self.setMinimumHeight(total_h)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(4, 4, -4, -4)
        bg_col = QColor(PALETTE.get("bg_card", "#171726"))
        bg_col.setAlpha(160)
        border_col = QColor(PALETTE.get("border", "#334155"))
        p.setPen(QPen(border_col, 1.0))
        p.setBrush(QBrush(bg_col))
        p.drawRoundedRect(rect, 8, 8)

        if not self._items:
            p.setPen(QColor(PALETTE.get("text_secondary", "#94a3b8")))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Veri yok")
            p.end()
            return

        hdr_col = QColor(PALETTE.get("text_secondary", "#94a3b8"))
        hdr_col.setAlpha(40)
        hdr_line_y = rect.top() + 26
        p.setPen(QPen(hdr_col, 1.0))
        p.drawLine(rect.left() + 8, hdr_line_y, rect.right() - 8, hdr_line_y)
        hdr_font = QFont()
        hdr_font.setPixelSize(9)
        hdr_font.setWeight(QFont.Weight.Bold)
        p.setFont(hdr_font)
        p.setPen(QColor(PALETTE.get("text_secondary", "#94a3b8")))
        p.drawText(rect.left() + 10, rect.top() + 4, 88, 20,
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "ARAÇ")
        p.drawText(rect.left() + 100, rect.top() + 4, rect.width() - 150, 20,
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "KULLANIM")

        max_v = max(1, max(v for _, v in self._items))
        total = max(1, sum(v for _, v in self._items))
        row_h = 30
        label_w = 88
        pad_left = rect.left() + 10
        bar_left = pad_left + label_w + 4
        bar_right = rect.right() - 44
        bar_area = max(1, bar_right - bar_left)

        val_font = QFont()
        val_font.setPixelSize(10)
        val_font.setWeight(QFont.Weight.Bold)
        name_font = QFont()
        name_font.setPixelSize(10)

        for i, (name, val) in enumerate(self._items):
            row_y = hdr_line_y + 2 + i * row_h

            if i % 2 == 0:
                zebra_col = QColor(PALETTE.get("text_secondary", "#94a3b8"))
                zebra_col.setAlpha(12)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(zebra_col))
                p.drawRoundedRect(rect.left() + 2, row_y + 1, rect.width() - 4, row_h - 2, 4, 4)

            p.setFont(name_font)
            p.setPen(QColor(PALETTE.get("text_secondary", "#94a3b8")))
            p.drawText(pad_left, row_y, label_w, row_h,
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name[:14])

            bar_w = max(4, int(bar_area * (val / max_v)))
            bar_y = row_y + 7
            bar_h = row_h - 14
            accent_hex = self._ACCENT_COLORS[i % len(self._ACCENT_COLORS)]
            accent_c = QColor(accent_hex)
            grad = QLinearGradient(bar_left, 0, bar_left + bar_w, 0)
            grad.setColorAt(0.0, accent_c)
            c2 = QColor(PALETTE.get("accent_cyan", "#06b6d4"))
            c2.setAlpha(200)
            grad.setColorAt(1.0, c2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(QRectF(bar_left, bar_y, bar_w, bar_h), 3, 3)

            glow_c = QColor(accent_c)
            glow_c.setAlpha(20)
            p.setBrush(QBrush(glow_c))
            p.drawRoundedRect(QRectF(bar_left, bar_y - 1, bar_w + 1, bar_h + 2), 3, 3)

            pct = (val / total) * 100.0
            p.setFont(val_font)
            p.setPen(QColor(PALETTE.get("text_primary", "#f1f5f9")))
            p.drawText(bar_left + bar_w + 5, row_y, 38, row_h,
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       f"{pct:.0f}%")

        p.end()

class ProfilePanel(PanelShell):
    """Profile Panel - Profil yönetimi, notlar ve senaryolar"""
    _GAP_OUTER = 18
    _GAP_INNER = 10
    _CARD_MARGIN = (14, 14, 14, 14)
    _ROW_MIN_HEIGHT = 40
    _LIST_ROW_PX = 26
    
    def __init__(self, parent=None):
        super().__init__(scroll=True, show_title=False, parent=parent)
        self._scenario_rows: list[dict] = []
        self._stat_hist_processed: list[float] = []
        self._stat_hist_errors: list[float] = []
        self._build_ui()
        event_bus.subscribe("scenario.step.finished", self._on_app_event)
        event_bus.subscribe("scenario.workflow.finished", self._on_app_event)
        event_bus.subscribe("profile.usage.updated", self._on_app_event)
        event_bus.subscribe("worker.finished", self._on_app_event)

    def _prompt_profile_password(self, user_key: str) -> bool:
        if not is_profile_password_enabled(user_key):
            return True
        users = get_users()
        display = users.get(user_key, {}).get("display_name", user_key)
        pwd, ok = QInputDialog.getText(
            self,
            tr("profile_confirm_title"),
            f"'{display}' profili şifreli. Şifreyi girin:",
            QLineEdit.EchoMode.Password,
            "",
        )
        if not ok:
            return False
        if verify_profile_password(user_key, pwd):
            return True
        QMessageBox.warning(self, tr("profile_error_title"), tr("profile_password_verify_failed"))
        return False

    def _apply_motion(self) -> None:
        pass

    def _setup_a11y(self) -> None:
        pass

    def _build_ui(self):
        # PanelShell provides scroll + content_layout; configure it.
        self.content_layout.setContentsMargins(24, 20, 24, 20)
        self.content_layout.setSpacing(16)
        root = self.content_layout

        # Başlık
        self._title_lbl = QLabel(f"👤 {tr('menu_profile')}")
        self._title_lbl.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        root.addWidget(self._title_lbl)
        root.addWidget(Divider())
        
        # Dil değişikliğine kaydol
        register_language_change_callback(self._refresh_labels)

        # Ana içerik alanı
        content_grp = QWidget()
        content_grp.setObjectName("profileTabsShell")
        content_lay = QVBoxLayout(content_grp)
        content_lay.setSpacing(10)
        content_lay.setContentsMargins(0, 4, 0, 0)

        # Üç sekme — SegmentedControl (D7)
        self._profile_seg = SegmentedControl(
            [
                tr("profile_tab_settings"),
                tr("profile_tab_notes"),
                tr("profile_tab_scenarios"),
            ],
            current=0,
        )
        self._profile_seg.setMaximumWidth(460)
        self._profile_seg.current_changed.connect(self._switch_tab)
        content_lay.addWidget(self._profile_seg)

        # Sekme içerik stack'i
        self._pages = QStackedWidget()
        self._pages.setObjectName("profilePagesStack")
        self._pages.setMinimumHeight(700)
        self._pages.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Sekme 0: Profil Ayarları
        page_settings = self._create_settings_page()
        self._pages.addWidget(page_settings)

        # Sekme 1: Notlar
        page_notes = self._create_notes_page()
        self._pages.addWidget(page_notes)

        # Sekme 2: Senaryolar
        page_scenarios = self._create_scenarios_page()
        self._pages.addWidget(page_scenarios)

        content_lay.addWidget(self._pages, 1)
        root.addWidget(content_grp)

        # Log panel (UI sade kalsın diye varsayılan gizli)
        self._log = LogPanel()
        self._log.setMaximumHeight(120)
        self._log.setMinimumHeight(100)
        self._log.setVisible(False)
        root.addWidget(self._log)

        # Başlangıç verilerini yükle
        self._refresh_active_profile()
        self._refresh_profile_list()
        self._refresh_notes()
        self._refresh_scenarios_list()
        self._refresh_personal_stats()

        self._apply_theme()

    def _on_app_event(self, event: AppEvent) -> None:
        if event.topic not in {"scenario.step.finished", "scenario.workflow.finished", "profile.usage.updated", "worker.finished"}:
            return
        self._refresh_personal_stats()

    def _make_flat_card(self, object_name: str) -> QFrame:
        card = QFrame()
        card.setObjectName(object_name)
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        return card

    def _make_safe_vbox(self, parent=None, spacing: int | None = None, margins: tuple[int, int, int, int] | None = None) -> QVBoxLayout:
        lay = QVBoxLayout(parent)
        lay.setSpacing(self._GAP_INNER if spacing is None else spacing)
        m = self._CARD_MARGIN if margins is None else margins
        lay.setContentsMargins(*m)
        return lay

    def _make_safe_hbox(self, parent=None, spacing: int | None = None, margins: tuple[int, int, int, int] | None = None) -> QHBoxLayout:
        lay = QHBoxLayout(parent)
        lay.setSpacing(self._GAP_INNER if spacing is None else spacing)
        m = (0, 0, 0, 0) if margins is None else margins
        lay.setContentsMargins(*m)
        return lay

    def _apply_auto_spacing_rules(self, root: QWidget) -> None:
        # Enforce minimum spacing/margins recursively to avoid overlaps.
        stack: list[QWidget] = [root]
        while stack:
            w = stack.pop()
            lay = w.layout()
            if lay is not None:
                l, t, r, b = lay.getContentsMargins()
                lay.setContentsMargins(max(l, 8), max(t, 8), max(r, 8), max(b, 8))
                lay.setSpacing(max(lay.spacing(), self._GAP_INNER))
            for ch in w.findChildren(QWidget):
                if ch.parent() is w:
                    stack.append(ch)

    def _make_kpi_card(self, title: str) -> tuple[QFrame, QLabel, _ProfileSparkline]:
        card = self._make_flat_card("profileKpiCard")
        card.setMinimumHeight(186)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(4)
        ttl = QLabel(title)
        ttl.setStyleSheet(
            f"font-size:10px;font-weight:700;letter-spacing:0.5px;"
            f"color:{PALETTE.get('text_secondary', '#94a3b8')};"
            "background:transparent;border:none;"
        )
        trend_lbl = QLabel()
        trend_lbl.setVisible(False)
        trend_lbl.setStyleSheet(
            "font-size:9px;font-weight:700;background:transparent;border:none;padding:1px 3px;"
        )
        hdr_row.addWidget(ttl, 1)
        hdr_row.addWidget(trend_lbl, 0)

        val = QLabel("0")
        val.setStyleSheet(
            f"font-size:26px;font-weight:800;"
            f"color:{PALETTE.get('text_primary', '#e5e7eb')};"
            "background:transparent;border:none;"
        )
        spark = _ProfileSparkline()
        spark.setMinimumHeight(80)

        lay.addLayout(hdr_row)
        lay.addWidget(val)
        lay.addWidget(spark)

        card._trend_lbl = trend_lbl
        return card, val, spark

    def _auto_size_listwidget(self, w: QListWidget, *, min_rows: int = 2, max_rows: int = 8, extra_px: int = 16) -> None:
        row_px = w.sizeHintForRow(0)
        if row_px <= 0:
            row_px = self._LIST_ROW_PX
        rows = max(min_rows, min(max_rows, w.count() if w.count() > 0 else min_rows))
        h = row_px * rows + extra_px
        w.setMinimumHeight(h)
        w.setMaximumHeight(h)

    def _reflow_profile_layout(self) -> None:
        # Dynamically adapt section heights to current content and list sizes.
        if hasattr(self, "_profiles_manage_list"):
            self._auto_size_listwidget(self._profiles_manage_list, min_rows=2, max_rows=6, extra_px=18)
        if hasattr(self, "_favorite_tools_list"):
            self._auto_size_listwidget(self._favorite_tools_list, min_rows=4, max_rows=8, extra_px=20)
        if hasattr(self, "_history_list"):
            self._auto_size_listwidget(self._history_list, min_rows=5, max_rows=10, extra_px=20)

        if hasattr(self, "_settings_page"):
            sh = self._settings_page.sizeHint().height()
            self._settings_page.setMinimumHeight(max(760, sh))
        if hasattr(self, "_pages"):
            current = self._pages.currentWidget()
            if current is not None:
                self._pages.setMinimumHeight(max(700, current.sizeHint().height() + 24))

    def _on_save_profile_toolbar(self) -> None:
        self._log.append_log(tr("profile_log_settings_saved"), "ok")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_profile_layout()

    def _apply_theme(self) -> None:
        self._refresh_profile_chrome()

    def _refresh_profile_chrome(self):
        bg = PALETTE.get("bg_panel", "#111827")
        card_bg = PALETTE.get("bg_card", "#1f2937")
        border = PALETTE.get("border", "#334155")
        text = PALETTE.get("text_primary", "#e5e7eb")
        muted = PALETTE.get("text_secondary", "#94a3b8")
        bg_deep = PALETTE.get("bg_deep", "#08080F")
        accent = PALETTE.get("accent_blue", "#3b82f6")
        card2 = PALETTE.get("bg_card2", "#334155")

        group_qss = build_intersect_groupbox_qss(selector="QGroupBox", radius=12, margin_top=18, title_left=14, title_font_size=12)
        panel_qss = (
            group_qss +
            f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{"
            f"  background-color: {bg_deep}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 6px;"
            f"  padding: 6px 10px; font-size: 13px;"
            f"}} "
            f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{"
            f"  border: 1px solid {accent}; background-color: {card_bg};"
            f"}}"
        )
        for sg in self.findChildren(SectionGroup):
            sg.setStyleSheet(group_qss)
            sg.refresh_chrome_palette()
        input_qss = (
            f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{"
            f"  background-color: {bg_deep}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 6px;"
            f"  padding: 6px 10px; font-size: 13px;"
            f"}} "
            f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{"
            f"  border: 1px solid {accent}; background-color: {card_bg};"
            f"}}"
        )
        target = self._scroll_content if self._scroll_content is not None else self
        target.setStyleSheet(input_qss)

        if hasattr(self, "_title_lbl"):
            self._title_lbl.setStyleSheet(
                f"font-size:24px;font-weight:800;color:{accent};"
                f"background:transparent;border:none;padding:2px 0 6px 0;"
            )
        if hasattr(self, "_content_card"):
            self._content_card.setStyleSheet(
                f"QFrame#profileContentCard {{"
                f"  background: {card_bg};"
                f"  border: 1px solid {border};"
                f"  border-radius: 14px;"
                f"}}"
            )
        for card in getattr(self, "_settings_cards", []):
            n = card.objectName()
            card.setStyleSheet(
                f"QFrame#{n} {{"
                f"  background: {card_bg};"
                f"  border: 1px solid {border};"
                f"  border-radius: 12px;"
                f"}}"
            )
        for card in getattr(self, "_kpi_cards", []):
            n = card.objectName()
            card.setStyleSheet(
                f"QFrame#{n} {{"
                f"  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                f"    stop:0 {card_bg}, stop:1 {PALETTE.get('bg_card2', PALETTE.get('bg_panel', '#111827'))});"
                f"  border: 1px solid {border};"
                f"  border-radius: 12px;"
                f"}}"
            )
        if hasattr(self, "_pages"):
            self._pages.setStyleSheet(
                """
                QStackedWidget#profilePagesStack {
                    background: transparent;
                    border: none;
                    border-radius: 0px;
                }
                QStackedWidget#profilePagesStack > QWidget {
                    background: transparent;
                    border: none;
                }
                """
            )
        if hasattr(self, "_btn_profile_toolbar_save"):
            self._btn_profile_toolbar_save.setMinimumWidth(160)
        if hasattr(self, "_btn_profile_export_selected"):
            self._btn_profile_export_selected.setMinimumWidth(190)
        if hasattr(self, "_btn_profile_import_selected"):
            self._btn_profile_import_selected.setMinimumWidth(175)
        if hasattr(self, "_btn_export_excel"):
            self._btn_export_excel.setMinimumWidth(132)
        self._title_lbl.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{text};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        self._active_profile_lbl.setStyleSheet(
            f"color:{text};font-weight:700;font-size:15px;padding:4px 0;"
        )
        if hasattr(self, "_active_profile_meta_lbl"):
            self._active_profile_meta_lbl.setStyleSheet(
                f"color:{muted};font-size:12px;"
            )
        if hasattr(self, "_analytics_updated_lbl"):
            self._analytics_updated_lbl.setStyleSheet(
                f"color:{muted};font-size:10px;background:transparent;border:none;padding-right:2px;"
            )
        if hasattr(self, "_new_profile_edit"):
            self._new_profile_edit.setStyleSheet(
                f"background:{card_bg};color:{text};"
                f"padding:8px 10px;border:1px solid {border};border-radius:10px;font-size:13px;"
            )
        for extra_edit in (getattr(self, "_new_profile_email_edit", None), getattr(self, "_new_profile_phone_edit", None)):
            if extra_edit is not None:
                extra_edit.setStyleSheet(
                    f"background:{card_bg};color:{text};"
                    f"padding:8px 10px;border:1px solid {border};border-radius:10px;font-size:13px;"
                )
        self._notes_search_edit.setStyleSheet(
            f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};"
            f"padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;"
        )
        self._notes_list.setStyleSheet(
            f"""
            QListWidget {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 8px;
                border-bottom: 1px solid {PALETTE['border']};
            }}
        """
        )
        self._add_note_lbl.setStyleSheet(
            f"font-weight:600;color:{PALETTE['text_primary']};"
        )
        self._note_edit.setStyleSheet(
            f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};"
            f"padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;"
        )
        self._scenarios_search_edit.setStyleSheet(
            f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};"
            f"padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;"
        )
        self._scenarios_list.setStyleSheet(
            f"""
            QListWidget {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 10px;
                border-bottom: 1px solid {PALETTE['border']};
            }}
            QListWidget::item:selected {{
                background: {PALETTE['accent_blue']};
                color: white;
            }}
        """
        )
        combo_qss = f"""
            QComboBox {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 6px 8px;
            }}
            QComboBox::drop-down {{ border: none; width: 22px; }}
            QComboBox QAbstractItemView {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
            }}
        """
        list_qss = f"""
            QListWidget {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px;
            }}
            QListWidget::item {{
                padding: 8px;
                border-bottom: 1px solid {PALETTE['border']};
            }}
            QListWidget::item:selected {{
                background: {PALETTE.get('accent_blue', '#3b82f6')};
                color: #ffffff;
            }}
        """
        for cb in (
            getattr(self, "_scenario_visibility_combo", None),
            getattr(self, "_preset_tool_combo", None),
        ):
            if cb is not None:
                cb.setStyleSheet(combo_qss)
        for lw in (
            getattr(self, "_scenario_shared_with_list", None),
            getattr(self, "_preset_list", None),
        ):
            if lw is not None:
                lw.setStyleSheet(list_qss)
        if hasattr(self, "_preset_preview_scroll"):
            self._preset_preview_scroll.setStyleSheet(
                f"""
                QScrollArea {{
                    background: {PALETTE.get('bg_card', '#1f2937')};
                    border: 1px solid {PALETTE.get('border', '#334155')};
                    border-radius: 8px;
                }}
                QScrollArea > QWidget > QWidget {{
                    background: {PALETTE.get('bg_card', '#1f2937')};
                }}
                """
            )
        for w in (getattr(self, "_favorite_tools_list", None), getattr(self, "_history_list", None)):
            if w is not None:
                w.setStyleSheet(
                    f"""
                    QListWidget {{
                        background: {PALETTE.get('bg_card', '#1f2937')};
                        color: {PALETTE['text_primary']};
                        border: 1px solid {PALETTE.get('border', '#334155')};
                        border-radius: 8px;
                        padding: 4px;
                    }}
                    QListWidget::item {{
                        padding: 7px;
                        border-bottom: 1px solid {PALETTE.get('border', '#334155')};
                    }}
                    """
                )
        if hasattr(self, "_active_avatar_lbl"):
            self._active_avatar_lbl.setStyleSheet(
                f"font-size:28px;background:{card_bg};"
                f"border:1px solid {border};border-radius:32px;"
            )
        if hasattr(self, "_active_hero_frame"):
            self._active_hero_frame.setStyleSheet(
                f"background:{card_bg};"
                f"border:1px solid {border};"
                "border-radius:14px;"
            )
        if hasattr(self, "_profiles_manage_list"):
            self._profiles_manage_list.setStyleSheet(
                f"""
                QListWidget {{
                    background: {card_bg};
                    color: {text};
                    border: 1px solid {border};
                    border-radius: 10px;
                    padding: 6px;
                    font-size: 12px;
                }}
                QListWidget::item {{
                    padding: 10px 8px;
                    border-bottom: 1px solid {border};
                }}
                QListWidget::item:selected {{
                    background: {PALETTE.get('accent_blue', '#3b82f6')};
                    color: #ffffff;
                }}
                """
            )
        if hasattr(self, "_quick_export_btn"):
            self._quick_export_btn.setIcon(qicon_svg("download", "#FFFFFF", 16))
        if hasattr(self, "_quick_import_btn"):
            self._quick_import_btn.setIcon(qicon_svg("upload", "#FFFFFF", 16))
        for c in (
            getattr(self, "_card_runs", None),
            getattr(self, "_card_processed", None),
            getattr(self, "_card_errors", None),
            getattr(self, "_card_history", None),
        ):
            if c is not None:
                c._apply_theme()
        if hasattr(self, "_favorite_tools_chart"):
            self._favorite_tools_chart.update()
        self._refresh_profile_list()

    def _create_settings_page(self):
        """Profil Ayarları sekmesi — coordinator, delegates to sub-builders."""
        page = QWidget()
        self._settings_page = page
        self._settings_cards: list[QFrame] = []
        lay = self._make_safe_vbox(page, spacing=self._GAP_OUTER, margins=(24, 22, 24, 22))

        self._build_profile_management_section(lay)

        middle_row = self._make_safe_hbox(spacing=self._GAP_OUTER)
        left_col = self._make_safe_vbox(spacing=12, margins=(0, 0, 0, 0))
        right_col = self._make_safe_vbox(spacing=16, margins=(0, 0, 0, 0))
        self._build_kpi_section(left_col)
        self._build_analytics_section(right_col)
        right_col.addStretch(1)
        middle_row.addLayout(left_col, 3)
        middle_row.addLayout(right_col, 2)
        lay.addLayout(middle_row)
        lay.addSpacing(14)

        self._build_insights_toolbar_section(lay)

        self._apply_auto_spacing_rules(page)
        self._reflow_profile_layout()
        lay.addStretch()
        return page

    def _build_profile_management_section(self, lay: QVBoxLayout) -> None:
        """Section 1: Active profile hero + select/activate/delete + edit/create buttons."""
        profile_box = self._make_flat_card("profileManageCard")
        self._settings_cards.append(profile_box)
        profile_lay = self._make_safe_vbox(profile_box)
        profile_hdr = QLabel(tr("profile_mgmt_title"))
        self._profile_mgmt_hdr = profile_hdr
        profile_hdr.setStyleSheet(f"font-size:16px;font-weight:700;color:{PALETTE['text_primary']};")
        profile_lay.addWidget(profile_hdr)

        self._active_hero_frame = QFrame()
        hero_row = self._make_safe_hbox(self._active_hero_frame, margins=(12, 10, 12, 10))
        self._active_avatar_lbl = QLabel("👤")
        self._active_avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._active_avatar_lbl.setFixedSize(64, 64)
        hero_col = QVBoxLayout()
        hero_col.setSpacing(4)
        self._active_profile_lbl = QLabel()
        self._active_profile_meta_lbl = QLabel("-")
        self._active_profile_badge = QLabel(tr("profile_badge_active"))
        hero_col.addWidget(self._active_profile_lbl)
        hero_col.addWidget(self._active_profile_meta_lbl)
        hero_col.addWidget(self._active_profile_badge, 0, Qt.AlignmentFlag.AlignLeft)
        hero_row.addWidget(self._active_avatar_lbl)
        hero_row.addLayout(hero_col, 1)
        profile_lay.addWidget(self._active_hero_frame)

        select_row = self._make_safe_hbox(spacing=8)
        self._profile_list_combo = QComboBox()
        self._profile_list_combo.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_activate_profile = StyledButton(tr("settings_btn_activate"), "info")
        self._btn_activate_profile.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_activate_profile.setMinimumWidth(110)
        self._btn_activate_profile.clicked.connect(self._on_activate_profile)
        self._btn_delete_profile = StyledButton(tr("settings_btn_delete"), "danger")
        self._btn_delete_profile.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_delete_profile.setMinimumWidth(84)
        self._btn_delete_profile.clicked.connect(self._on_delete_profile)
        select_row.addWidget(self._profile_list_combo, 1)
        select_row.addWidget(self._btn_activate_profile)
        select_row.addWidget(self._btn_delete_profile)
        profile_lay.addLayout(select_row)

        self._btn_edit_profile = StyledButton(tr("settings_btn_edit"), "primary")
        self._btn_edit_profile.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_edit_profile.clicked.connect(self._on_edit_profile)
        profile_actions_row = self._make_safe_hbox(spacing=8)
        profile_actions_row.addWidget(self._btn_edit_profile, 0)
        self._btn_open_create_profile = StyledButton(tr("profile_btn_new"), "success")
        self._btn_open_create_profile.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_open_create_profile.clicked.connect(self._on_create_profile)
        profile_actions_row.addWidget(self._btn_open_create_profile, 0)
        profile_actions_row.addStretch()
        profile_lay.addLayout(profile_actions_row)
        lay.addWidget(profile_box)

    def _build_kpi_section(self, col: QVBoxLayout) -> None:
        """Section 2-left: 2×2 KPI metric grid cards."""
        kpi_box = self._make_flat_card("profileKpiGridCard")
        self._settings_cards.append(kpi_box)
        kpi_box_lay = self._make_safe_vbox(kpi_box, spacing=10, margins=(12, 12, 12, 12))
        kpi_hdr = QLabel("Profil Metrikleri")
        kpi_hdr.setStyleSheet(f"font-size:15px;font-weight:700;color:{PALETTE['text_primary']};")
        kpi_box_lay.addWidget(kpi_hdr)
        self._kpi_cards: list[QFrame] = []
        kpi_grid_top = self._make_safe_hbox(spacing=10)
        kpi_grid_bottom = self._make_safe_hbox(spacing=10)
        kpi_profiles_card, self._kpi_profiles_val, self._kpi_profiles_spark = self._make_kpi_card("TOPLAM KAYITLI PROFİL")
        kpi_scen_card, self._kpi_scenarios_val, self._kpi_scenarios_spark = self._make_kpi_card("AKTİF PROFİL SENARYOLARI")
        kpi_err_card, self._kpi_error_val, self._kpi_error_spark = self._make_kpi_card("HATA ORANI")
        kpi_proc_card, self._kpi_processed_val, self._kpi_processed_spark = self._make_kpi_card("VERİ KULLANIMI")
        self._kpi_cards.extend([kpi_profiles_card, kpi_scen_card, kpi_err_card, kpi_proc_card])
        kpi_grid_top.addWidget(kpi_profiles_card, 1)
        kpi_grid_top.addWidget(kpi_scen_card, 1)
        kpi_grid_bottom.addWidget(kpi_err_card, 1)
        kpi_grid_bottom.addWidget(kpi_proc_card, 1)
        kpi_box_lay.addLayout(kpi_grid_top)
        kpi_box_lay.addLayout(kpi_grid_bottom)
        col.addWidget(kpi_box)
        col.addStretch(1)

    def _build_analytics_section(self, col: QVBoxLayout) -> None:
        """Section 2-right: usage analytics box with stat cards and sparkline trends."""
        analytics_box = self._make_flat_card("profileAnalyticsCard")
        self._settings_cards.append(analytics_box)
        analytics_box.setMinimumHeight(420)
        analytics_lay = self._make_safe_vbox(analytics_box, spacing=12)
        analytics_hdr = QLabel(tr("profile_analytics_title"))
        self._profile_analytics_hdr = analytics_hdr
        analytics_hdr.setStyleSheet(f"font-size:16px;font-weight:700;color:{PALETTE['text_primary']};")
        analytics_lay.addWidget(analytics_hdr)
        self._analytics_updated_lbl = QLabel(tr("profile_analytics_last_update"))
        self._analytics_updated_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        analytics_lay.addWidget(self._analytics_updated_lbl)
        quick_row = self._make_safe_hbox(spacing=8)
        self._quick_export_btn = StyledButton(tr("profile_btn_export_quick"), "info")
        self._quick_export_btn.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._quick_export_btn.clicked.connect(self._export_single_profile)
        self._quick_import_btn = StyledButton(tr("profile_btn_import_quick"), "success")
        self._quick_import_btn.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._quick_import_btn.clicked.connect(self._import_single_profile)
        quick_row.addWidget(self._quick_export_btn)
        quick_row.addWidget(self._quick_import_btn)
        quick_row.addStretch()
        analytics_lay.addLayout(quick_row)
        stats_grid_1 = self._make_safe_hbox(spacing=8)
        self._card_runs = _ProfileStatCard("Toplam Çalıştırma", "refresh-cw")
        self._card_processed = _ProfileStatCard("İşlenen Görsel", "image")
        self._card_errors = _ProfileStatCard("Hata", "trash-2")
        self._card_history = _ProfileStatCard("Geçmiş Kayıt", "file-text")
        for c in (self._card_runs, self._card_processed):
            stats_grid_1.addWidget(c, 1)
        analytics_lay.addLayout(stats_grid_1)
        trend_row = self._make_safe_hbox(spacing=8)
        runs_trend_box = self._make_flat_card("runsTrendCard")
        runs_trend_box.setMinimumHeight(112)
        runs_trend_lay = self._make_safe_vbox(runs_trend_box, spacing=4, margins=(10, 6, 10, 6))
        runs_trend_lbl = QLabel(tr("profile_trend_runs"))
        self._runs_trend_lbl = runs_trend_lbl
        runs_trend_lbl.setFixedHeight(16)
        runs_trend_lbl.setStyleSheet(f"font-size:10px;color:{PALETTE['text_secondary']};")
        self._runs_trend = _ProfileSparkline()
        self._runs_trend.setMinimumHeight(74)
        runs_trend_lay.addWidget(runs_trend_lbl, 0)
        runs_trend_lay.addWidget(self._runs_trend, 1)
        proc_trend_box = self._make_flat_card("processedTrendCard")
        proc_trend_box.setMinimumHeight(112)
        proc_trend_lay = self._make_safe_vbox(proc_trend_box, spacing=4, margins=(10, 6, 10, 6))
        proc_trend_lbl = QLabel(tr("profile_trend_processed"))
        self._proc_trend_lbl = proc_trend_lbl
        proc_trend_lbl.setFixedHeight(16)
        proc_trend_lbl.setStyleSheet(f"font-size:10px;color:{PALETTE['text_secondary']};")
        self._processed_trend = _ProfileSparkline()
        self._processed_trend.setMinimumHeight(74)
        proc_trend_lay.addWidget(proc_trend_lbl, 0)
        proc_trend_lay.addWidget(self._processed_trend, 1)
        trend_row.addWidget(runs_trend_box, 1)
        trend_row.addWidget(proc_trend_box, 1)
        analytics_lay.addLayout(trend_row)
        col.addWidget(analytics_box)
        col.addSpacing(14)

    def _build_insights_toolbar_section(self, lay: QVBoxLayout) -> None:
        """Section 3: Favourite tools + history side-by-side, then settings toolbar."""
        insights_row = self._make_safe_hbox(spacing=16)
        insights_row.setContentsMargins(0, 8, 0, 0)
        fav_box = self._make_flat_card("profileFavToolsCard")
        self._settings_cards.append(fav_box)
        fav_box.setMinimumHeight(250)
        fav_lay = self._make_safe_vbox(fav_box, spacing=12)
        fav_hdr = QLabel(tr("profile_fav_tools_title"))
        self._fav_hdr_lbl = fav_hdr
        fav_hdr.setStyleSheet(f"font-size:16px;font-weight:700;color:{PALETTE['text_primary']};")
        fav_lay.addWidget(fav_hdr)
        self._favorite_tools_chart = _FavoriteToolsChart()
        self._favorite_tools_chart.setVisible(False)
        fav_lay.addWidget(self._favorite_tools_chart)
        self._favorite_tools_list = QListWidget()
        self._favorite_tools_list.setMinimumHeight(220)
        fav_lay.addWidget(self._favorite_tools_list)
        hist_box = self._make_flat_card("profileHistoryCard")
        self._settings_cards.append(hist_box)
        hist_box.setMinimumHeight(250)
        hist_lay = self._make_safe_vbox(hist_box, spacing=12)
        hist_hdr = QLabel(tr("profile_history_title"))
        self._hist_hdr_lbl = hist_hdr
        hist_hdr.setStyleSheet(f"font-size:16px;font-weight:700;color:{PALETTE['text_primary']};")
        hist_lay.addWidget(hist_hdr)
        self._history_list = QListWidget()
        self._history_list.setMinimumHeight(220)
        hist_lay.addWidget(self._history_list)
        insights_row.addWidget(fav_box, 1)
        insights_row.addWidget(hist_box, 1)
        lay.addLayout(insights_row)

        tools_box = self._make_flat_card("profileToolsCard")
        self._settings_cards.append(tools_box)
        tools_lay = self._make_safe_vbox(tools_box, spacing=8, margins=(14, 12, 14, 12))
        tools_hdr = QLabel(tr("profile_toolbar_title"))
        self._toolbar_hdr_lbl = tools_hdr
        tools_hdr.setStyleSheet(f"font-size:15px;font-weight:700;color:{PALETTE['text_primary']};")
        tools_lay.addWidget(tools_hdr, 0, Qt.AlignmentFlag.AlignHCenter)
        tools_actions = self._make_safe_hbox(spacing=8)
        self._btn_profile_toolbar_save = StyledButton(tr("profile_btn_save_settings"), "primary")
        self._btn_profile_toolbar_save.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_profile_toolbar_save.clicked.connect(self._on_save_profile_toolbar)
        self._btn_profile_export_selected = StyledButton(tr("profile_btn_export_selected"), "info")
        self._btn_profile_export_selected.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_profile_export_selected.clicked.connect(self._export_single_profile)
        self._btn_profile_import_selected = StyledButton(tr("profile_btn_import_selected"), "success")
        self._btn_profile_import_selected.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_profile_import_selected.clicked.connect(self._import_single_profile)
        tools_actions.addStretch()
        tools_actions.addWidget(self._btn_profile_toolbar_save)
        tools_actions.addWidget(self._btn_profile_export_selected)
        tools_actions.addWidget(self._btn_profile_import_selected)
        tools_actions.addStretch()
        tools_lay.addLayout(tools_actions)
        lay.addWidget(tools_box, 0, Qt.AlignmentFlag.AlignHCenter)

    def _create_notes_page(self):
        """Notlar sekmesi"""
        page = QWidget()
        lay = self._make_safe_vbox(page, spacing=self._GAP_OUTER, margins=(12, 12, 12, 12))
        notebook_row = self._make_safe_hbox(spacing=8)
        self._notebook_combo = QComboBox()
        self._notebook_combo.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_new_notebook = StyledButton("Not Defteri +", "primary")
        self._btn_new_notebook.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_del_notebook = StyledButton("Defteri Sil", "danger")
        self._btn_del_notebook.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_new_notebook.clicked.connect(self._on_create_notebook)
        self._btn_del_notebook.clicked.connect(self._on_delete_notebook)
        self._notebook_combo.currentIndexChanged.connect(self._refresh_notes)
        notebook_row.addWidget(QLabel("Not Defteri"))
        notebook_row.addWidget(self._notebook_combo, 1)
        notebook_row.addWidget(self._btn_new_notebook)
        notebook_row.addWidget(self._btn_del_notebook)
        lay.addLayout(notebook_row)

        # Notlar listesi
        self._notes_search_edit = QLineEdit()
        self._notes_search_edit.setPlaceholderText(tr("profile_search_notes_placeholder"))
        self._notes_search_edit.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._notes_search_edit.setStyleSheet(
            f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};"
            f"padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;"
        )
        self._notes_search_edit.textChanged.connect(self._refresh_notes)
        lay.addWidget(self._notes_search_edit)

        self._notes_list = QListWidget()
        self._notes_list.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        self._notes_list.setMinimumHeight(220)
        self._notes_list.setStyleSheet(f"""
            QListWidget {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 8px;
                border-bottom: 1px solid {PALETTE['border']};
            }}
        """)
        lay.addWidget(self._notes_list)

        # Not ekleme
        self._add_note_lbl = QLabel(tr("settings_note_add"))
        self._add_note_lbl.setStyleSheet(f"font-weight:600;color:{PALETTE['text_primary']};")
        lay.addWidget(self._add_note_lbl)
        
        note_input_row = self._make_safe_hbox(spacing=8)
        self._note_edit = QLineEdit()
        self._note_edit.setPlaceholderText(tr("settings_note_placeholder"))
        self._note_edit.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._note_edit.setStyleSheet(f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;")
        self._btn_add_note = StyledButton(tr("settings_btn_add_note"), "success")
        self._btn_add_note.setFixedWidth(70)
        self._btn_add_note.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_add_note.clicked.connect(self._on_add_note)
        self._btn_del_note = StyledButton(tr("settings_btn_del_note"), "danger")
        self._btn_del_note.setFixedWidth(60)
        self._btn_del_note.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_del_note.clicked.connect(self._on_delete_note)

        note_input_row.addWidget(self._note_edit, 1)
        note_input_row.addWidget(self._btn_add_note)
        note_input_row.addWidget(self._btn_del_note)
        lay.addLayout(note_input_row)
        
        self._apply_auto_spacing_rules(page)
        lay.addStretch()
        return page

    def _create_scenarios_page(self):
        """Senaryolar sekmesi"""
        page = QWidget()
        lay = self._make_safe_vbox(page, spacing=self._GAP_OUTER, margins=(12, 12, 12, 12))

        # Senaryolar listesi
        self._scenarios_search_edit = QLineEdit()
        self._scenarios_search_edit.setPlaceholderText(tr("profile_search_scenarios_placeholder"))
        self._scenarios_search_edit.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._scenarios_search_edit.setStyleSheet(
            f"background:{PALETTE['bg_card']};color:{PALETTE['text_primary']};"
            f"padding:6px;border:1px solid {PALETTE['border']};border-radius:4px;"
        )
        self._scenarios_search_edit.textChanged.connect(self._refresh_scenarios_list)
        lay.addWidget(self._scenarios_search_edit)

        self._scenarios_list = QListWidget()
        self._scenarios_list.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        self._scenarios_list.setMinimumHeight(220)
        self._scenarios_list.setStyleSheet(f"""
            QListWidget {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 10px;
                border-bottom: 1px solid {PALETTE['border']};
            }}
            QListWidget::item:selected {{
                background: {PALETTE['accent_blue']};
                color: white;
            }}
        """)
        self._scenarios_list.currentRowChanged.connect(self._on_scenario_selection_changed)
        lay.addWidget(self._scenarios_list)

        share_box = SectionGroup("Paylaşım")
        share_lay = self._make_safe_vbox(share_box, spacing=8)
        share_mode_row = self._make_safe_hbox(spacing=8)
        share_mode_row.addWidget(QLabel("Görünürlük"))
        self._scenario_visibility_combo = QComboBox()
        self._scenario_visibility_combo.addItem("Özel (private)", "private")
        self._scenario_visibility_combo.addItem("Paylaşımlı (shared)", "shared")
        self._scenario_visibility_combo.addItem("Herkese Açık (public)", "public")
        share_mode_row.addWidget(self._scenario_visibility_combo, 1)
        share_lay.addLayout(share_mode_row)
        share_targets_row = self._make_safe_hbox(spacing=8)
        share_targets_row.addWidget(QLabel("Paylaşılacak Profiller"))
        share_targets_wrap = self._make_safe_vbox(spacing=6, margins=(0, 0, 0, 0))
        self._scenario_shared_with_list = QListWidget()
        self._scenario_shared_with_list.setMinimumHeight(110)
        self._scenario_shared_with_list.setMaximumHeight(180)
        share_targets_wrap.addWidget(self._scenario_shared_with_list)
        share_targets_row.addLayout(share_targets_wrap, 1)
        share_lay.addLayout(share_targets_row)
        self._scenario_share_apply_btn = StyledButton(tr("profile_share_apply_btn"), "primary")
        self._scenario_share_apply_btn.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._scenario_share_apply_btn.clicked.connect(self._apply_scenario_sharing)
        share_lay.addWidget(self._scenario_share_apply_btn)
        self._scenario_visibility_combo.currentIndexChanged.connect(self._on_sharing_visibility_changed)
        lay.addWidget(share_box)

        # Senaryo butonları
        scen_btn_row = self._make_safe_hbox(spacing=8)
        self._btn_export_scen = StyledButton(tr("settings_export_scenario"), "info")
        self._btn_export_scen.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_export_scen.clicked.connect(self._export_single_scenario)
        self._btn_import_scen = StyledButton(tr("settings_import_scenario"), "success")
        self._btn_import_scen.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_import_scen.clicked.connect(self._import_single_scenario)
        self._btn_delete_scen = StyledButton(tr("settings_delete_scenario"), "danger")
        self._btn_delete_scen.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_delete_scen.clicked.connect(self._delete_single_scenario)
        
        scen_btn_row.addWidget(self._btn_export_scen)
        scen_btn_row.addWidget(self._btn_import_scen)
        scen_btn_row.addWidget(self._btn_delete_scen)
        scen_btn_row.addStretch()
        lay.addLayout(scen_btn_row)

        preset_box = SectionGroup("Önayarlar / Presets")
        preset_lay = self._make_safe_vbox(preset_box, spacing=8)
        preset_top = self._make_safe_hbox(spacing=8)
        self._preset_tool_combo = QComboBox()
        self._preset_tool_combo.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._preset_tool_combo.addItem("Tümü", "__all__")
        self._preset_tool_combo.currentIndexChanged.connect(self._refresh_presets_list)
        preset_top.addWidget(QLabel("Panel"))
        preset_top.addWidget(self._preset_tool_combo, 1)
        preset_lay.addLayout(preset_top)
        self._preset_list = QListWidget()
        self._preset_list.setMinimumHeight(160)
        self._preset_list.currentRowChanged.connect(self._on_preset_selected)
        preset_lay.addWidget(self._preset_list)
        self._preset_preview_scroll = QScrollArea()
        self._preset_preview_scroll.setWidgetResizable(True)
        self._preset_preview_scroll.setMinimumHeight(150)
        self._preset_preview_wrap = QWidget()
        self._preset_preview_lay = self._make_safe_vbox(self._preset_preview_wrap, spacing=8, margins=(8, 8, 8, 8))
        self._preset_preview_scroll.setWidget(self._preset_preview_wrap)
        preset_lay.addWidget(self._preset_preview_scroll)
        preset_btns = self._make_safe_hbox(spacing=8)
        self._btn_export_presets = StyledButton(tr("profile_btn_export_presets"), "info")
        self._btn_import_presets = StyledButton(tr("profile_btn_import_presets"), "success")
        self._btn_export_presets.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_import_presets.setMinimumHeight(self._ROW_MIN_HEIGHT)
        self._btn_export_presets.clicked.connect(self._export_presets_bundle)
        self._btn_import_presets.clicked.connect(self._import_presets_bundle)
        preset_btns.addWidget(self._btn_export_presets)
        preset_btns.addWidget(self._btn_import_presets)
        preset_btns.addStretch()
        preset_lay.addLayout(preset_btns)
        lay.addWidget(preset_box)
        
        self._apply_auto_spacing_rules(page)
        lay.addStretch()
        return page

    def _switch_tab(self, idx: int):
        self._pages.setCurrentIndex(idx)
        if hasattr(self, "_profile_seg"):
            self._profile_seg.set_current(idx)
        self._reflow_profile_layout()

    # =========================================================
    # PROFIL FONKSIYONLARI
    # =========================================================
    def _refresh_active_profile(self):
        active = get_active_user()
        users = get_users()
        data = users.get(active, {}) if isinstance(users, dict) else {}
        display = data.get("display_name", active)
        created = data.get("created_at", "-")
        contact = data.get("contact", {}) if isinstance(data, dict) else {}
        email = str(contact.get("email", "") or "").strip() if isinstance(contact, dict) else ""
        phone = str(contact.get("phone", "") or "").strip() if isinstance(contact, dict) else ""
        self._active_profile_lbl.setText(f"{tr('profile_active_prefix')}{display}")
        if hasattr(self, "_active_profile_meta_lbl"):
            meta = f"{tr('profile_meta_created_prefix')}{created}"
            if email:
                meta += f"  •  {email}"
            if phone:
                meta += f"  •  {phone}"
            self._active_profile_meta_lbl.setText(meta)
        if hasattr(self, "_active_profile_badge"):
            self._active_profile_badge.setText(tr("profile_badge_active"))
        self._refresh_personal_stats()

    def _refresh_personal_stats(self):
        users = get_users()
        active = get_active_user()
        u = users.get(active, {}) if isinstance(users, dict) else {}
        usage = u.get("usage_stats", {}) if isinstance(u, dict) else {}
        runs = int(usage.get("total_runs", 0) or 0)
        processed = int(usage.get("total_processed", 0) or 0)
        errors = int(usage.get("total_errors", 0) or 0)
        total_bytes = int(usage.get("total_bytes_processed", 0) or 0)
        history = usage.get("history", [])
        hlen = len(history) if isinstance(history, list) else 0
        self._card_runs.set_value(str(runs))
        self._card_processed.set_value(str(processed))
        self._card_errors.set_value(str(errors))
        self._card_history.set_value(str(hlen))

        hist = history if isinstance(history, list) else []
        proc_series = [float(max(0, int(x.get("processed", 0) or 0))) for x in hist[:24]][::-1]
        err_series = [float(max(0, int(x.get("errors", 0) or 0))) for x in hist[:24]][::-1]
        self._card_processed.set_series(proc_series)
        self._card_errors.set_series(err_series)
        self._card_runs.set_series([float(runs)] + proc_series[-23:])
        self._card_history.set_series([float(hlen)] + [float(i + 1) for i in range(max(0, min(23, hlen - 1)))])
        if hasattr(self, "_runs_trend"):
            self._runs_trend.set_series([float(runs)] + proc_series[-23:])
        if hasattr(self, "_processed_trend"):
            self._processed_trend.set_series(proc_series)
        def _update_kpi_trend(card_list, card_attr, series: list[float]) -> None:
            for c in card_list:
                if getattr(c, "_trend_lbl", None) is None:
                    continue
                trend_lbl = c._trend_lbl
                if len(series) >= 2:
                    prev, last = series[-2], series[-1]
                    if prev != 0:
                        pct = ((last - prev) / abs(prev)) * 100.0
                        sign = "▲" if pct >= 0 else "▼"
                        col = PALETTE.get("success", "#22c55e") if pct >= 0 else PALETTE.get("error", "#ef4444")
                        trend_lbl.setText(f"{sign}{abs(pct):.0f}%")
                        trend_lbl.setStyleSheet(
                            f"color:{col};font-size:9px;font-weight:700;"
                            "background:transparent;border:none;padding:1px 3px;"
                        )
                        trend_lbl.setVisible(True)
                        return
                trend_lbl.setVisible(False)

        if hasattr(self, "_kpi_profiles_val"):
            total_profiles = len(users) if isinstance(users, dict) else 0
            self._kpi_profiles_val.setText(str(total_profiles))
            prof_series = [float(total_profiles)] * 8
            if hasattr(self, "_kpi_profiles_spark"):
                self._kpi_profiles_spark.set_series(prof_series)
            _update_kpi_trend(
                [c for c in getattr(self, "_kpi_cards", []) if "profiles" in c.objectName().lower() or c is getattr(self, "_kpi_profiles_card", None)],
                "_kpi_profiles_spark", prof_series,
            )
        if hasattr(self, "_kpi_scenarios_val"):
            active_scen = len(list_scenarios(for_user=active))
            self._kpi_scenarios_val.setText(str(active_scen))
            scen_series = [float(active_scen)] + [float(max(0, active_scen - 1))] * 7
            if hasattr(self, "_kpi_scenarios_spark"):
                self._kpi_scenarios_spark.set_series(scen_series)
        if hasattr(self, "_kpi_error_val"):
            total = max(1, processed)
            err_rate = (errors / total) * 100.0
            self._kpi_error_val.setText(f"{err_rate:.1f}%")
            err_spark_series = [float(max(0.0, err_rate))] + err_series[-7:]
            if hasattr(self, "_kpi_error_spark"):
                self._kpi_error_spark.set_series(err_spark_series)
        if hasattr(self, "_kpi_processed_val"):
            size_str = _fmt_bytes(total_bytes)
            self._kpi_processed_val.setText(f"{processed}")
            if hasattr(self, "_kpi_processed_size_lbl"):
                self._kpi_processed_size_lbl.setText(size_str)
            proc_spark_series = proc_series[-8:] if proc_series else [0.0] * 8
            if hasattr(self, "_kpi_processed_spark"):
                self._kpi_processed_spark.set_series(proc_spark_series)
        if hasattr(self, "_analytics_updated_lbl"):
            self._analytics_updated_lbl.setText(
                f"Son güncelleme: {datetime.now().strftime('%H:%M:%S')}"
            )

        if hasattr(self, "_favorite_tools_list"):
            self._favorite_tools_list.clear()
            fav = u.get("favorite_tools", {}) if isinstance(u, dict) else {}
            if isinstance(fav, dict) and fav:
                top_items = sorted(fav.items(), key=lambda kv: int(kv[1]), reverse=True)[:8]
                if hasattr(self, "_favorite_tools_chart"):
                    self._favorite_tools_chart.set_items([(str(k), int(v)) for k, v in top_items])
                for tool, cnt in top_items:
                    self._favorite_tools_list.addItem(f"{tool}  •  {cnt}")
            else:
                if hasattr(self, "_favorite_tools_chart"):
                    self._favorite_tools_chart.set_items([])
                self._favorite_tools_list.addItem("Henüz veri yok")
        if hasattr(self, "_history_list"):
            self._history_list.clear()
            if hist:
                for item in hist[:20]:
                    ts = item.get("ts", "")
                    tool = item.get("tool", "unknown")
                    p = int(item.get("processed", 0) or 0)
                    t = int(item.get("total", 0) or 0)
                    ok = "OK" if item.get("success") else "ERR"
                    b = int(item.get("bytes_input", 0) or 0)
                    size_part = f"  •  {_fmt_bytes(b)}" if b > 0 else ""
                    self._history_list.addItem(f"{ts}  •  {tool}  •  {p}/{t}{size_part}  •  {ok}")
            else:
                self._history_list.addItem("Henüz işlem geçmişi yok")
        self._reflow_profile_layout()

    def _refresh_profile_list(self):
        users = get_users()
        active = get_active_user()
        
        self._profile_list_combo.blockSignals(True)
        self._profile_list_combo.clear()
        
        for key, data in users.items():
            display = data.get("display_name", key)
            is_active = tr("profile_active_suffix") if key == active else ""
            self._profile_list_combo.addItem(f"{display}{is_active}", key)
        
        active_idx = self._profile_list_combo.findData(active)
        if active_idx >= 0:
            self._profile_list_combo.setCurrentIndex(active_idx)
        
        self._profile_list_combo.blockSignals(False)

        if hasattr(self, "_profiles_manage_list"):
            self._profiles_manage_list.clear()
            for key, data in users.items():
                display = data.get("display_name", key)
                created = data.get("created_at", "-")
                suffix = " [AKTİF]" if key == active else ""
                self._profiles_manage_list.addItem(f"{display}{suffix}  •  {created}")
            if self._profiles_manage_list.count() == 0:
                self._profiles_manage_list.addItem("Profil bulunamadı")

        self._rebuild_sharing_profile_checklist([])
        
        # Renk güncelle
        color = users.get(active, {}).get("color", PALETTE['border'])
        self._profile_list_combo.setStyleSheet(f"""
            QComboBox {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 2px solid {color};
                border-radius: 6px;
                padding: 6px;
                font-weight: 500;
            }}
            QComboBox::drop-down {{ border: none; width: 24px; }}
            QComboBox QAbstractItemView {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                selection-background-color: {color};
            }}
        """)
        self._reflow_profile_layout()

    def _rebuild_sharing_profile_checklist(self, selected: list[str]) -> None:
        if not hasattr(self, "_scenario_shared_with_list"):
            return
        self._scenario_shared_with_list.clear()
        active = get_active_user()
        users = get_users()
        selected_set = {str(x) for x in (selected or [])}
        for key, data in users.items():
            if key == active:
                continue
            label = data.get("display_name", key) if isinstance(data, dict) else key
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if key in selected_set else Qt.CheckState.Unchecked)
            self._scenario_shared_with_list.addItem(item)

    def _on_sharing_visibility_changed(self, _idx: int) -> None:
        vis = str(self._scenario_visibility_combo.currentData() or "private")
        enabled = vis == "shared"
        self._scenario_shared_with_list.setEnabled(enabled)

    def _on_activate_profile(self):
        idx = self._profile_list_combo.currentIndex()
        if idx < 0:
            return
        user_key = self._profile_list_combo.itemData(idx)
        if not user_key:
            return
        if user_key == get_active_user():
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_already_active"))
            return
        if not self._prompt_profile_password(user_key):
            return
        set_active_user(user_key)
        self._refresh_active_profile()
        self._refresh_profile_list()
        self._refresh_notes()
        self._refresh_scenarios_list()
        users = get_users()
        display = users.get(user_key, {}).get("display_name", user_key)
        self._log.append_log(tr("profile_activated").format(name=display), "ok")

    def _on_delete_profile(self):
        idx = self._profile_list_combo.currentIndex()
        if idx < 0:
            return
        user_key = self._profile_list_combo.itemData(idx)
        if not user_key or user_key == "default":
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_default_cannot_delete"))
            return
        users = get_users()
        display = users.get(user_key, {}).get("display_name", user_key)
        reply = QMessageBox.question(self, tr("profile_confirm_title"), tr("profile_delete_confirm").format(name=display))
        if reply == QMessageBox.StandardButton.Yes:
            delete_user(user_key)
            self._refresh_active_profile()
            self._refresh_profile_list()
            self._log.append_log(tr("profile_deleted").format(name=display), "ok")

    def _on_create_profile(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Yeni Profil Oluştur")
        dialog.setMinimumWidth(420)
        form = QVBoxLayout(dialog)
        form.addWidget(QLabel("Profil Adı"))
        name_edit = QLineEdit()
        form.addWidget(name_edit)
        form.addWidget(QLabel("Açıklama"))
        desc_edit = QTextEdit()
        desc_edit.setMaximumHeight(76)
        form.addWidget(desc_edit)
        form.addWidget(QLabel("E-posta (opsiyonel)"))
        email_edit = QLineEdit()
        form.addWidget(email_edit)
        form.addWidget(QLabel("Telefon (opsiyonel)"))
        phone_edit = QLineEdit()
        form.addWidget(phone_edit)
        form.addWidget(QLabel("Renk"))
        color_row = self._make_safe_hbox(spacing=8)
        color_btn = QPushButton()
        color_btn.setFixedSize(40, 28)
        selected_color = ["#6366F1"]
        color_btn.setStyleSheet(f"background: {selected_color[0]}; border-radius: 4px; border: 2px solid {PALETTE['border']};")
        def pick_color():
            color = QColorDialog.getColor()
            if color.isValid():
                selected_color[0] = color.name()
                color_btn.setStyleSheet(f"background: {selected_color[0]}; border-radius: 4px; border: 2px solid {PALETTE['border']};")
        color_btn.clicked.connect(pick_color)
        color_row.addWidget(color_btn)
        color_row.addStretch()
        form.addLayout(color_row)
        pwd_enable = QCheckBox("İsteğe bağlı şifre belirle")
        pwd_edit = QLineEdit()
        pwd_edit.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_edit.setPlaceholderText("Şifre")
        pwd_edit.setEnabled(False)
        pwd_enable.toggled.connect(pwd_edit.setEnabled)
        form.addWidget(pwd_enable)
        form.addWidget(pwd_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        name = name_edit.text().strip()
        email = email_edit.text().strip()
        phone = phone_edit.text().strip()
        desc = desc_edit.toPlainText().strip() or f"{name}{tr('profile_work_area_suffix')}"
        if not name:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_enter_name"))
            return
        key = name.replace(" ", "_").lower()
        users = get_users()
        base_key = key
        counter = 1
        while key in users:
            key = f"{base_key}_{counter}"
            counter += 1
        create_user(
            key,
            name,
            desc,
            selected_color[0],
            contact_email=email,
            contact_phone=phone,
        )
        if pwd_enable.isChecked() and pwd_edit.text().strip():
            set_profile_password(key, pwd_edit.text().strip())
        set_active_user(key)
        self._refresh_active_profile()
        self._refresh_profile_list()
        self._log.append_log(tr("profile_created").format(name=name), "ok")

    def _on_edit_profile(self):
        idx = self._profile_list_combo.currentIndex()
        if idx < 0:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_select_first"))
            return
        user_key = self._profile_list_combo.itemData(idx)
        if not user_key:
            return
        users = get_users()
        user_data = users.get(user_key, {})
        display_name = user_data.get("display_name", user_key)
        description = user_data.get("description", "")
        current_color = user_data.get("color", "#6366F1")
        contact = user_data.get("contact", {}) if isinstance(user_data, dict) else {}
        current_email = str(contact.get("email", "") or "") if isinstance(contact, dict) else ""
        current_phone = str(contact.get("phone", "") or "") if isinstance(contact, dict) else ""

        dialog = QDialog(self)
        dialog.setWindowTitle(tr("profile_edit_title").format(name=display_name))
        dialog.setMinimumWidth(350)
        dialog.setStyleSheet(f"""
            QDialog {{ background: {PALETTE['bg_panel']}; }}
            QLabel {{ color: {PALETTE['text_primary']}; }}
            QLineEdit, QTextEdit {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_primary']};
                border: 1px solid {PALETTE['border']};
                border-radius: 6px;
                padding: 6px;
            }}
        """)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(tr("profile_edit_name")))
        name_edit = QLineEdit(display_name)
        layout.addWidget(name_edit)
        layout.addWidget(QLabel(tr("profile_edit_description")))
        desc_edit = QTextEdit(description)
        desc_edit.setMaximumHeight(80)
        layout.addWidget(desc_edit)
        layout.addWidget(QLabel("E-posta (opsiyonel)"))
        email_edit = QLineEdit(current_email)
        layout.addWidget(email_edit)
        layout.addWidget(QLabel("Telefon (opsiyonel)"))
        phone_edit = QLineEdit(current_phone)
        layout.addWidget(phone_edit)
        layout.addWidget(QLabel(tr("profile_edit_color")))
        color_row = QHBoxLayout()
        color_btn = QPushButton()
        color_btn.setFixedSize(40, 28)
        color_btn.setStyleSheet(f"background: {current_color}; border-radius: 4px; border: 2px solid {PALETTE['border']};")
        selected_color = [current_color]
        def pick_color():
            color = QColorDialog.getColor()
            if color.isValid():
                selected_color[0] = color.name()
                color_btn.setStyleSheet(f"background: {selected_color[0]}; border-radius: 4px; border: 2px solid {PALETTE['border']};")
        color_btn.clicked.connect(pick_color)
        color_row.addWidget(color_btn)
        color_row.addStretch()
        layout.addLayout(color_row)
        created = user_data.get("created_at", tr("profile_unknown"))
        layout.addWidget(QLabel(f"{tr('profile_created_at')}{created}"))
        defaults = get_profile_defaults(user_key)
        layout.addWidget(QLabel(tr("profile_default_input_folder")))
        in_default_edit = QLineEdit(defaults.get("default_input_folder", ""))
        layout.addWidget(in_default_edit)
        layout.addWidget(QLabel(tr("profile_default_output_folder")))
        out_default_edit = QLineEdit(defaults.get("default_output_folder", ""))
        layout.addWidget(out_default_edit)
        pwd_row = QHBoxLayout()
        btn_set_pwd = StyledButton(tr("profile_btn_set_password"), "info")
        btn_clear_pwd = StyledButton("Şifreyi Kaldır", "danger")
        pwd_row.addWidget(btn_set_pwd)
        pwd_row.addWidget(btn_clear_pwd)
        layout.addLayout(pwd_row)

        def set_pwd():
            pwd, ok = QInputDialog.getText(
                dialog,
                tr("profile_confirm_title"),
                "Yeni profil şifresi:",
                QLineEdit.EchoMode.Password,
                "",
            )
            if ok and pwd:
                set_profile_password(user_key, pwd)
                QMessageBox.information(dialog, tr("success_title"), tr("profile_password_updated"))

        def clear_pwd():
            if is_profile_password_enabled(user_key):
                cur, ok = QInputDialog.getText(
                    dialog,
                    tr("profile_confirm_title"),
                    "Mevcut şifreyi girin:",
                    QLineEdit.EchoMode.Password,
                    "",
                )
                if not ok:
                    return
                if not verify_profile_password(user_key, cur):
                    QMessageBox.warning(dialog, tr("profile_error_title"), tr("profile_password_wrong_current"))
                    return
            clear_profile_password(user_key)
            QMessageBox.information(dialog, tr("success_title"), tr("profile_password_removed"))

        btn_set_pwd.clicked.connect(set_pwd)
        btn_clear_pwd.clicked.connect(clear_pwd)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name = name_edit.text().strip()
            new_desc = desc_edit.toPlainText().strip()
            new_email = email_edit.text().strip()
            new_phone = phone_edit.text().strip()
            if new_name:
                update_user(
                    user_key,
                    display_name=new_name,
                    description=new_desc,
                    color=selected_color[0],
                    contact_email=new_email,
                    contact_phone=new_phone,
                )
                set_profile_defaults(
                    user_key,
                    default_input_folder=in_default_edit.text().strip(),
                    default_output_folder=out_default_edit.text().strip(),
                )
                self._refresh_active_profile()
                self._refresh_profile_list()
                self._log.append_log(tr("profile_updated").format(name=new_name), "ok")
            else:
                QMessageBox.warning(self, tr("profile_error_title"), tr("profile_name_empty"))

    def _export_single_profile(self):
        idx = self._profile_list_combo.currentIndex()
        if idx < 0:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_select_first"))
            return
        user_key = self._profile_list_combo.itemData(idx)
        users = get_users()
        if user_key not in users:
            return
        display_name = users[user_key].get("display_name", user_key)
        default_filename = f"{display_name}_profile.json"
        path, _ = QFileDialog.getSaveFileName(self, tr("settings_export_profile"), default_filename, "JSON (*.json)")
        if path:
            if export_profile(user_key, path):
                self._log.append_log(tr("profile_exported").format(name=display_name), "ok")
            else:
                self._log.append_log(tr("profile_export_failed"), "err")

    def _import_single_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("settings_import_profile"), "", "JSON (*.json)")
        if path:
            new_name = import_profile(path)
            if new_name:
                self._refresh_profile_list()
                self._log.append_log(tr("profile_imported").format(name=new_name), "ok")
            else:
                self._log.append_log(tr("profile_import_failed"), "err")

    # =========================================================
    # NOTLAR FONKSIYONLARI
    # =========================================================
    def _current_notebook_name(self) -> str:
        if hasattr(self, "_notebook_combo"):
            return str(self._notebook_combo.currentData() or "Genel")
        return "Genel"

    def _refresh_notebook_combo(self) -> None:
        if not hasattr(self, "_notebook_combo"):
            return
        current = self._current_notebook_name()
        books = get_note_notebooks()
        self._notebook_combo.blockSignals(True)
        self._notebook_combo.clear()
        for name in sorted(books.keys()):
            self._notebook_combo.addItem(name, name)
        idx = self._notebook_combo.findData(current)
        if idx < 0:
            idx = self._notebook_combo.findData("Genel")
        self._notebook_combo.setCurrentIndex(max(0, idx))
        self._notebook_combo.blockSignals(False)

    def _on_create_notebook(self):
        name, ok = QInputDialog.getText(self, tr("profile_confirm_title"), "Yeni not defteri adı:")
        if not ok:
            return
        if not create_note_notebook(name):
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_notebook_create_failed"))
            return
        self._refresh_notebook_combo()
        idx = self._notebook_combo.findData(name.strip())
        if idx >= 0:
            self._notebook_combo.setCurrentIndex(idx)
        self._refresh_notes()

    def _on_delete_notebook(self):
        nb = self._current_notebook_name()
        if nb == "Genel":
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_notebook_default_no_delete"))
            return
        if QMessageBox.question(
            self, tr("profile_confirm_title"), tr("profile_notebook_delete_confirm").format(name=nb)
        ) != QMessageBox.StandardButton.Yes:
            return
        if not delete_note_notebook(nb):
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_notebook_delete_failed"))
            return
        self._refresh_notebook_combo()
        self._refresh_notes()

    def _on_add_note(self):
        text = self._note_edit.text().strip()
        if not text:
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_note_empty"))
            return
        nb = self._current_notebook_name()
        if add_note_to_notebook(text, nb):
            self._note_edit.clear()
            self._refresh_notes()
            self._log.append_log(tr("profile_note_added"), "ok")

    def _refresh_notes(self):
        self._refresh_notebook_combo()
        self._notes_list.clear()
        nb = self._current_notebook_name()
        notes = get_notes_for_notebook(nb)
        q = self._notes_search_edit.text().strip().lower() if hasattr(self, "_notes_search_edit") else ""
        self._notes_index_map: list[int] = []
        for note in notes:
            text = note.get("text", "")
            date = note.get("date", "")
            display = f"[{date}] {text}" if date else text
            if q and q not in display.lower():
                continue
            self._notes_index_map.append(len(self._notes_index_map))
            self._notes_list.addItem(display)
        self._reflow_profile_layout()

    def _on_delete_note(self):
        idx = self._notes_list.currentRow()
        if idx < 0:
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_select_note_first"))
            return
        nb = self._current_notebook_name()
        if delete_note_from_notebook(idx, nb):
            self._refresh_notes()
            self._log.append_log(tr("profile_note_deleted"), "ok")

    # =========================================================
    # SENARYOLAR FONKSIYONLARI
    # =========================================================
    def _refresh_preset_tools(self) -> None:
        if not hasattr(self, "_preset_tool_combo"):
            return
        data = get_all_presets()
        current = str(self._preset_tool_combo.currentData() or "__all__")
        groups = self._build_preset_tool_groups(data if isinstance(data, dict) else {})
        self._preset_tool_groups = groups
        self._preset_tool_combo.blockSignals(True)
        self._preset_tool_combo.clear()
        self._preset_tool_combo.addItem("Tümü", "__all__")
        for canonical in sorted(groups.keys()):
            self._preset_tool_combo.addItem(self._display_tool_name(canonical), canonical)
        idx = self._preset_tool_combo.findData(current)
        self._preset_tool_combo.setCurrentIndex(max(0, idx))
        self._preset_tool_combo.blockSignals(False)

    def _refresh_presets_list(self) -> None:
        if not hasattr(self, "_preset_list"):
            return
        self._refresh_preset_tools()
        tool_filter = str(self._preset_tool_combo.currentData() or "__all__")
        self._preset_rows: list[tuple[str, str, dict]] = []
        self._preset_list.clear()
        groups = getattr(self, "_preset_tool_groups", {})
        for canonical, rows in sorted(groups.items()):
            if tool_filter != "__all__" and canonical != tool_filter:
                continue
            display_tool = self._display_tool_name(canonical)
            for _orig_tool, preset_name, params in rows:
                self._preset_rows.append((display_tool, preset_name, params if isinstance(params, dict) else {}))
                self._preset_list.addItem(f"{display_tool}  •  {preset_name}")
        if hasattr(self, "_preset_preview_lay"):
            self._clear_preset_preview_cards()
        self._reflow_profile_layout()

    def _normalize_tool_name(self, tool_name: str) -> str:
        raw = str(tool_name or "").strip().lower().replace("-", "_").replace(" ", "_")
        alias_map = {
            "hashfinder": "hash_finder",
            "hash_finder": "hash_finder",
            "analyzer": "analyzer",
            "ai_classificiton": "ai_classification",
            "ai_classification": "ai_classification",
            "image_quality_enhancer": "image_quality_enhancer",
            "resizer": "resizer",
            "renamer": "renamer",
            "editor": "editor",
            "stimuluseditor": "stimulus_editor",
            "stimulus_editor": "stimulus_editor",
        }
        return alias_map.get(raw, raw)

    def _display_tool_name(self, canonical_tool: str) -> str:
        names = {
            "hash_finder": "Hash Finder",
            "analyzer": "Analyzer",
            "ai_classification": "AI Classification",
            "image_quality_enhancer": "Image Quality Enhancer",
            "resizer": "Resizer",
            "renamer": "Renamer",
            "editor": "Editor",
            "stimulus_editor": "Stimulus Editor",
        }
        return names.get(canonical_tool, canonical_tool.replace("_", " ").title())

    def _build_preset_tool_groups(self, data: dict) -> dict[str, list[tuple[str, str, dict]]]:
        grouped: dict[str, list[tuple[str, str, dict]]] = {}
        seen: set[tuple[str, str]] = set()
        for tool_name, presets in (data or {}).items():
            if not isinstance(presets, dict):
                continue
            canonical = self._normalize_tool_name(str(tool_name))
            bucket = grouped.setdefault(canonical, [])
            for preset_name, params in sorted(presets.items()):
                key = (canonical, str(preset_name))
                if key in seen:
                    # Aynı preset adı farklı alias altında tekrar kaydedilmişse bir kez göster.
                    continue
                seen.add(key)
                bucket.append((str(tool_name), str(preset_name), params if isinstance(params, dict) else {}))
        return grouped

    def _on_preset_selected(self, idx: int) -> None:
        if not hasattr(self, "_preset_preview_lay"):
            return
        if idx < 0 or not hasattr(self, "_preset_rows") or idx >= len(self._preset_rows):
            self._clear_preset_preview_cards()
            return
        tool_name, preset_name, params = self._preset_rows[idx]
        self._render_preset_preview_cards(tool_name, preset_name, params if isinstance(params, dict) else {})

    def _clear_preset_preview_cards(self) -> None:
        if not hasattr(self, "_preset_preview_lay"):
            return
        while self._preset_preview_lay.count():
            it = self._preset_preview_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

    def _render_preset_preview_cards(self, tool_name: str, preset_name: str, params: dict) -> None:
        self._clear_preset_preview_cards()
        if not hasattr(self, "_preset_preview_lay"):
            return
        title = QLabel(f"Panel: {tool_name}  •  Önayar: {preset_name}")
        title.setStyleSheet(f"font-size:12px;font-weight:700;color:{PALETTE['text_primary']};")
        self._preset_preview_lay.addWidget(title)
        if not params:
            empty = QLabel("Bu önayarda parametre bulunamadı.")
            empty.setStyleSheet(f"font-size:11px;color:{PALETTE['text_secondary']};")
            self._preset_preview_lay.addWidget(empty)
            self._preset_preview_lay.addStretch()
            return
        max_items = 20
        for i, (k, v) in enumerate(params.items()):
            if i >= max_items:
                more = QLabel(f"... +{len(params) - max_items} alan daha")
                more.setStyleSheet(f"font-size:11px;color:{PALETTE['text_secondary']};")
                self._preset_preview_lay.addWidget(more)
                break
            card = QFrame()
            card.setStyleSheet(
                f"background:{PALETTE.get('bg_card', '#1f2937')};"
                f"border:1px solid {PALETTE.get('border', '#334155')};"
                "border-radius:8px;"
            )
            row = self._make_safe_hbox(card, spacing=10, margins=(10, 8, 10, 8))
            key_lbl = QLabel(str(k))
            key_lbl.setStyleSheet(f"font-size:11px;font-weight:700;color:{PALETTE['text_primary']};")
            if isinstance(v, (dict, list)):
                value_txt = json.dumps(v, ensure_ascii=False)
            else:
                value_txt = str(v)
            val_lbl = QLabel(value_txt)
            val_lbl.setWordWrap(True)
            val_lbl.setStyleSheet(f"font-size:11px;color:{PALETTE['text_secondary']};")
            row.addWidget(key_lbl, 1)
            row.addWidget(val_lbl, 2)
            self._preset_preview_lay.addWidget(card)
        self._preset_preview_lay.addStretch()

    def _export_presets_bundle(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Önayarları Dışa Aktar", "presets_bundle.json", "JSON (*.json)")
        if not path:
            return
        if export_all_presets(path):
            self._log.append_log("Önayarlar dışa aktarıldı.", "ok")
        else:
            self._log.append_log("Önayar dışa aktarma başarısız.", "err")

    def _import_presets_bundle(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Önayarları İçe Aktar", "", "JSON (*.json)")
        if not path:
            return
        if import_all_presets(path):
            self._refresh_presets_list()
            self._log.append_log("Önayarlar içe aktarıldı.", "ok")
        else:
            self._log.append_log("Önayar içe aktarma başarısız.", "err")

    def _refresh_scenarios_list(self):
        self._scenarios_list.clear()
        active_user = get_active_user()
        scenarios = list_scenarios(for_user=active_user)
        self._scenario_rows = list(scenarios)
        q = self._scenarios_search_edit.text().strip().lower() if hasattr(self, "_scenarios_search_edit") else ""
        for scenario in self._scenario_rows:
            name = scenario.get("name", tr("profile_unnamed"))
            step_count = scenario.get("step_count", 0)
            created = scenario.get("created_at", "")
            owner = scenario.get("owner_id", scenario.get("owner", ""))
            mine = "• Benim" if owner == active_user else "• Paylasilan"
            display = f"{name} ({step_count}{tr('profile_step_suffix')}) - {created} {mine}"
            if q and q not in display.lower():
                continue
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, scenario.get("scenario_id", ""))
            self._scenarios_list.addItem(item)
        self._on_scenario_selection_changed(self._scenarios_list.currentRow())
        self._refresh_presets_list()
        self._reflow_profile_layout()

    def _on_scenario_selection_changed(self, idx: int) -> None:
        if idx < 0 or idx >= self._scenarios_list.count():
            self._scenario_visibility_combo.setCurrentIndex(0)
            self._rebuild_sharing_profile_checklist([])
            self._on_sharing_visibility_changed(0)
            return
        item = self._scenarios_list.item(idx)
        scenario_id = item.data(Qt.ItemDataRole.UserRole)
        scenario = load_scenario("", for_user=get_active_user(), scenario_id=scenario_id)
        if not scenario:
            return
        vis = str(scenario.get("visibility", "private"))
        i = self._scenario_visibility_combo.findData(vis)
        self._scenario_visibility_combo.setCurrentIndex(i if i >= 0 else 0)
        shared_with = scenario.get("shared_with", [])
        self._rebuild_sharing_profile_checklist(shared_with if isinstance(shared_with, list) else [])
        self._on_sharing_visibility_changed(self._scenario_visibility_combo.currentIndex())

    def _apply_scenario_sharing(self) -> None:
        idx = self._scenarios_list.currentRow()
        if idx < 0:
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_select_scenario_first"))
            return
        item = self._scenarios_list.item(idx)
        scenario_id = item.data(Qt.ItemDataRole.UserRole)
        scenario = load_scenario("", for_user=get_active_user(), scenario_id=scenario_id)
        if not scenario:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_scenario_not_found"))
            return
        owner = str(scenario.get("owner_id", scenario.get("owner", "")))
        if owner and owner != get_active_user():
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_scenario_share_owner_only"))
            return
        vis = str(self._scenario_visibility_combo.currentData() or "private")
        shared_with: list[str] = []
        if vis == "shared":
            for i in range(self._scenario_shared_with_list.count()):
                it = self._scenario_shared_with_list.item(i)
                if it.checkState() == Qt.CheckState.Checked:
                    shared_with.append(str(it.data(Qt.ItemDataRole.UserRole)))
        ok = update_scenario_sharing(
            str(scenario.get("name", "")),
            requester=get_active_user(),
            scenario_id=scenario_id,
            visibility=vis,
            shared_with=shared_with,
        )
        if not ok:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_scenario_share_save_failed"))
            return
        self._refresh_scenarios_list()
        self._log.append_log("Senaryo paylaşım ayarı güncellendi.", "ok")

    def _export_single_scenario(self):
        idx = self._scenarios_list.currentRow()
        if idx < 0:
            QMessageBox.warning(self, tr("profile_error_title"), tr("profile_select_scenario_first"))
            return
        if idx >= self._scenarios_list.count():
            return
        item = self._scenarios_list.item(idx)
        scenario_id = item.data(Qt.ItemDataRole.UserRole)
        scenario = load_scenario("", for_user=get_active_user(), scenario_id=scenario_id)
        if not scenario:
            return
        name = scenario.get("name", "scenario")
        default_filename = f"{name.replace(' ', '_')}.json"
        path, _ = QFileDialog.getSaveFileName(self, tr("settings_export_scenario"), default_filename, "JSON (*.json)")
        if path:
            if export_scenario(name, path):
                self._log.append_log(tr("profile_scenario_exported").format(name=name), "ok")
            else:
                self._log.append_log(tr("profile_scenario_export_failed"), "err")

    def _import_single_scenario(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("settings_import_scenario"), "", "JSON (*.json)")
        if path:
            new_name = import_scenario(path)
            if new_name:
                self._refresh_scenarios_list()
                self._log.append_log(tr("profile_scenario_imported").format(name=new_name), "ok")
            else:
                self._log.append_log(tr("profile_scenario_import_failed"), "err")

    def _delete_single_scenario(self):
        idx = self._scenarios_list.currentRow()
        if idx < 0:
            QMessageBox.information(self, tr("profile_info_title"), tr("profile_select_scenario_first"))
            return
        if idx >= self._scenarios_list.count():
            return
        item = self._scenarios_list.item(idx)
        scenario_id = item.data(Qt.ItemDataRole.UserRole)
        scenario = load_scenario("", for_user=get_active_user(), scenario_id=scenario_id)
        if not scenario:
            return
        name = scenario.get("name", "")
        reply = QMessageBox.question(self, tr("profile_confirm_title"), tr("profile_scenario_delete_confirm").format(name=name))
        if reply == QMessageBox.StandardButton.Yes:
            ok = delete_scenario(name, requester=get_active_user(), scenario_id=scenario_id)
            if not ok:
                QMessageBox.warning(self, tr("profile_error_title"), tr("scenario_delete_no_permission"))
                return
            self._refresh_scenarios_list()
            self._log.append_log(tr("profile_scenario_deleted").format(name=name), "ok")

    def _refresh_labels(self):
        """Dil değişikliğinde etiketleri yenile"""
        # Başlık
        if hasattr(self, '_title_lbl'):
            self._title_lbl.setText(f"👤 {tr('menu_profile')}")
        
        # Sekme kontrolü
        if hasattr(self, '_profile_seg'):
            self._profile_seg.set_labels([
                tr("profile_tab_settings"),
                tr("profile_tab_notes"),
                tr("profile_tab_scenarios"),
            ])
        
        # Aktif profil etiketi
        if hasattr(self, '_active_profile_lbl'):
            self._refresh_active_profile()
        
        # Profil listesi (AKTIF suffix'i için)
        if hasattr(self, '_profile_list_combo'):
            self._refresh_profile_list()
        
        # Senaryo listesi (adim suffix'i için)
        if hasattr(self, '_scenarios_list'):
            self._refresh_scenarios_list()
        
        # Butonlar
        if hasattr(self, '_btn_activate_profile'):
            self._btn_activate_profile.setText(tr("settings_btn_activate"))
        if hasattr(self, '_btn_delete_profile'):
            self._btn_delete_profile.setText(tr("settings_btn_delete"))
        if hasattr(self, '_btn_edit_profile'):
            self._btn_edit_profile.setText(tr("settings_btn_edit"))
        if hasattr(self, '_btn_new_profile'):
            self._btn_new_profile.setText(tr("settings_new_profile"))
        if hasattr(self, '_btn_open_create_profile'):
            self._btn_open_create_profile.setText(tr("profile_btn_new"))
        if hasattr(self, "_new_profile_hdr_lbl"):
            self._new_profile_hdr_lbl.setText(tr("settings_new_profile"))
        if hasattr(self, "_profile_mgmt_hdr"):
            self._profile_mgmt_hdr.setText(tr("profile_mgmt_title"))
        if hasattr(self, "_profile_analytics_hdr"):
            self._profile_analytics_hdr.setText(tr("profile_analytics_title"))
        if hasattr(self, "_fav_hdr_lbl"):
            self._fav_hdr_lbl.setText(tr("profile_fav_tools_title"))
        if hasattr(self, "_hist_hdr_lbl"):
            self._hist_hdr_lbl.setText(tr("profile_history_title"))
        if hasattr(self, "_toolbar_hdr_lbl"):
            self._toolbar_hdr_lbl.setText(tr("profile_toolbar_title"))
        if hasattr(self, "_runs_trend_lbl"):
            self._runs_trend_lbl.setText(tr("profile_trend_runs"))
        if hasattr(self, "_proc_trend_lbl"):
            self._proc_trend_lbl.setText(tr("profile_trend_processed"))
        if hasattr(self, "_btn_profile_toolbar_save"):
            self._btn_profile_toolbar_save.setText(tr("profile_btn_save_settings"))
        if hasattr(self, "_btn_profile_export_selected"):
            self._btn_profile_export_selected.setText(tr("profile_btn_export_selected"))
        if hasattr(self, "_btn_profile_import_selected"):
            self._btn_profile_import_selected.setText(tr("profile_btn_import_selected"))
        if hasattr(self, "_quick_export_btn"):
            self._quick_export_btn.setText(tr("profile_btn_export_quick"))
        if hasattr(self, "_quick_import_btn"):
            self._quick_import_btn.setText(tr("profile_btn_import_quick"))
        if hasattr(self, "_btn_export_presets"):
            self._btn_export_presets.setText(tr("profile_btn_export_presets"))
        if hasattr(self, "_btn_import_presets"):
            self._btn_import_presets.setText(tr("profile_btn_import_presets"))
        if hasattr(self, "_scenario_share_apply_btn"):
            self._scenario_share_apply_btn.setText(tr("profile_share_apply_btn"))
        # Import/Export
        if hasattr(self, '_io_lbl'):
            self._io_lbl.setText(tr("settings_profile_io"))
        if hasattr(self, '_btn_export_prof'):
            self._btn_export_prof.setText(tr("settings_export_profile"))
        if hasattr(self, '_btn_import_prof'):
            self._btn_import_prof.setText(tr("settings_import_profile"))
        
        # Notlar sekmesi
        if hasattr(self, '_notes_search_edit'):
            self._notes_search_edit.setPlaceholderText(tr("profile_search_notes_placeholder"))
        if hasattr(self, '_add_note_lbl'):
            self._add_note_lbl.setText(tr("settings_note_add"))
        if hasattr(self, '_btn_add_note'):
            self._btn_add_note.setText(tr("settings_btn_add_note"))
        if hasattr(self, '_btn_del_note'):
            self._btn_del_note.setText(tr("settings_btn_del_note"))
        if hasattr(self, '_note_edit'):
            self._note_edit.setPlaceholderText(tr("settings_note_placeholder"))
        
        # Senaryolar sekmesi
        if hasattr(self, '_scenarios_search_edit'):
            self._scenarios_search_edit.setPlaceholderText(tr("profile_search_scenarios_placeholder"))
        if hasattr(self, '_btn_export_scen'):
            self._btn_export_scen.setText(tr("settings_export_scenario"))
        if hasattr(self, '_btn_import_scen'):
            self._btn_import_scen.setText(tr("settings_import_scenario"))
        if hasattr(self, '_btn_delete_scen'):
            self._btn_delete_scen.setText(tr("settings_delete_scenario"))
        
        # Input placeholder'ları
        if hasattr(self, '_new_profile_edit'):
            self._new_profile_edit.setPlaceholderText(tr("settings_profile_name"))
