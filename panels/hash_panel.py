"""
YERB Suite - Hash Finder Panel (Duplicate Finder)
Pixel-perfect UI revamp based on user mockup.
"""
from PySide6.QtCore import Qt, QThread, Signal, QObject, QSize
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QSlider,
    QMessageBox,
    QFileDialog,
    QScrollArea,
    QFrame,
    QTableView,
    QHeaderView,
    QAbstractItemView,
    QGroupBox,
    QPushButton,
    QSpacerItem,
    QSizePolicy,
)
from PySide6.QtSvgWidgets import QSvgWidget

import sys
import os
import hashlib
import shutil
import traceback
import importlib.util
from pathlib import Path
from datetime import datetime

from PIL import Image

from utils.ui_components import (
    PALETTE,
    Divider,
    StyledButton,
    LogPanel,
    SectionGroup,
    folder_row,
    file_row,
    BatchSingleMode,
    PresetBlock,
    build_intersect_groupbox_qss,
    register_theme_refresh_callback,
)
from utils.translations import tr, register_language_change_callback
from infrastructure.runtime import WorkerRunner
from infrastructure.events import event_bus
from application.services.graceful_degradation import notify_graceful_degradation
from utils.table_display_limits import get_table_display_row_cap
from utils.table_models import HashReportModel
from utils.table_view_utils import (
    ColumnWidthPersistence,
    apply_table_cap_hint_style,
    apply_table_empty_hint_style,
    apply_table_title_style,
    apply_table_view_style,
    TableHintController,
)

from workers.workers import (
    HashWorker,
    FileMode,
    file_mode_to_json,
    parse_file_mode,
)
from application.services.profile_service import measure_input_bytes

# Optional dependency check: avoid hard import in UI module.
IMAGEHASH_AVAILABLE = importlib.util.find_spec("imagehash") is not None

SVG_ICONS = {
    "waveform": """<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 2v20M17 5v14M7 5v14M22 9v6M2 9v6"/>
    </svg>""",
    "drag_drop": """<svg viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
        <polyline points="17 8 12 3 7 8"/>
        <line x1="12" y1="3" x2="12" y2="15"/>
    </svg>""",
    "empty_folder": """<svg viewBox="0 0 24 24" fill="none" stroke="#334155" stroke-width="1" stroke-linecap="round" stroke-linejoin="round">
        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
        <circle cx="15" cy="13" r="4"/>
        <path d="M17.8 15.8L21 19"/>
    </svg>"""
}

def create_svg_widget(svg_str: str, width: int, height: int) -> QSvgWidget:
    w = QSvgWidget()
    w.load(svg_str.encode('utf-8'))
    w.setFixedSize(width, height)
    return w

