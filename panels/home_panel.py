"""
YERB Suite - Home Panel (Ana Sayfa)
Düzeltmeler:
  - [MİMARİ] ScenarioUIBlock'a panels_ref eklendi (Veri Köprüsü)
  - [MİMARİ] _add_step metodu artık diğer panellerin get_params() metodunu çekip JSON'a gömüyor
"""
from PySide6.QtCore import Qt, QSize, Signal, QPropertyAnimation, QEasingCurve, QTimer, QPoint, QByteArray
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QComboBox,
    QGroupBox,
    QFileDialog,
    QMessageBox,
    QInputDialog,
    QMenu,
    QFrame,
    QScrollArea,
    QStackedWidget,
    QGraphicsOpacityEffect,
)

import sys
import csv
import logging
import time
from datetime import datetime
from pathlib import Path

_logger = logging.getLogger(__name__)

from utils.svg_icon import qicon_svg, render_svg_icon
from utils.ui_components import (
    PALETTE,
    BatchSingleMode,
    Divider,
    StyledButton,
    register_theme_refresh_callback,
)
from utils.translations import tr, register_language_change_callback
from application.services.preset_service import get_presets
from application.services.scenario_service import (
    delete_scenario as delete_saved_scenario,
    list_scenarios,
    load_scenario as load_saved_scenario,
    merge_analyzer_preset_params,
    save_scenario as save_new_scenario,
)
from application.services.profile_service import get_active_user, get_users, measure_input_bytes
from application.services.config_paths_service import get_logs_dir
from application.services.settings_service import get_settings
from infrastructure.events import AppEvent, event_bus
from panels.home_node_canvas import ScenarioNodeCanvas

# Senaryoda desteklenen araçlar (sol kütüphane + adım combo ile aynı sıra)
_HOME_LIBRARY_ROWS: tuple[tuple[str, str, str], ...] = (
    ("resizer", "resizer", "home_lib_desc_resizer"),
    ("renamer", "renamer", "home_lib_desc_renamer"),
    ("analyzer", "microscope", "home_lib_desc_analyzer"),
    ("editor", "editor", "home_lib_desc_editor"),
    ("ai_classification", "ai-classification", "home_lib_desc_ai_classification"),
    ("image_quality_enhancer", "image-enhancer", "home_lib_desc_iqe"),
)

_TOOL_TITLE_KEY: dict[str, str] = {
    "resizer": "menu_resizer",
    "renamer": "menu_renamer",
    "analyzer": "menu_analyzer",
    "editor": "menu_editor",
    "ai_classification": "menu_ai_classification",
    "image_quality_enhancer": "menu_image_quality_enhancer",
}

class HomeToolCard(QFrame):
    """Sol araç kütüphanesi: tıklanınca senaryo bloğunda ilgili aracı seçer."""

    def __init__(self, tech_id: str, icon_stem: str, on_pick, parent=None):
        super().__init__(parent)
        self._tech_id = tech_id
        self._icon_stem = icon_stem
        self._on_pick = on_pick
        self.setObjectName("homeToolCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)
        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(40, 40)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._icon_lbl, 0)
        txt = QVBoxLayout()
        txt.setSpacing(2)
        self._title_lbl = QLabel()
        self._title_lbl.setWordWrap(True)
        self._desc_lbl = QLabel()
        self._desc_lbl.setWordWrap(True)
        txt.addWidget(self._title_lbl)
        txt.addWidget(self._desc_lbl)
        lay.addLayout(txt, 1)
        self.apply_texts()
        self.apply_chrome()

    def apply_texts(self) -> None:
        tkey = _TOOL_TITLE_KEY.get(self._tech_id, self._tech_id)
        self._title_lbl.setText(tr(tkey))
        desc_key = next((d for tid, _ic, d in _HOME_LIBRARY_ROWS if tid == self._tech_id), "")
        self._desc_lbl.setText(tr(desc_key) if desc_key else "")
        self._icon_lbl.setPixmap(
            render_svg_icon(
                self._icon_stem,
                PALETTE.get("accent_blue", "#3b82f6"),
                30,
                catalog="nav",
            )
        )

    def apply_chrome(self) -> None:
        ac = PALETTE.get("accent_blue", "#3b82f6")
        bg = PALETTE.get("bg_card", "#1a1e2f")
        br = PALETTE.get("border", "#334155")
        glass_1 = PALETTE.get("glass_surface_1", PALETTE.get("bg_panel", "#111827"))
        glass_2 = PALETTE.get("glass_surface_2", PALETTE.get("bg_card", "#1f2937"))
        self.setStyleSheet(
            f"QFrame#homeToolCard {{"
            f"  background-color: {bg};"
            f"  border: 1px solid {br};"
            f"  border-radius: 12px;"
            f"}}"
            f"QFrame#homeToolCard:hover {{"
            f"  background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {glass_1}, stop:1 {glass_2});"
            f"  border: 1.5px solid {ac};"
            f"}}"
        )
        self._title_lbl.setStyleSheet(
            f"font-size:14px;font-weight:700;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;"
        )
        self._desc_lbl.setStyleSheet(
            f"font-size:11px;color:{PALETTE['text_secondary']};"
            "background:transparent;border:none;"
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._on_pick:
            self._on_pick(self._tech_id)
        super().mouseReleaseEvent(event)

class _SparklineWidget(QWidget):
    """Scientific sparkline for home stat cards: Bezier smooth curve, gradient fill, grid, glow dot."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: list[float] = []
        self.setMinimumHeight(40)
        self.setMaximumHeight(40)

    def set_values(self, values: list[float]) -> None:
        self._values = [float(v) for v in (values or [])][-24:]
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect().adjusted(2, 4, -2, -4)
        if r.width() < 4 or r.height() < 4:
            p.end()
            return

        accent = QColor(PALETTE.get("accent_blue", "#3b82f6"))
        border_col = QColor(PALETTE.get("border", "#334155"))
        bg_col = QColor(PALETTE.get("bg_card", "#171726"))
        bg_col.setAlpha(100)
        p.setPen(QPen(border_col, 1.0))
        p.setBrush(QBrush(bg_col))
        p.drawRoundedRect(r, 4, 4)

        grid_col = QColor(PALETTE.get("text_secondary", "#94a3b8"))
        grid_col.setAlpha(24)
        p.setPen(QPen(grid_col, 1.0))
        for frac in (0.33, 0.66):
            gy = int(r.top() + frac * r.height())
            p.drawLine(r.left() + 3, gy, r.right() - 3, gy)

        if len(self._values) < 2:
            p.end()
            return

        min_v = min(self._values)
        max_v = max(self._values)
        spread = max(1e-9, max_v - min_v)
        w_usable = float(r.width() - 4)
        h_usable = float(r.height() - 4)
        n = len(self._values)

        def _pt(i: int, val: float):
            x = r.left() + 2.0 + (float(i) / float(n - 1)) * w_usable
            norm = (val - min_v) / spread
            y = r.bottom() - 2.0 - norm * h_usable
            return x, y

        pts = [_pt(i, v) for i, v in enumerate(self._values)]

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
        fill_top.setAlpha(80)
        fill_bot = QColor(accent)
        fill_bot.setAlpha(6)
        grad.setColorAt(0.0, fill_top)
        grad.setColorAt(1.0, fill_bot)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPath(fill_path)

        line_col = QColor(accent)
        line_col.setAlpha(220)
        pen = QPen(line_col, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(curve)

        lx, ly = pts[-1]
        glow = QColor(accent)
        glow.setAlpha(35)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(int(lx - 5), int(ly - 5), 10, 10)
        p.setBrush(QBrush(QColor(accent)))
        p.drawEllipse(int(lx - 3), int(ly - 3), 6, 6)
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawEllipse(int(lx - 1), int(ly - 1), 2, 2)
        p.end()

class HomeStatCard(QFrame):
    """Compact metric card for home analytics strip with accent side-bar, delta badge, sparkline."""

    _CARD_ACCENTS = ["#3b82f6", "#06b6d4", "#22c55e", "#8b5cf6", "#f97316"]
    _card_counter = 0

    def __init__(self, title: str, value: str = "—", parent=None):
        super().__init__(parent)
        self.setObjectName("homeStatCard")
        self._accent_color = self._CARD_ACCENTS[HomeStatCard._card_counter % len(self._CARD_ACCENTS)]
        HomeStatCard._card_counter += 1

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(3)

        top_row = QHBoxLayout()
        top_row.setSpacing(4)
        self._title = QLabel(title)
        self._title.setWordWrap(True)
        self._delta = QLabel()
        self._delta.setVisible(False)
        top_row.addWidget(self._title, 1)
        top_row.addWidget(self._delta, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._value = QLabel(value)
        self._value.setWordWrap(True)
        self._spark = _SparklineWidget()
        lay.addLayout(top_row)
        lay.addWidget(self._value)
        lay.addWidget(self._spark)
        self.apply_chrome()

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def set_value(self, value: str) -> None:
        self._value.setText(str(value or "—"))

    def set_series(self, values: list[float]) -> None:
        self._spark.set_values(values)
        if len(values) >= 2:
            prev, last = values[-2], values[-1]
            if prev != 0:
                pct = ((last - prev) / abs(prev)) * 100.0
                sign = "▲" if pct >= 0 else "▼"
                color = PALETTE.get("success", "#22c55e") if pct >= 0 else PALETTE.get("error", "#ef4444")
                self._delta.setText(f"{sign}{abs(pct):.0f}%")
                self._delta.setStyleSheet(
                    f"color:{color};font-size:9px;font-weight:700;"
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
        bar_w = 3
        bar_h = self.height() - 16
        bar_x = 4
        bar_y = 8
        grad = QLinearGradient(bar_x, bar_y, bar_x, bar_y + bar_h)
        grad.setColorAt(0.0, accent)
        fade = QColor(accent)
        fade.setAlpha(40)
        grad.setColorAt(1.0, fade)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, 2, 2)
        p.end()

    def apply_chrome(self) -> None:
        self.setStyleSheet(
            f"QFrame#homeStatCard {{"
            f" background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f"   stop:0 {PALETTE.get('glass_surface_1', PALETTE.get('bg_panel', '#111827'))},"
            f"   stop:1 {PALETTE.get('glass_surface_2', PALETTE.get('bg_card', '#1f2937'))});"
            f" border: 1px solid {PALETTE.get('glass_border_soft', PALETTE.get('border', '#334155'))};"
            f" border-radius: 12px;"
            f"}}"
        )
        self._title.setStyleSheet(
            f"color:{PALETTE.get('text_secondary', '#94a3b8')};font-size:10px;font-weight:700;"
            "background:transparent;border:none;"
        )
        self._value.setStyleSheet(
            f"color:{PALETTE.get('text_primary', '#e2e8f0')};font-size:14px;font-weight:800;"
            "background:transparent;border:none;"
        )

class ScenarioUIBlock(QGroupBox):
    """Senaryo oluşturma ve yönetim bloğu"""
    run_scenario = Signal(list, str, str)  # steps_list, in_dir, out_root

    def __init__(self, panels_ref=None, parent=None):
        super().__init__(tr("scenario_motor_title"), parent)
        self._panels_ref = panels_ref  # [MİMARİ] Diğer panellere erişim köprüsü
        self._syncing_views = False
        self._in_dir = ""
        self._out_dir = ""
        
        self._apply_scenario_groupbox_style()
        register_theme_refresh_callback(self._apply_scenario_groupbox_style)

        lay = QVBoxLayout(self)
        lay.setSpacing(20)
        lay.setContentsMargins(12, 12, 12, 12)

        self._flow_section_lbl = QLabel(tr("home_workflow_section_title"))
        self._flow_section_lbl.setStyleSheet(
            f"font-size:13px;font-weight:700;color:{PALETTE['text_secondary']};"
            "background:transparent;border:none;margin-top:4px;"
        )
        lay.addWidget(self._flow_section_lbl)

        # Üstte araç/preset/adım ekle satırı kaldırıldı; adım ekleme sol kartlardan.

        self._steps_empty_hint = QLabel(tr("home_scenario_steps_empty"))
        self._steps_empty_hint.setWordWrap(True)
        self._steps_empty_hint.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;"
        )
        lay.addWidget(self._steps_empty_hint)

        self._view_lbl = QLabel(tr("home_view_nodes_only"))
        self._view_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;"
        )
        self._view_lbl.setVisible(False)
        lay.addWidget(self._view_lbl)

        # Steps list
        self._steps_list = QListWidget()
        self._steps_list.setMinimumHeight(140)
        self._steps_list.setAlternatingRowColors(True)
        self._steps_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._steps_list.customContextMenuRequested.connect(self._open_step_context_menu)
        self._style_steps_list()
        self._node_canvas = ScenarioNodeCanvas()
        self._node_canvas.stepsChanged.connect(self._on_node_canvas_steps_changed)
        self._node_canvas.selectionChanged.connect(self._on_node_canvas_selection_changed)
        self._node_canvas.inputBoxClicked.connect(self._pick_input_dir)
        self._node_canvas.outputBoxClicked.connect(self._pick_output_dir)

        self._steps_stack = QStackedWidget()
        self._steps_stack.addWidget(self._node_canvas)
        lay.addWidget(self._steps_stack)
        self._set_view_mode("nodes")

        self._workflow_hint_lbl = QLabel(tr("home_workflow_drag_hint"))
        self._workflow_hint_lbl.setWordWrap(True)
        self._workflow_hint_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;"
            "background:transparent;border:none;padding:0 0 6px 0;"
        )
        lay.addWidget(self._workflow_hint_lbl)

        # Scenario management
        scenario_manage_lay = QHBoxLayout()
        self._scenario_combo = QComboBox()
        self._scenario_combo.setMinimumWidth(200)
        self._refresh_scenario_list()

        self._save_scenario_btn = StyledButton(tr("scenario_save"), "ghost")
        self._save_scenario_btn.clicked.connect(self._on_save_scenario)
        self._load_scenario_btn = StyledButton(tr("scenario_load"), "ghost")
        self._load_scenario_btn.clicked.connect(self._on_load_scenario)
        self._del_scenario_btn = StyledButton(tr("scenario_delete"), "danger")
        self._del_scenario_btn.clicked.connect(self._on_delete_scenario)
        self._sync_scenario_mgmt_icons()
        register_theme_refresh_callback(self._sync_scenario_mgmt_icons)

        self._scenario_lbl = QLabel(tr("scenario_label"))
        scenario_manage_lay.addWidget(self._scenario_lbl)
        scenario_manage_lay.addWidget(self._scenario_combo, 1)
        lay.addLayout(scenario_manage_lay)

        self._rem_btn = StyledButton(tr("scenario_remove_step"), "ghost")
        self._rem_btn.clicked.connect(self._remove_selected)
        self._rem_btn.setEnabled(False)  # Başlangıçta devre dışı
        self._rem_preset_btn = StyledButton(tr("scenario_remove_preset"), "ghost")
        self._rem_preset_btn.clicked.connect(self._remove_step_preset)
        self._rem_preset_btn.setEnabled(False)
        self._move_up_btn = StyledButton(tr("scenario_move_up"), "ghost")
        self._move_up_btn.clicked.connect(lambda: self._move_selected_step(-1))
        self._move_up_btn.setEnabled(False)
        self._move_down_btn = StyledButton(tr("scenario_move_down"), "ghost")
        self._move_down_btn.clicked.connect(lambda: self._move_selected_step(1))
        self._move_down_btn.setEnabled(False)

        self._clear_btn = StyledButton(tr("scenario_clear"), "danger")
        self._run_btn = StyledButton(tr("scenario_run"), "primary")
        self._clear_btn.clicked.connect(self._clear_all_steps)
        self._run_btn.clicked.connect(self._emit_run)
        self._run_btn.setMinimumWidth(160)

        self._steps_list.itemSelectionChanged.connect(
            self._on_step_selection_changed
        )

        edit_row = QHBoxLayout()
        edit_row.setSpacing(8)
        edit_row.addWidget(self._move_up_btn)
        edit_row.addWidget(self._move_down_btn)
        edit_row.addWidget(self._rem_btn)
        edit_row.addWidget(self._rem_preset_btn)
        edit_row.addStretch()
        edit_row.addWidget(self._clear_btn)
        lay.addLayout(edit_row)

        run_row = QHBoxLayout()
        run_row.setSpacing(8)
        run_row.addWidget(self._save_scenario_btn)
        run_row.addWidget(self._load_scenario_btn)
        run_row.addWidget(self._del_scenario_btn)
        run_row.addStretch()
        run_row.addWidget(self._run_btn)
        lay.addLayout(run_row)

        self._refresh_presets()
        self._sync_steps_empty_hint()
        self._sync_canvas_from_list()
        self._node_canvas.set_io_paths(self._in_dir, self._out_dir)
        
        # Dil değişikliğine kaydol
        register_language_change_callback(self.refresh_labels)

    def _apply_scenario_groupbox_style(self) -> None:
        # Başlık turuncu; gövde text_primary. QGroupBox'a tek renk vermek QLabel'ı
        # turuncu yapıp QComboBox (global stil) ile uyumsuz gösteriyordu.
        self.setStyleSheet(
            f"""
            QGroupBox {{
                color: {PALETTE['text_primary']};
                font-weight: bold;
                border: 1px solid {PALETTE.get('glass_border_soft', PALETTE['border'])};
                border-radius: 12px;
                margin-top: 50px;
                padding-top: 12px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {PALETTE.get('glass_surface_1', PALETTE['bg_panel'])},
                    stop:1 {PALETTE.get('glass_surface_2', PALETTE['bg_card'])});
            }}
            QGroupBox::title {{
                subcontrol-origin: padding;
                subcontrol-position: top left;
                margin-top: -28px;
                margin-left: 8px;
                padding: 2px 6px;
                background: {PALETTE.get('glass_surface_2', PALETTE['bg_panel'])};
                color: {PALETTE['accent_orange']};
            }}
        """
        )
        if hasattr(self, "_steps_empty_hint"):
            self._steps_empty_hint.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:12px;"
            )
        if hasattr(self, "_flow_section_lbl"):
            self._flow_section_lbl.setStyleSheet(
                f"font-size:13px;font-weight:700;color:{PALETTE['text_secondary']};"
                "background:transparent;border:none;margin-top:4px;"
            )
        if hasattr(self, "_workflow_hint_lbl"):
            self._workflow_hint_lbl.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;"
                "background:transparent;border:none;padding:0 0 6px 0;"
            )
        if hasattr(self, "_view_lbl"):
            self._view_lbl.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;"
            )
        if hasattr(self, "_steps_list"):
            self._style_steps_list()
        if hasattr(self, "_node_canvas"):
            self._node_canvas.apply_theme()

    def _style_steps_list(self) -> None:
        if not hasattr(self, "_steps_list"):
            return
        bg = PALETTE.get("bg_deep", "#11121a")
        alt_bg = PALETTE.get("bg_card2", "#1e293b")
        br = PALETTE.get("border", "#334155")
        hi = PALETTE.get("accent_blue", "#3b82f6")
        self._steps_list.setStyleSheet(
            f"QListWidget {{"
            f"  background-color: {bg};"
            f"  border: 1px solid {br};"
            f"  border-radius: 10px;"
            f"  padding: 6px;"
            f"  outline: none;"
            f"}}"
            f"QListWidget::item {{"
            f"  background-color: {PALETTE.get('bg_card', '#1a1e2f')};"
            f"  border: 1px solid {br};"
            f"  border-radius: 8px;"
            f"  padding: 8px 10px;"
            f"  margin: 4px 2px;"
            f"}}"
            f"QListWidget::item:alternate {{ background-color: {alt_bg}; }}"
            f"QListWidget::item:hover {{"
            f"  background-color: {PALETTE.get('glass_surface_2', '#1e293b')};"
            f"  border: 1px solid {hi};"
            f"}}"
            f"QListWidget::item:selected {{"
            f"  border: 1.5px solid {hi};"
            f"  background-color: {PALETTE.get('glass_surface_2', '#1e293b')};"
            f"}}"
        )

    def select_tool_by_id(self, tech_id: str) -> None:
        """Legacy no-op (üst araç combobox kaldırıldı)."""
        _ = tech_id

    def add_step_from_current_selection(self) -> None:
        """Legacy no-op (kart tıklaması `add_step_from_tool` kullanır)."""
        return

    def add_step_from_tool(self, tech_id: str) -> None:
        """Sol karttan gelen teknik araç ID'si ile preset popup + adım ekle."""
        tool_key = str(tech_id or "").strip()
        if not tool_key:
            return
        try:
            presets = get_presets(tool_key) if tool_key else {}
        except Exception:
            presets = {}
        menu = QMenu(self)
        glass_1 = PALETTE.get("glass_surface_1", PALETTE.get("bg_panel", "#111827"))
        glass_2 = PALETTE.get("glass_surface_2", PALETTE.get("bg_card", "#1f2937"))
        border = PALETTE.get("glass_border_soft", PALETTE.get("border", "#334155"))
        text = PALETTE.get("text_primary", "#e5e7eb")
        muted = PALETTE.get("text_secondary", "#94a3b8")
        accent = PALETTE.get("accent_blue", "#3b82f6")
        menu.setStyleSheet(f"""
            QMenu {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {glass_1}, stop:1 {glass_2});
                border: 1.5px solid {border};
                border-radius: 10px;
                padding: 6px;
                color: {text};
                font-size: 13px;
            }}
            QMenu::separator {{
                height: 1px;
                background: {border};
                margin: 6px 8px;
            }}
            QMenu::item {{
                padding: 8px 16px;
                border-radius: 6px;
                background: transparent;
                color: {text};
            }}
            QMenu::item:selected {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {accent}, stop:1 #60a5fa);
                color: #FFFFFF;
            }}
            QMenu::item:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {accent}, stop:1 #60a5fa);
                color: #FFFFFF;
            }}
        """)
        current_act = menu.addAction(tr("scenario_preset_current"))
        current_act.setData("")
        if presets:
            menu.addSeparator()
            for name in presets.keys():
                a = menu.addAction(name)
                a.setData(name)
        picked = menu.exec(QCursor.pos())
        if picked is None:
            return
        picked_preset = str(picked.data() or "")
        self._add_step(tool_key=tool_key, preset_name=picked_preset)

    def _sync_steps_empty_hint(self) -> None:
        if not hasattr(self, "_steps_empty_hint"):
            return
        has_rows = self._steps_list.count() > 0
        self._steps_empty_hint.setVisible(not has_rows)
        if hasattr(self, "_node_canvas") and self._node_canvas._hint is not None:
            self._node_canvas._hint.setVisible(not has_rows)

    def _set_view_mode(self, mode: str) -> None:
        """Eski liste görünümü kaldırıldı; daima node editörü."""
        _ = mode
        self._steps_stack.setCurrentIndex(0)

    def _collect_steps_from_list(self) -> list[dict]:
        out: list[dict] = []
        for i in range(self._steps_list.count()):
            data = self._steps_list.item(i).data(Qt.ItemDataRole.UserRole)
            if data:
                out.append(data)
        return out

    def _pick_input_dir(self) -> None:
        start = self._in_dir or self._out_dir
        d = QFileDialog.getExistingDirectory(self, tr("input_folder"), start)
        if d:
            self._in_dir = d
            self._node_canvas.set_io_paths(self._in_dir, self._out_dir)

    def _pick_output_dir(self) -> None:
        start = self._out_dir or self._in_dir
        d = QFileDialog.getExistingDirectory(self, tr("output_folder"), start)
        if d:
            self._out_dir = d
            self._node_canvas.set_io_paths(self._in_dir, self._out_dir)

    def _apply_steps_to_list(self, steps: list[dict]) -> None:
        self._steps_list.clear()
        for i, step in enumerate(steps or []):
            tool_key = step.get("tool", "")
            preset = step.get("preset", "")
            tool_label = self._get_tool_display_name(tool_key)
            display = f"{i + 1}. {tool_label}  [{self._preset_display_text(preset)}]"
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, step)
            self._steps_list.addItem(item)
        self._redraw_list_items()

    def _sync_canvas_from_list(self) -> None:
        if not hasattr(self, "_node_canvas"):
            return
        self._syncing_views = True
        self._node_canvas.set_steps(self._collect_steps_from_list())
        self._syncing_views = False

    def _on_node_canvas_steps_changed(self, steps: list) -> None:
        if self._syncing_views:
            return
        self._syncing_views = True
        self._apply_steps_to_list(list(steps or []))
        self._syncing_views = False
        self._update_step_action_states()
        self._sync_steps_empty_hint()

    def _on_node_canvas_selection_changed(self, row: int) -> None:
        if row < 0:
            self._steps_list.clearSelection()
            self._update_step_action_states()
            return
        if row < self._steps_list.count():
            self._steps_list.blockSignals(True)
            self._steps_list.setCurrentRow(row)
            self._steps_list.blockSignals(False)
            self._update_step_action_states()

    def _sync_scenario_mgmt_icons(self) -> None:
        self._save_scenario_btn.setIcon(qicon_svg("save", PALETTE["text_secondary"], 18))
        self._save_scenario_btn.setIconSize(QSize(18, 18))
        self._load_scenario_btn.setIcon(qicon_svg("folder-open", PALETTE["text_secondary"], 18))
        self._load_scenario_btn.setIconSize(QSize(18, 18))
        self._del_scenario_btn.setIcon(qicon_svg("trash-2", "#FFFFFF", 18))
        self._del_scenario_btn.setIconSize(QSize(18, 18))

    def _refresh_scenario_list(self):
        """Kayıtlı senaryoları combobox'a yükler."""
        current = self._scenario_combo.currentText()
        self._scenario_combo.blockSignals(True)
        self._scenario_combo.clear()
        self._scenario_combo.addItem(tr("scenario_saved_list"))

        scenarios = list_scenarios(for_user=get_active_user())
        for s in scenarios:
            name = s.get("name", tr("unknown"))
            count = s.get("step_count", 0)
            step_text = tr("step_count_suffix").format(count=count)
            self._scenario_combo.addItem(f"{name} ({step_text})", s.get("scenario_id", ""))

        idx = self._scenario_combo.findText(current)
        if idx >= 0:
            self._scenario_combo.setCurrentIndex(idx)
        self._scenario_combo.blockSignals(False)

    def _on_save_scenario(self):
        """Mevcut senaryoyu kaydeder."""
        if self._steps_list.count() == 0:
            QMessageBox.warning(self, tr("error_title"), tr("scenario_no_steps"))
            return

        steps = []
        for i in range(self._steps_list.count()):
            data = self._steps_list.item(i).data(Qt.ItemDataRole.UserRole)
            if data:
                steps.append(data)

        in_dir = self._in_dir.strip()
        out_dir = self._out_dir.strip()

        name, ok = QInputDialog.getText(self, tr("scenario_save_dialog_title"), tr("scenario_name_label"), text=tr("scenario_new_name"))
        if not ok or not name.strip():
            return

        if save_new_scenario(name.strip(), steps, in_dir, out_dir):
            self._refresh_scenario_list()
            QMessageBox.information(self, tr("success_title"), tr("scenario_saved_message").format(name=name))
        else:
            QMessageBox.warning(self, tr("error"), tr("scenario_save_error"))

    def _on_load_scenario(self):
        """Seçili senaryoyu yükler."""
        idx = self._scenario_combo.currentIndex()
        if idx <= 0:
            QMessageBox.information(self, tr("info_title"), tr("scenario_select_prompt"))
            return

        scenario_id = self._scenario_combo.currentData()
        text = self._scenario_combo.currentText()
        name = text.split(" (")[0]
        scenario = load_saved_scenario(name, for_user=get_active_user(), scenario_id=scenario_id)
        if not scenario:
            QMessageBox.warning(self, tr("error"), tr("scenario_load_error"))
            return

        self._steps_list.clear()

        self._in_dir = str(scenario.get("in_dir") or "")
        self._out_dir = str(scenario.get("out_dir") or "")
        self._node_canvas.set_io_paths(self._in_dir, self._out_dir)

        for step in scenario.get("steps", []):
            tool_key = step.get("tool", "")
            preset = step.get("preset", "")
            tool_label = self._get_tool_display_name(tool_key)
            display = f"{self._steps_list.count() + 1}. {tool_label}  [{self._preset_display_text(preset)}]"
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, step)
            self._steps_list.addItem(item)
        self._sync_canvas_from_list()
        self._update_step_action_states()
        self._sync_steps_empty_hint()

    def _on_delete_scenario(self):
        """Seçili senaryoyu siler."""
        idx = self._scenario_combo.currentIndex()
        if idx <= 0:
            return

        text = self._scenario_combo.currentText()
        name = text.split(" (")[0]
        scenario_id = self._scenario_combo.currentData()

        reply = QMessageBox.question(self, tr("confirm_title"), tr("scenario_delete_confirm").format(name=name))
        if reply == QMessageBox.StandardButton.Yes:
            ok = delete_saved_scenario(name, requester=get_active_user(), scenario_id=scenario_id)
            if not ok:
                QMessageBox.warning(self, tr("error_title"), tr("scenario_delete_no_permission"))
                return
            self._refresh_scenario_list()
            QMessageBox.information(self, tr("success_title"), tr("scenario_deleted"))

    def _refresh_presets(self):
        """Node-only akışta preset seçimi adım ekleme anında yapılır."""
        return

    def _add_step(self, tool_key: str | None = None, preset_name: str | None = None):
        try:
            tool_key = str(tool_key or "").strip()
            if not tool_key:
                return
            tool_label = self._get_tool_display_name(tool_key)

            # ai_classification must be terminal step in scenario chain.
            steps_data = []
            for i in range(self._steps_list.count()):
                d = self._steps_list.item(i).data(Qt.ItemDataRole.UserRole) or {}
                steps_data.append(d)
            if any(str(d.get("tool", "")).strip() == "ai_classification" for d in steps_data):
                QMessageBox.warning(
                    self,
                    tr("warning_title"),
                    "AI Classification adımından sonra yeni adım eklenemez.",
                )
                return
            count = self._steps_list.count() + 1
            
            try:
                presets = get_presets(tool_key) if tool_key else {}
            except Exception:
                presets = {}
            preset_name = str(preset_name or "").strip()

            # [MİMARİ] Preset varsa parametreleri al; "current" seçiliyse
            # boş bırak — gerçek değerler senaryo çalıştırma anında
            # (_on_run_scenario) ilgili panelden get_params() ile alınır.
            step_params = {}
            if not self._is_current_preset(preset_name):
                if preset_name in presets:
                    step_params = presets[preset_name]

            if tool_key == "analyzer" and step_params:
                try:
                    step_params = merge_analyzer_preset_params(step_params)
                except Exception as e:
                    _logger.warning("Analyzer preset merge failed: %s", e)

            stored_preset = "" if self._is_current_preset(preset_name) else preset_name
            display = f"{count}. {tool_label}  [{self._preset_display_text(stored_preset)}]"
            item = QListWidgetItem(display)
            
            # [MİMARİ] Dolu parametreleri JSON objesine göm!
            item.setData(Qt.ItemDataRole.UserRole, {
                "tool": tool_key,
                "preset": stored_preset,
                "params": step_params  
            })
            self._steps_list.addItem(item)
            self._redraw_list_items()
            self._sync_steps_empty_hint()
            self._sync_canvas_from_list()
        except Exception as e:
            import traceback
            QMessageBox.critical(self, tr("error_title"), f"Adım eklenirken hata: {e}")
            print(f"[CRITICAL] _add_step error: {e}\n{traceback.format_exc()}")

    def _remove_selected(self):
        """Seçili adımı listeden siler ve numaraları yeniden düzenler"""
        current_row = self._steps_list.currentRow()
        if current_row >= 0:
            self._steps_list.takeItem(current_row)
            self._redraw_list_items()  # Numaraları güncelle
            self._sync_canvas_from_list()
            self._update_step_action_states()
            self._sync_steps_empty_hint()
        else:
            QMessageBox.information(self, tr("info_title"), tr("profile_select_scenario_first"))

    def _remove_step_preset(self):
        """Seçili adımın preset atamasını kaldır (params korunur)."""
        current_row = self._steps_list.currentRow()
        if current_row < 0:
            QMessageBox.information(self, tr("info_title"), tr("profile_select_scenario_first"))
            return
        item = self._steps_list.item(current_row)
        data = item.data(Qt.ItemDataRole.UserRole) or {}
        if not data:
            return
        data["preset"] = ""
        item.setData(Qt.ItemDataRole.UserRole, data)
        self._redraw_list_items()
        self._sync_canvas_from_list()
        self._update_step_action_states()

    def _move_selected_step(self, offset: int):
        """Seçili adımı yukarı/aşağı taşır ve numaraları günceller."""
        current_row = self._steps_list.currentRow()
        if current_row < 0:
            QMessageBox.information(self, tr("info_title"), tr("profile_select_scenario_first"))
            return
        target_row = current_row + offset
        if target_row < 0 or target_row >= self._steps_list.count():
            return
        item = self._steps_list.takeItem(current_row)
        self._steps_list.insertItem(target_row, item)
        self._steps_list.setCurrentRow(target_row)
        self._redraw_list_items()
        self._sync_canvas_from_list()
        self._update_step_action_states()

    def _open_step_context_menu(self, pos):
        """Adım listesi için sağ tık menüsü."""
        item = self._steps_list.itemAt(pos)
        if item is None:
            return
        row = self._steps_list.row(item)
        self._steps_list.setCurrentRow(row)
        self._update_step_action_states()

        menu = QMenu(self)
        act_remove = menu.addAction(tr("scenario_remove_step"))
        act_remove_preset = menu.addAction(tr("scenario_remove_preset"))
        menu.addSeparator()
        act_up = menu.addAction(tr("scenario_move_up"))
        act_down = menu.addAction(tr("scenario_move_down"))

        act_remove.setEnabled(self._rem_btn.isEnabled())
        act_remove_preset.setEnabled(self._rem_preset_btn.isEnabled())
        act_up.setEnabled(self._move_up_btn.isEnabled())
        act_down.setEnabled(self._move_down_btn.isEnabled())

        selected = menu.exec(self._steps_list.mapToGlobal(pos))
        if selected == act_remove:
            self._remove_selected()
        elif selected == act_remove_preset:
            self._remove_step_preset()
        elif selected == act_up:
            self._move_selected_step(-1)
        elif selected == act_down:
            self._move_selected_step(1)

    def _clear_all_steps(self):
        """Tüm senaryo listesini temizler"""
        if self._steps_list.count() > 0:
            reply = QMessageBox.question(self, tr("confirm_title"), tr("scenario_clear") + "?",
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply == QMessageBox.StandardButton.Yes:
                self._steps_list.clear()
                self._rem_btn.setEnabled(False)
                self._rem_preset_btn.setEnabled(False)
                self._move_up_btn.setEnabled(False)
                self._move_down_btn.setEnabled(False)
                self._sync_canvas_from_list()
                self._sync_steps_empty_hint()

    def _redraw_list_items(self):
        """Listeyi yeniden çiz ve numaraları güncelle"""
        for i in range(self._steps_list.count()):
            item = self._steps_list.item(i)
            data = item.data(Qt.ItemDataRole.UserRole)
            if data:
                tech_id = data.get("tool", "")
                preset = data.get("preset", "")
                tool_label = self._get_tool_display_name(tech_id)
                display = f"{i+1}. {tool_label}  [{self._preset_display_text(preset)}]"
                item.setText(display)

    def _emit_run(self):
        in_p = self._in_dir.strip()
        out_p = self._out_dir.strip()
        if not in_p or not out_p:
            QMessageBox.warning(self, tr("error_title"), tr("scenario_select_folders"))
            return

        steps = []
        for i in range(self._steps_list.count()):
            data = self._steps_list.item(i).data(Qt.ItemDataRole.UserRole)
            if data:
                steps.append(data)

        if not steps:
            QMessageBox.warning(self, tr("error"), tr("err_no_steps"))
            return

        step_lines = []
        for i in range(self._steps_list.count()):
            data = self._steps_list.item(i).data(Qt.ItemDataRole.UserRole)
            if not data:
                continue
            tech_id = data.get("tool", "")
            preset = data.get("preset", "")
            tool_label = self._get_tool_display_name(tech_id)
            step_lines.append(
                f"  {i + 1}. {tool_label} — {self._preset_display_text(preset)}"
            )
        body = (
            tr("home_preflight_line_paths").format(in_p=in_p, out_p=out_p)
            + "\n\n"
            + tr("home_preflight_steps")
            + "\n"
            + "\n".join(step_lines)
        )
        if get_settings().get("overwrite_files"):
            body += "\n\n" + tr("home_preflight_overwrite_on")
        body += "\n\n" + tr("home_preflight_confirm")
        reply = QMessageBox.question(
            self,
            tr("home_preflight_title"),
            body,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.run_scenario.emit(steps, in_p, out_p)

    def refresh_labels(self):
        """Dil değişikliğinde etiketleri yenile"""
        if hasattr(self, "_steps_empty_hint"):
            self._steps_empty_hint.setText(tr("home_scenario_steps_empty"))
        if hasattr(self, "_flow_section_lbl"):
            self._flow_section_lbl.setText(tr("home_workflow_section_title"))
        if hasattr(self, "_workflow_hint_lbl"):
            self._workflow_hint_lbl.setText(tr("home_workflow_drag_hint"))
        if hasattr(self, "_view_lbl"):
            self._view_lbl.setText(tr("home_view_nodes_only"))
        self.setTitle(tr("scenario_motor_title"))
        # QLabel etiketlerini yenile
        self._scenario_lbl.setText(tr("scenario_label"))
        self._node_canvas.set_io_paths(self._in_dir, self._out_dir)
        # Buton metinlerini yenile
        self._clear_btn.setText(tr("scenario_clear"))
        self._run_btn.setText(tr("scenario_run"))
        self._rem_btn.setText(tr("scenario_remove_step"))
        self._rem_preset_btn.setText(tr("scenario_remove_preset"))
        self._move_up_btn.setText(tr("scenario_move_up"))
        self._move_down_btn.setText(tr("scenario_move_down"))
        self._save_scenario_btn.setText(tr("scenario_save"))
        self._load_scenario_btn.setText(tr("scenario_load"))
        self._del_scenario_btn.setText(tr("scenario_delete"))
        self._sync_scenario_mgmt_icons()
        # Senaryo listesini yenile
        self._refresh_scenario_list()
        # Adım listesindeki araç adlarını yenile (teknik ID'den çevrilmiş adı al)
        for i in range(self._steps_list.count()):
            item = self._steps_list.item(i)
            data = item.data(Qt.ItemDataRole.UserRole)
            if data:
                tech_id = data.get("tool", "")
                preset = data.get("preset", "")
                # Yeni çevrilmiş araç adını al
                tool_label = self._get_tool_display_name(tech_id)
                display = f"{i+1}. {tool_label}  [{self._preset_display_text(preset)}]"
                item.setText(display)
        self._sync_canvas_from_list()
        self._update_step_action_states()

    # Teknik tool ID'leri - veri saklama/erişim için sabit
    _TOOL_IDS = [
        ("menu_resizer", "resizer"),
        ("menu_editor", "editor"),
        ("menu_renamer", "renamer"),
        ("menu_analyzer", "analyzer"),
        ("menu_ai_classification", "ai_classification"),
        ("menu_image_quality_enhancer", "image_quality_enhancer"),
    ]

    def _refresh_step_combo_items(self):
        """Legacy no-op (üst araç combo kaldırıldı)."""
        self._refresh_presets()

    def _get_tool_display_name(self, tech_id: str) -> str:
        """Teknik ID'den çevrilmiş görünen adı al"""
        for ui_key, tool_id in self._TOOL_IDS:
            if tool_id == tech_id:
                return tr(ui_key)
        return tech_id

    def _on_step_selection_changed(self):
        # Liste artık görünür değil; node -> list senkronunda geri çağrı yapma.
        self._update_step_action_states()

    def _update_step_action_states(self):
        has_selection = len(self._steps_list.selectedItems()) > 0
        self._rem_btn.setEnabled(has_selection)
        self._rem_preset_btn.setEnabled(has_selection)
        if not has_selection:
            self._move_up_btn.setEnabled(False)
            self._move_down_btn.setEnabled(False)
            return
        row = self._steps_list.currentRow()
        count = self._steps_list.count()
        self._move_up_btn.setEnabled(row > 0)
        self._move_down_btn.setEnabled(0 <= row < (count - 1))

    @staticmethod
    def _is_current_preset(preset: str) -> bool:
        # Backward compatible with old localized sentinel values.
        return not preset or preset in {
            "(Current UI Settings)",
            "(Mevcut Arayüz Ayarları)",
        }

    @staticmethod
    def _preset_display_text(preset: str) -> str:
        return tr("scenario_preset_current") if ScenarioUIBlock._is_current_preset(preset) else preset

class GradientLabel(QWidget):
    """Gradient renkli metin etiketi (QPainter ile)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._text = text
        self._font = QFont()
        self._font.setPixelSize(22)
        self._font.setWeight(QFont.Weight.ExtraBold)
        self._font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        self.setFixedHeight(32)

    def setText(self, text: str) -> None:
        self._text = text
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self._font)
        fm = painter.fontMetrics()
        text_width = fm.horizontalAdvance(self._text)
        gradient = QLinearGradient(0, 0, text_width, 0)
        gradient.setColorAt(0.0, QColor("#08b6ff"))
        gradient.setColorAt(0.5, QColor("#3b82f6"))
        gradient.setColorAt(1.0, QColor("#466aff"))
        pen = QPen()
        pen.setBrush(gradient)
        painter.setPen(pen)
        painter.drawText(0, fm.ascent(), self._text)
        painter.end()

class HomePanel(QWidget):
    """Ana sayfa paneli"""
    mode_changed = Signal(int)

    def __init__(self, panels_ref=None, parent=None):
        super().__init__(parent)
        self._panels_ref = panels_ref  # [MİMARİ] Köprü referansını kaydet
        self._stat_total_processed = 0
        self._stat_error_count = 0
        self._stat_total_runs = 0
        self._stat_last_process_at = ""
        self._stat_active_mode = tr("mode_batch")
        self._hist_processed: list[float] = []
        self._hist_errors: list[float] = []
        self._hist_data_kb: list[float] = []
        self._logs_kb_cache: float = 0.0
        self._logs_kb_cache_ts: float = 0.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        self._home_title_lbl = GradientLabel(tr("home_title"))
        lay.addWidget(self._home_title_lbl)

        self._subtitle_lbl = QLabel(tr("home_subtitle"))
        self._subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._subtitle_lbl.setWordWrap(True)
        lay.addWidget(self._subtitle_lbl)

        self._metrics_row = QHBoxLayout()
        self._metrics_row.setSpacing(8)
        self._card_total_processed = HomeStatCard(tr("home_stat_total"), "0")
        self._card_last_process = HomeStatCard(tr("home_stat_last"), "—")
        self._card_system = HomeStatCard(tr("home_stat_system"), tr("home_stat_ready"))
        self._card_mode = HomeStatCard(tr("home_stat_mode"), self._stat_active_mode)
        self._card_data = HomeStatCard(tr("home_stat_data"), "0 KB")
        for c in (
            self._card_total_processed,
            self._card_last_process,
            self._card_system,
            self._card_mode,
            self._card_data,
        ):
            self._metrics_row.addWidget(c, 1)
        self._export_metrics_btn = StyledButton("Excel'e Aktar", "info")
        self._export_metrics_btn.clicked.connect(self._export_metrics_csv)
        self._metrics_row.addWidget(self._export_metrics_btn, 0)
        lay.addLayout(self._metrics_row)
        self._metrics_updated_lbl = QLabel("Son güncelleme: —")
        self._metrics_updated_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self._metrics_updated_lbl)

        lay.addWidget(Divider())

        self.scenario_block = ScenarioUIBlock(panels_ref=self._panels_ref)

        main_row = QHBoxLayout()
        main_row.setSpacing(18)

        lib_scroll = QScrollArea()
        lib_scroll.setWidgetResizable(True)
        lib_scroll.setFrameShape(QFrame.Shape.NoFrame)
        lib_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lib_scroll.setMinimumWidth(252)
        lib_scroll.setMaximumWidth(300)

        lib_inner = QWidget()
        lib_lay = QVBoxLayout(lib_inner)
        lib_lay.setContentsMargins(0, 0, 8, 0)
        lib_lay.setSpacing(10)

        self._lib_title_lbl = QLabel(tr("home_tool_library_title"))
        self._lib_title_lbl.setWordWrap(True)
        lib_lay.addWidget(self._lib_title_lbl)

        self._tool_cards: list[HomeToolCard] = []
        for tech_id, icon_stem, _desc_key in _HOME_LIBRARY_ROWS:
            card = HomeToolCard(tech_id, icon_stem, self._on_library_tool_clicked)
            self._tool_cards.append(card)
            lib_lay.addWidget(card)
        lib_lay.addStretch()

        lib_scroll.setWidget(lib_inner)
        main_row.addWidget(lib_scroll, 0)
        main_row.addWidget(self.scenario_block, 1)
        lay.addLayout(main_row, 1)

        register_language_change_callback(self.refresh_labels)
        register_theme_refresh_callback(self._refresh_home_chrome)
        self._subscribe_metric_events()
        self._refresh_metrics_ui()
        self._refresh_home_chrome()

        self._entrance_done = False
        self._parallax_anim: QPropertyAnimation | None = None
        self.setMouseTracking(True)

    # ── Antigravity: staggered card entrance ─────────────────────────────────

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._entrance_done:
            self._entrance_done = True
            self._run_stagger_entrance()

    def _run_stagger_entrance(self) -> None:
        """Stat kartlarını 80ms aralıklı fade-in ile göster (motion-profile aware)."""
        try:
            from utils.motion_profile import get_effective_motion_profile
            profile = get_effective_motion_profile(
                get_settings().get("motion_profile", "normal")
            )
        except Exception:
            profile = "default"

        if profile == "reduced":
            return

        cards = [
            getattr(self, "_card_total_processed", None),
            getattr(self, "_card_last_process", None),
            getattr(self, "_card_system", None),
            getattr(self, "_card_mode", None),
            getattr(self, "_card_data", None),
        ]
        cards = [c for c in cards if c is not None]

        base_dur  = 280 if profile == "default" else 160
        stagger   = 80

        for card in cards:
            fx = QGraphicsOpacityEffect(card)
            fx.setOpacity(0.0)
            card.setGraphicsEffect(fx)

        self._stagger_anims: list[QPropertyAnimation] = []
        for i, card in enumerate(cards):
            fx = card.graphicsEffect()
            anim = QPropertyAnimation(fx, QByteArray(b"opacity"))
            anim.setDuration(base_dur)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._stagger_anims.append(anim)
            QTimer.singleShot(i * stagger, anim.start)

    # ── Antigravity: parallax backdrop (başlık hover) ────────────────────────

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        if not hasattr(self, "_home_title_lbl"):
            return
        try:
            from utils.motion_profile import get_effective_motion_profile
            if get_effective_motion_profile(
                get_settings().get("motion_profile", "normal")
            ) == "reduced":
                return
        except Exception as e:
            _logger.warning("Motion profile check failed: %s", e)

        w = self.width() or 1
        h = self.height() or 1
        nx = event.position().x() / w - 0.5
        ny = event.position().y() / h - 0.5
        offset_x = int(nx * 6)
        offset_y = int(ny * 4)
        self._home_title_lbl.setContentsMargins(
            max(0, 0 + offset_x), max(0, 0 + offset_y), 0, 0
        )

    def _on_library_tool_clicked(self, tech_id: str) -> None:
        if hasattr(self, "scenario_block"):
            self.scenario_block.add_step_from_tool(tech_id)

    def set_mode(self, mode: int) -> None:
        self._stat_active_mode = tr("mode_single") if mode == BatchSingleMode.SINGLE else tr("mode_batch")
        self._refresh_metrics_ui()

    def _subscribe_metric_events(self) -> None:
        for topic in (
            "worker.started",
            "worker.finished",
            "worker.cancelled",
            "scenario.step.finished",
            "scenario.workflow.finished",
            "profile.usage.updated",
        ):
            event_bus.subscribe(topic, self._on_metric_event)

    def _on_metric_event(self, event: AppEvent) -> None:
        t = event.topic
        payload = event.payload or {}
        if t == "worker.started":
            self._stat_total_runs += 1
            self._card_system.set_value("Çalışıyor")
        elif t == "worker.finished":
            self._stat_last_process_at = datetime.now().strftime("%H:%M:%S")
            self._card_system.set_value("Hazır")
        elif t == "worker.cancelled":
            self._card_system.set_value("İptal")
        self._refresh_metrics_ui()

    @staticmethod
    def _format_bytes(b: int) -> str:
        """Byte sayısını okunabilir biçime çevir: B / KB / MB / GB."""
        if b >= 1_073_741_824:
            return f"{b / 1_073_741_824:.2f} GB"
        if b >= 1_048_576:
            return f"{b / 1_048_576:.1f} MB"
        if b >= 1024:
            return f"{b / 1024:.0f} KB"
        return f"{b} B"

    def _refresh_metrics_ui(self) -> None:
        users = get_users()
        active_user = get_active_user()
        u = users.get(active_user, {}) if isinstance(users, dict) else {}
        usage = u.get("usage_stats", {}) if isinstance(u, dict) else {}
        self._stat_total_processed = int(usage.get("total_processed", 0) or 0)
        self._stat_total_runs = int(usage.get("total_runs", 0) or 0)
        self._stat_error_count = int(usage.get("total_errors", 0) or 0)
        self._stat_last_process_at = str(usage.get("last_run_at", "") or "")
        total_bytes = int(usage.get("total_bytes_processed", 0) or 0)
        self._card_total_processed.set_value(str(self._stat_total_processed))
        self._card_last_process.set_value(self._stat_last_process_at or "—")
        self._card_mode.set_value(self._stat_active_mode)
        scenarios = list_scenarios(for_user=active_user)
        self._card_data.set_value(self._format_bytes(total_bytes))
        self._hist_processed.append(float(self._stat_total_processed))
        self._hist_errors.append(float(self._stat_error_count))
        self._hist_data_kb.append(float(total_bytes / 1024.0))
        self._hist_processed = self._hist_processed[-24:]
        self._hist_errors = self._hist_errors[-24:]
        self._hist_data_kb = self._hist_data_kb[-24:]
        self._card_total_processed.set_series(self._hist_processed)
        self._card_last_process.set_series(self._hist_errors)
        self._card_system.set_series(self._hist_errors)
        self._card_mode.set_series(self._hist_processed)
        self._card_data.set_series(self._hist_data_kb)
        self._card_system.set_title(tr("home_stat_system"))
        self._card_system.set_value(
            f"Profiller: {len(users)} | Aktif: {active_user} | Senaryo: {len(scenarios)}"
        )
        if hasattr(self, "_metrics_updated_lbl"):
            self._metrics_updated_lbl.setText(
                f"Son güncelleme: {datetime.now().strftime('%H:%M:%S')}"
            )

    def _get_logs_kb_cached(self) -> float:
        now = time.monotonic()
        if now - self._logs_kb_cache_ts < 5.0:
            return self._logs_kb_cache
        logs_dir = Path(get_logs_dir())
        total_bytes = 0
        if logs_dir.exists():
            for p in logs_dir.glob("*.log*"):
                try:
                    total_bytes += int(p.stat().st_size)
                except OSError:
                    pass
        self._logs_kb_cache = total_bytes / 1024.0
        self._logs_kb_cache_ts = now
        return self._logs_kb_cache

    def _export_metrics_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Metrikleri Dışa Aktar",
            "yerb_home_metrics.csv",
            "CSV Files (*.csv)",
        )
        if not path:
            return
        rows = [
            ("TOPLAM_İŞLENEN_GÖRÜNTÜ", self._stat_total_processed),
            ("TOPLAM_ÇALIŞTIRMA", self._stat_total_runs),
            ("HATA_SAYISI", self._stat_error_count),
            ("EN_SON_İŞLEM", self._stat_last_process_at or ""),
            ("AKTİF_MOD", self._stat_active_mode),
        ]
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["METRİK", "DEĞER"])
                w.writerows(rows)
        except OSError as exc:
            QMessageBox.warning(self, tr("warning_title"), str(exc))

    def _refresh_home_chrome(self):
        self._home_title_lbl.update()
        self._subtitle_lbl.setStyleSheet(
            f"font-size:12px;color:{PALETTE['text_secondary']};"
            "background:transparent;border:none;line-height:1.5;"
        )
        if hasattr(self, "_lib_title_lbl"):
            self._lib_title_lbl.setStyleSheet(
                f"font-size:14px;font-weight:700;color:{PALETTE['text_primary']};"
                "background:transparent;border:none;padding:4px 0 2px 0;"
            )
        for stat_card in (
            getattr(self, "_card_total_processed", None),
            getattr(self, "_card_last_process", None),
            getattr(self, "_card_system", None),
            getattr(self, "_card_mode", None),
            getattr(self, "_card_data", None),
        ):
            if stat_card is not None:
                stat_card.apply_chrome()
        if hasattr(self, "_style_steps_list"):
            self._style_steps_list()
        if hasattr(self, "_metrics_updated_lbl"):
            self._metrics_updated_lbl.setStyleSheet(
                f"font-size:10px;color:{PALETTE.get('text_secondary', '#94a3b8')};"
                "background:transparent;border:none;padding-right:4px;"
            )
        for c in getattr(self, "_tool_cards", []):
            c.apply_chrome()
            c.apply_texts()

    def _refresh_stat_card_titles(self) -> None:
        """Dil değişikliğinde stat kart başlıklarını güncelle."""
        for card, key in (
            (getattr(self, "_card_total_processed", None), "home_stat_total"),
            (getattr(self, "_card_last_process",      None), "home_stat_last"),
            (getattr(self, "_card_system",            None), "home_stat_system"),
            (getattr(self, "_card_mode",              None), "home_stat_mode"),
            (getattr(self, "_card_data",              None), "home_stat_data"),
        ):
            if card is not None:
                card.set_title(tr(key))

    def refresh_labels(self):
        """Dil değişikliğinde HomePanel etiketlerini yenile"""
        if hasattr(self, "_home_title_lbl"):
            self._home_title_lbl.setText(tr("home_title"))
        if hasattr(self, "_subtitle_lbl"):
            self._subtitle_lbl.setText(tr("home_subtitle"))
        if hasattr(self, "_lib_title_lbl"):
            self._lib_title_lbl.setText(tr("home_tool_library_title"))
        if hasattr(self, "_export_metrics_btn"):
            self._export_metrics_btn.setText(tr("home_export_metrics"))
        self._refresh_stat_card_titles()
        for c in getattr(self, "_tool_cards", []):
            c.apply_texts()
        if hasattr(self, "scenario_block"):
            self.scenario_block.refresh_labels()