class HashPanel(QWidget):
    """Hash Finder Panel - from yerb_suite_main.py"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode   = FileMode.BATCH
        self._thread: QThread | None = None
        self._worker: HashWorker | None = None
        self._report: list[dict] = []
        self._hash_trunc_info: tuple[int, int] | None = None
        self._runner = WorkerRunner(self)

        # Outer layout holds the scrollable content
        _outer = QVBoxLayout(self)
        _outer.setContentsMargins(0, 0, 0, 0)
        _outer.setSpacing(0)
        _scroll = QScrollArea()
        _scroll.setWidgetResizable(True)
        _scroll.setFrameShape(QFrame.Shape.NoFrame)
        _inner = QWidget()
        root = QVBoxLayout(_inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)
        _scroll.setWidget(_inner)
        _outer.addWidget(_scroll)

        # Header
        self._hdr = QLabel(tr("hash_title"))
        self._hdr.setWordWrap(True)
        root.addWidget(self._hdr)

        # ── 1. Konfigürasyon Yönetimi ──
        self._config_grp = QGroupBox(tr("hash_config_group"))
        self._config_grp.setObjectName("hashGroup")
        config_lay = QVBoxLayout(self._config_grp)
        config_lay.setContentsMargins(20, 24, 20, 20)

        self._preset_block = PresetBlock("hash_finder", self.get_params, self.set_params)
        config_lay.addLayout(self._preset_block)
        root.addWidget(self._config_grp)

        register_language_change_callback(self._refresh_labels)

        # ── 2. Girdi ──
        self._input_group = QGroupBox(tr("hash_input_group"))
        self._input_group.setObjectName("hashGroup")
        input_lay = QHBoxLayout(self._input_group)
        input_lay.setContentsMargins(20, 24, 20, 20)
        input_lay.setSpacing(16)

        left_input_lay = QVBoxLayout()
        self._input_batch = folder_row(
            left_input_lay,
            tr("hash_folder_label"),
            tr("hash_folder_placeholder"),
        )
        self._input_single = file_row(
            left_input_lay,
            tr("hash_file_label"),
            tr("hash_file_placeholder"),
        )
        self._input_single.setVisible(False)
        input_lay.addLayout(left_input_lay, 1)

        self._drag_btn = QPushButton()
        self._drag_btn.setObjectName("dragDropBtn")
        self._drag_btn.setMinimumSize(120, 60)
        self._drag_btn.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Minimum)
        self._drag_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        drag_lay = QVBoxLayout(self._drag_btn)
        drag_lay.setContentsMargins(0, 8, 0, 8)
        drag_lay.setSpacing(4)
        drag_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drag_icon = create_svg_widget(SVG_ICONS["drag_drop"], 24, 24)
        self._drag_lbl = QLabel(tr("hash_drag_drop"))
        self._drag_lbl.setStyleSheet(
            f"color: {PALETTE['text_secondary']}; font-size: 11px; font-weight: bold;"
        )
        drag_lay.addWidget(drag_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        drag_lay.addWidget(self._drag_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        input_lay.addWidget(self._drag_btn)
        
        root.addWidget(self._input_group)

        # ── 3. Tarama Ayarları ──
        self._opt_group = QGroupBox(tr("hash_scan_settings"))
        self._opt_group.setObjectName("hashGroup")
        opt_vlay = QVBoxLayout(self._opt_group)
        opt_vlay.setContentsMargins(20, 24, 20, 20)
        opt_vlay.setSpacing(20)

        opt_row1 = QHBoxLayout()
        opt_row1.setSpacing(16)
        self._act_lbl = QLabel(tr("hash_action_label"))
        self._action_combo = QComboBox()
        self._action_combo.setFixedWidth(150)
        self._action_combo.addItems(
            [
                tr("hash_action_report"),
                tr("hash_action_move"),
                tr("hash_action_delete"),
            ]
        )
        
        opt_row1.addWidget(self._act_lbl)
        opt_row1.addWidget(self._action_combo)
        opt_row1.addSpacing(32)
        
        self._hash_type_lbl = QLabel(tr("hash_algorithm"))
        opt_row1.addWidget(self._hash_type_lbl)

        self._md5_check = QCheckBox(tr("hash_header_md5"))
        self._md5_check.setEnabled(False)  # Visual only as per mockup
        self._sha256_check = QCheckBox(tr("hash_header_sha256"))
        self._sha256_check.setEnabled(False)  # Visual only as per mockup
        opt_row1.addWidget(self._md5_check)
        opt_row1.addWidget(self._sha256_check)
        opt_row1.addSpacing(16)

        # Custom Toggle Switch for pHash
        self._phash_check = QCheckBox(tr("hash_phash_check"))
        self._phash_check.setObjectName("toggleSwitch")
        self._phash_check.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._phash_check.setChecked(IMAGEHASH_AVAILABLE)
        if not IMAGEHASH_AVAILABLE:
            self._phash_check.setEnabled(False)
            self._phash_check.setToolTip(tr("hash_phash_tooltip"))
        opt_row1.addWidget(self._phash_check)
        opt_row1.addStretch()
        opt_vlay.addLayout(opt_row1)

        # Row 2: pHash threshold + Slider
        opt_row2 = QHBoxLayout()
        opt_row2.setSpacing(16)
        opt_row2.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        
        self._ph_lbl = QLabel(tr("hash_threshold"))
        self._thresh_spin = QSpinBox()
        self._thresh_spin.setRange(0, 100) # Extended to 100 to match mockup's 100%
        self._thresh_spin.setValue(10)
        self._thresh_spin.setFixedWidth(80)
        
        self._thresh_slider = QSlider(Qt.Orientation.Horizontal)
        self._thresh_slider.setRange(0, 100)
        self._thresh_slider.setValue(10)
        self._thresh_slider.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._thresh_slider.setObjectName("neonSlider")
        
        self._slider_0 = QLabel(tr("hash_percent_min"))
        self._slider_0.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        self._slider_100 = QLabel(tr("hash_percent_max"))
        self._slider_100.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._slider_100.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        
        # Sync spinbox and slider
        self._thresh_spin.valueChanged.connect(self._thresh_slider.setValue)
        self._thresh_slider.valueChanged.connect(self._thresh_spin.setValue)

        opt_row2.addWidget(self._ph_lbl)
        opt_row2.addWidget(self._thresh_spin)
        opt_row2.addWidget(self._slider_0)
        opt_row2.addWidget(self._thresh_slider, 1)
        opt_row2.addWidget(self._slider_100)
        
        opt_vlay.addLayout(opt_row2)
        root.addWidget(self._opt_group)

        # ── 4. Buttons + Progress ──
        btn_row = QHBoxLayout()
        self._start_btn = StyledButton(tr("hash_start"), "primary")
        self._start_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        start_lay = QHBoxLayout(self._start_btn)
        start_lay.setContentsMargins(16, 0, 16, 0)
        start_icon = create_svg_widget(SVG_ICONS["waveform"], 20, 20)
        start_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        start_lay.addStretch()
        start_lay.addWidget(start_icon)
        
        self._cancel_btn = StyledButton(tr("hash_cancel"), "ghost")
        self._cancel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._cancel_btn.setEnabled(False)
        
        self._export_btn = StyledButton(tr("hash_export"), "info")
        self._export_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._export_btn.setEnabled(False)
        
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._cancel_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._export_btn)
        root.addLayout(btn_row)

        prog_row = QHBoxLayout()
        self._progress = QProgressBar()
        self._progress.setObjectName("thinProgress")
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setTextVisible(False)
        self._prog_label = QLabel("0%")
        self._prog_label.setFixedWidth(40)
        prog_row.addWidget(self._progress, 1)
        prog_row.addWidget(self._prog_label)
        root.addLayout(prog_row)

        # ── 5. Results table ──
        self._tbl_lbl = QLabel(tr("hash_results"))
        root.addWidget(self._tbl_lbl)
        
        # Table Empty Hint with SVG
        self._table_empty_hint = QWidget()
        empty_lay = QVBoxLayout(self._table_empty_hint)
        empty_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_icon = create_svg_widget(SVG_ICONS["empty_folder"], 120, 120)
        self._empty_center_lbl = QLabel(tr("hash_empty_center_hint"))
        self._empty_center_lbl.setStyleSheet(
            f"color: {PALETTE['text_secondary']}; font-size: 14px;"
        )
        self._empty_center_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_lay.addWidget(empty_icon, 0, Qt.AlignmentFlag.AlignCenter)
        empty_lay.addWidget(self._empty_center_lbl, 0, Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._table_empty_hint)
        
        self._table = QTableView()
        self._table_model = HashReportModel(self)
        self._table.setModel(self._table_model)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.setMinimumHeight(250)
        root.addWidget(self._table, 1)

        self._table_cap_hint = QLabel("")
        self._table_cap_hint.setWordWrap(True)
        self._table_cap_hint.setVisible(False)
        
        class CustomTableHintController(TableHintController):
            """Boş durumda `QWidget` + ayrı açıklama `QLabel`; `refresh_texts` QWidget'da setText yapmaz."""

            def __init__(
                self,
                empty_caption_lbl: QLabel,
                title_lbl: QLabel,
                empty_widget: QWidget,
                cap_lbl: QLabel,
                **kwargs,
            ) -> None:
                self._empty_caption_lbl = empty_caption_lbl
                super().__init__(title_lbl, empty_widget, cap_lbl, **kwargs)

            def sync_empty(self, row_count: int) -> None:
                if row_count > 0:
                    self._empty.setVisible(False)
                    self._title.setText(tr("hash_results"))
                else:
                    self._empty.setVisible(True)
                    self._title.setText(tr("hash_results_pending"))

            def refresh_texts(self) -> None:
                if self._title_key:
                    self._title.setText(tr(self._title_key))
                self._empty_caption_lbl.setText(tr("hash_empty_center_hint"))
                if self._header_refresh_callback:
                    self._header_refresh_callback()

            def apply_styles(self) -> None:
                apply_table_title_style(self._title)
                apply_table_empty_hint_style(self._empty_caption_lbl)
                apply_table_cap_hint_style(self._cap)

        self._table_hints = CustomTableHintController(
            self._empty_center_lbl,
            self._tbl_lbl,
            self._table_empty_hint,
            self._table_cap_hint,
            title_tr_key="hash_results",
            empty_tr_key="hash_table_empty_hint",
            header_refresh_callback=self._table_model.refresh_headers,
        )
        root.addWidget(self._table_cap_hint)

        self._col_width_persistence = ColumnWidthPersistence(
            self._table,
            "hash_finder_table_column_widths",
            min_width=48,
        )
        self._col_width_persistence.restore()

        # Log
        self._log = LogPanel()
        self._log.setMaximumHeight(140)
        self._log.setVisible(False) # Hidden in mockup, will show if errors occur
        root.addWidget(self._log)

        # Connections
        self._start_btn.clicked.connect(self._start)
        self._cancel_btn.clicked.connect(self._cancel)
        self._export_btn.clicked.connect(self._export)

        if not IMAGEHASH_AVAILABLE:
            notify_graceful_degradation(
                "hash",
                "imagehash_missing",
                feature="perceptual_hash",
            )

        register_theme_refresh_callback(self._refresh_theme)
        self._refresh_theme()
        self._sync_table_empty_hint()
        self._refresh_labels()

    def _sync_table_empty_hint(self) -> None:
        if not hasattr(self, "_table_hints"):
            return
        rows = self._table_model.rowCount() if hasattr(self, "_table_model") else 0
        self._table_hints.sync_empty(rows)
        self._table.setVisible(rows > 0)

    def _sync_table_cap_hint(self) -> None:
        if not hasattr(self, "_table_hints"):
            return
        self._table_hints.sync_cap(self._hash_trunc_info)

    def _refresh_theme(self):
        bg_deep = PALETTE.get('bg_deep', '#11121a')
        bg_card = PALETTE.get('bg_card', '#1a1e2f')
        border = PALETTE.get('border', '#292e42')
        accent = PALETTE.get('accent_purple', '#8b5cf6') # Purple from mockup
        
        self._hdr.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {PALETTE['text_primary']}; "
            "background: transparent; border: none; padding: 2px 0 6px 0;"
        )
        if hasattr(self, "_empty_center_lbl"):
            self._empty_center_lbl.setStyleSheet(
                f"color: {PALETTE['text_secondary']}; font-size: 14px;"
            )
        
        # GroupBox Styles
        grp_style = build_intersect_groupbox_qss(
            selector="QGroupBox#hashGroup",
            radius=12,
            margin_top=18,
            title_left=14,
            title_font_size=12,
        )
        for grp in [self._config_grp, self._input_group, self._opt_group]:
            grp.setStyleSheet(grp_style)

        # Drag & Drop Button
        self._drag_btn.setStyleSheet(
            f"QPushButton#dragDropBtn {{"
            f"  background-color: transparent;"
            f"  border: 1px dashed #64748b;"
            f"  border-radius: 8px;"
            f"}}"
            f"QPushButton#dragDropBtn:hover {{"
            f"  background-color: {bg_deep};"
            f"  border: 1px dashed {accent};"
            f"}}"
        )
        
        # Labels and inputs
        label_style = f"color: {PALETTE['text_secondary']}; font-size: 13px; font-weight: 500;"
        for lbl in [self._act_lbl, self._hash_type_lbl, self._ph_lbl]:
            lbl.setStyleSheet(label_style)
            
        input_style = (
            f"QLineEdit, QComboBox, QSpinBox {{"
            f"  background-color: {bg_deep};"
            f"  color: {PALETTE['text_primary']};"
            f"  border: 1px solid {border};"
            f"  border-radius: 6px;"
            f"  padding: 8px 12px;"
            f"  font-size: 13px;"
            f"}}"
            f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{"
            f"  border: 1px solid {accent};"
            f"  background-color: {bg_card};"
            f"}}"
        )
        self.setStyleSheet(input_style)

        # Toggle Switch (pHash)
        self._phash_check.setStyleSheet(
            f"QCheckBox#toggleSwitch {{"
            f"  color: {PALETTE['text_primary']};"
            f"  font-size: 13px;"
            f"}}"
            f"QCheckBox#toggleSwitch::indicator {{"
            f"  width: 36px; height: 20px; border-radius: 10px;"
            f"  background-color: {bg_deep}; border: 1px solid {border};"
            f"}}"
            f"QCheckBox#toggleSwitch::indicator:checked {{"
            f"  background-color: {accent};"
            f"}}"
        )
        
        # Visual Checkboxes (MD5/SHA)
        check_style = f"QCheckBox {{ color: {PALETTE['text_secondary']}; font-size: 13px; }}"
        self._md5_check.setStyleSheet(check_style)
        self._sha256_check.setStyleSheet(check_style)

        # Slider
        self._thresh_slider.setStyleSheet(
            f"QSlider#neonSlider::groove:horizontal {{"
            f"  border-radius: 3px; height: 6px; background: {bg_deep};"
            f"}}"
            f"QSlider#neonSlider::handle:horizontal {{"
            f"  background: {accent}; width: 16px; height: 16px;"
            f"  margin: -5px 0; border-radius: 8px;"
            f"}}"
            f"QSlider#neonSlider::sub-page:horizontal {{"
            f"  background: {accent}; border-radius: 3px;"
            f"}}"
        )
        
        # Progress Bar (Thin line)
        self._progress.setStyleSheet(
            f"QProgressBar#thinProgress {{"
            f"  background-color: {bg_deep}; border: none; border-radius: 2px; height: 4px;"
            f"}}"
            f"QProgressBar#thinProgress::chunk {{"
            f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #8b5cf6);"
            f"  border-radius: 2px;"
            f"}}"
        )
        self._prog_label.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-weight: bold; font-size: 12px;")
        
        self._tbl_lbl.setStyleSheet(f"color: {PALETTE['text_primary']}; font-size: 14px; font-weight: normal; margin-top: 10px;")

        apply_table_view_style(self._table)
        if hasattr(self, "_table_hints"):
            self._table_hints.apply_styles()

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            mode = FileMode.BATCH if mode == BatchSingleMode.BATCH else FileMode.SINGLE
        self._mode = mode
        self._input_batch.setVisible(mode == FileMode.BATCH)
        self._input_single.setVisible(mode == FileMode.SINGLE)

    def get_params(self) -> dict:
        return {
            "mode": file_mode_to_json(self._mode),
            "use_phash": self._phash_check.isChecked(),
            "threshold": self._thresh_spin.value(),
            "action": self._action_str(),
            "folder_path": self._input_batch.text().strip(),
            "single_path": self._input_single.text().strip(),
        }

    def set_params(self, p: dict) -> None:
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p["mode"]))
        if "folder_path" in p:
            self._input_batch.setText(str(p.get("folder_path") or ""))
        if "single_path" in p:
            self._input_single.setText(str(p.get("single_path") or ""))
        if "use_phash" in p:
            self._phash_check.setChecked(bool(p["use_phash"]))
        if "threshold" in p:
            self._thresh_spin.setValue(int(p["threshold"]))
        if "action" in p:
            action_map = {"report": 0, "move": 1, "delete": 2}
            idx = action_map.get(str(p.get("action") or "report").lower(), 0)
            self._action_combo.setCurrentIndex(idx)

    def _action_str(self) -> str:
        mapping = {0: "report", 1: "move", 2: "delete"}
        return mapping.get(self._action_combo.currentIndex(), "report")

    def _start(self):
        if self._runner.is_running():
            self._runner.cancel_and_wait()

        path = self._input_batch.text().strip() if self._mode == FileMode.BATCH \
               else self._input_single.text().strip()
        if not path:
            QMessageBox.warning(self, tr("warning_title"), tr("hash_error_no_input"))
            return
        if self._mode == FileMode.BATCH and not os.path.isdir(path):
            QMessageBox.warning(self, tr("warning_title"), tr("hash_error_invalid_folder"))
            return
        if self._mode == FileMode.SINGLE and not os.path.isfile(path):
            QMessageBox.warning(self, tr("warning_title"), tr("hash_error_invalid_file"))
            return

        if self._action_str() == "delete":
            ans = QMessageBox.question(
                self,
                tr("confirmation"),
                tr("hash_confirm_delete"),
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        self._report.clear()
        self._hash_trunc_info = None
        self._table_model.clear()
        self._sync_table_empty_hint()
        self._sync_table_cap_hint()
        self._log.clear_log()
        self._log.setVisible(False)
        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._export_btn.setEnabled(False)
        self._set_running(True)

        self._last_input_path = path
        self._worker = HashWorker(
            path, self._mode, self._action_str(),
            self._phash_check.isChecked(), self._thresh_spin.value()
        )
        self._runner.start(
            self._worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_thread_finished,
        )
        event_bus.publish("worker.started", {"panel": "hash"})

    def _bind_worker_signals(self, worker: HashWorker):
        worker.log.connect(lambda m, l: self._log.append_log(m, l))
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_worker_error)

    def _on_thread_finished(self):
        # worker.finished olayı sonuç metrikleriyle _on_finished içinde yayınlanır.
        pass

    def _cancel(self):
        self._runner.cancel_and_wait()
        event_bus.publish("worker.cancelled", {"panel": "hash"})

    def _on_progress(self, cur: int, total: int):
        self._progress.setRange(0, total)
        self._progress.setValue(cur)
        if total > 0:
            pct = int((cur / total) * 100)
            self._prog_label.setText(f"{pct}%")

    def _on_finished(self, report: list):
        self._report = report
        self._set_running(False)
        self._progress.setValue(self._progress.maximum())
        self._prog_label.setText("100%")
        event_bus.publish(
            "worker.finished",
            {
                "panel": "hash",
                "processed": int(len(report or [])),
                "total": int(len(report or [])),
                "errors": 0,
                "error": None,
                "bytes_input": measure_input_bytes(getattr(self, "_last_input_path", None)),
            },
        )

        total = len(report)
        cap = get_table_display_row_cap()
        if total > cap:
            self._hash_trunc_info = (cap, total)
            rows = report[:cap]
        else:
            self._hash_trunc_info = None
            rows = report

        self._table_model.set_rows(rows)
        self._sync_table_empty_hint()
        self._sync_table_cap_hint()
        self._table.resizeColumnsToContents()
        if report:
            self._export_btn.setEnabled(True)

    def _on_worker_error(self, err: str):
        self._log.setVisible(True)
        self._log.append_log(err, "err")
        self._set_running(False)

    def _set_running(self, running: bool):
        self._start_btn.setEnabled(not running)
        self._cancel_btn.setEnabled(running)

    def _export(self):
        if not self._report:
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = tr("hash_export_default_filename").format(ts=ts)
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("settings_export"),
            name,
            tr("hash_export_filter"),
        )
        if not path:
            return
        try:
            import pandas as pd
            df = pd.DataFrame(self._report)
            with pd.ExcelWriter(path, engine="openpyxl") as wr:
                df.to_excel(wr, index=False, sheet_name=tr("hash_results"))
                ws = wr.sheets[tr("hash_results")]
                for col in ws.columns:
                    max_w = max((len(str(c.value)) for c in col if c.value), default=10)
                    ws.column_dimensions[col[0].column_letter].width = min(max_w + 4, 55)
            self._log.setVisible(True)
            self._log.append_log(tr("hash_export_saved").format(path=path), "ok")
        except Exception as e:
            self._log.setVisible(True)
            self._log.append_log(tr("hash_export_failed").format(error=e), "err")

    def _refresh_labels(self) -> None:
        """Dil değişikliğinde etiketleri yenile."""
        self._hdr.setText(tr("hash_title"))
        self._config_grp.setTitle(tr("hash_config_group"))
        self._input_group.setTitle(tr("hash_input_group"))
        self._input_batch.setLabel(tr("hash_folder_label"))
        self._input_batch.setPlaceholderText(tr("hash_folder_placeholder"))
        self._input_single.setLabel(tr("hash_file_label"))
        self._input_single.setPlaceholderText(tr("hash_file_placeholder"))
        self._drag_lbl.setText(tr("hash_drag_drop"))
        self._opt_group.setTitle(tr("hash_scan_settings"))
        self._act_lbl.setText(tr("hash_action_label"))
        self._action_combo.blockSignals(True)
        _ai = self._action_combo.currentIndex()
        self._action_combo.clear()
        self._action_combo.addItems(
            [
                tr("hash_action_report"),
                tr("hash_action_move"),
                tr("hash_action_delete"),
            ]
        )
        self._action_combo.setCurrentIndex(_ai)
        self._action_combo.blockSignals(False)
        self._hash_type_lbl.setText(tr("hash_algorithm"))
        self._md5_check.setText(tr("hash_header_md5"))
        self._sha256_check.setText(tr("hash_header_sha256"))
        self._phash_check.setText(tr("hash_phash_check"))
        if not IMAGEHASH_AVAILABLE:
            self._phash_check.setToolTip(tr("hash_phash_tooltip"))
        self._ph_lbl.setText(tr("hash_threshold"))
        self._slider_0.setText(tr("hash_percent_min"))
        self._slider_100.setText(tr("hash_percent_max"))
        self._start_btn.setText(tr("hash_start"))
        self._cancel_btn.setText(tr("hash_cancel"))
        self._export_btn.setText(tr("hash_export"))
        self._empty_center_lbl.setText(tr("hash_empty_center_hint"))
        if hasattr(self, "_table_hints"):
            self._table_hints.refresh_texts()
            self._sync_table_empty_hint()
        if hasattr(self, "_preset_block") and hasattr(self._preset_block, "refresh_labels"):
            self._preset_block.refresh_labels()
