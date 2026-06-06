"""
AI Driven Image Classification panel (combo method + Renamer-style rule rows).
Pixel-perfect UI match for user mockup.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QCheckBox,
    QProgressBar,
    QLineEdit,
    QStackedWidget,
    QMessageBox,
    QFrame,
    QScrollArea,
    QDoubleSpinBox,
    QPushButton,
    QRadioButton,
    QButtonGroup,
)
from PySide6.QtSvgWidgets import QSvgWidget

from infrastructure.events import event_bus
from infrastructure.runtime import WorkerRunner
from utils.translations import tr, register_language_change_callback
from utils.ui_components import (
    PALETTE,
    LogPanel,
    PresetBlock,
    file_row,
    folder_row,
    register_theme_refresh_callback,
)
from workers.ai_classification_worker import AiClassificationWorker
from workers.file_mode import FileMode, file_mode_to_json, parse_file_mode
from application.services.profile_service import measure_input_bytes
from application.services.model_cache_service import (
    model_cache_dir_for,
    vision_siglip_model_id,
)
from domain.use_cases.ai_classification_ai import parse_ai_labels
from domain.use_cases.vision_semantic.siglip_scorer import MAX_SIGLIP_ZERO_SHOT_LABELS
from domain.use_cases.ai_classification_rules import RuleSpec, parse_rule_lines

SVG_ICONS = {
    "atom": """<svg viewBox="0 0 24 24" fill="none" stroke="url(#atom_glow)" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <defs>
            <linearGradient id="atom_glow" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#3b82f6" />
                <stop offset="100%" stop-color="#8b5cf6" />
            </linearGradient>
        </defs>
        <circle cx="12" cy="12" r="3"/>
        <ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(45 12 12)"/>
        <ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-45 12 12)"/>
    </svg>""",
    "flowchart": """<svg viewBox="0 0 24 24" fill="none" stroke="#8b5cf6" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <rect x="8" y="3" width="8" height="6" rx="2"/>
        <path d="M12 9v4"/>
        <path d="M8 13h8"/>
        <path d="M8 13v2"/>
        <path d="M16 13v2"/>
        <rect x="4" y="15" width="8" height="6" rx="2"/>
        <rect x="12" y="15" width="8" height="6" rx="2"/>
    </svg>""",
    "excel": """<svg viewBox="0 0 24 24" fill="none" stroke="#22c55e" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <path d="M14 2v6h6"/>
        <path d="M8 13h4"/>
        <path d="M8 17h4"/>
        <path d="M14 13h2"/>
        <path d="M14 17h2"/>
    </svg>""",
    "x_icon": """<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="18" y1="6" x2="6" y2="18"></line>
        <line x1="6" y1="6" x2="18" y2="18"></line>
    </svg>""",
}

def create_svg_widget(svg_str: str, width: int, height: int) -> QSvgWidget:
    w = QSvgWidget()
    w.load(svg_str.encode('utf-8'))
    w.setFixedSize(width, height)
    return w

class AiClsLabelRow(QWidget):
    def __init__(self, on_remove: Callable[["AiClsLabelRow"], None], on_text_changed: Callable[[], None] | None = None, parent=None):
        super().__init__(parent)
        self._on_remove = on_remove
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self._edit = QLineEdit()
        self._edit.setObjectName("aiClsLabelRowEdit")
        self._edit.setPlaceholderText(tr("ai_cls_label_row_placeholder"))
        self._edit.textChanged.connect(self.apply_theme)
        if on_text_changed:
            self._edit.textChanged.connect(on_text_changed)
        
        self.del_btn = QPushButton()
        self.del_btn.setFixedSize(36, 36)
        self.del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.apply_theme()
        self.del_btn.clicked.connect(lambda: on_remove(self))
        del_icon = create_svg_widget(SVG_ICONS["x_icon"], 16, 16)
        del_lay = QHBoxLayout(self.del_btn)
        del_lay.setContentsMargins(0,0,0,0)
        del_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        del_lay.addWidget(del_icon)

        lay.addWidget(self._edit, 1)
        lay.addWidget(self.del_btn)

    def text(self) -> str:
        return self._edit.text().strip()

    def set_text(self, s: str) -> None:
        self._edit.setText(s)

    def refresh_labels(self) -> None:
        self._edit.setPlaceholderText(tr("ai_cls_label_row_placeholder"))

    def apply_theme(self) -> None:
        err = PALETTE.get("error", "#ef4444")
        self.del_btn.setStyleSheet(
            f"QPushButton {{ background-color: {err}; border: none; border-radius: 8px; }}"
            f"QPushButton:hover {{ background-color: {err}; }}"
        )
        accent = PALETTE.get("accent_blue", "#3b82f6")
        dim = PALETTE.get("text_dim", "#758397")
        border_color = accent if self.text() else dim
        bg_deep = PALETTE.get("bg_deep", "#11121a")
        text_primary = PALETTE.get("text_primary", "#E2E8F0")
        border = PALETTE.get("border", "#292e42")
        bg_card = PALETTE.get("bg_card", "#1a1e2f")
        self._edit.setStyleSheet(
            f"QLineEdit {{"
            f"background-color: {bg_deep};"
            f"color: {text_primary};"
            f"border: 1px solid {border};"
            f"border-left: 3px solid {border_color};"
            f"border-radius: 8px;"
            f"padding: 10px 14px;"
            f"font-size: 13px;"
            f"}}"
            f"QLineEdit:focus {{"
            f"border: 1px solid {accent};"
            f"border-left: 3px solid {accent};"
            f"background-color: {bg_card};"
            f"}}"
        )

class AiClsRuleRow(QWidget):
    def __init__(self, on_remove: Callable[["AiClsRuleRow"], None], parent=None):
        super().__init__(parent)
        self._on_remove = on_remove
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self._pattern = QLineEdit()
        self._pattern.setPlaceholderText(tr("ai_cls_rule_pattern_placeholder"))
        self._folder = QLineEdit()
        self._folder.setPlaceholderText(tr("ai_cls_rule_folder_placeholder"))

        self._regex = QCheckBox(tr("ai_cls_rule_row_regex"))
        
        self.del_btn = QPushButton()
        self.del_btn.setFixedSize(36, 36)
        self.del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._sep = QLabel("=>")
        self.apply_theme()
        self.del_btn.clicked.connect(lambda: on_remove(self))
        del_icon = create_svg_widget(SVG_ICONS["x_icon"], 16, 16)
        del_lay = QHBoxLayout(self.del_btn)
        del_lay.setContentsMargins(0,0,0,0)
        del_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        del_lay.addWidget(del_icon)

        lay.addWidget(self._pattern, 2)
        lay.addWidget(self._sep)
        lay.addWidget(self._folder, 2)
        lay.addWidget(self._regex)
        lay.addWidget(self.del_btn)

    def values(self) -> tuple[str, str, bool]:
        return (
            self._pattern.text().strip(),
            self._folder.text().strip(),
            self._regex.isChecked(),
        )

    def apply_spec(self, spec: RuleSpec) -> None:
        self._pattern.setText(spec.pattern)
        self._folder.setText(spec.target)
        self._regex.setChecked(spec.is_regex)

    def refresh_labels(self) -> None:
        self._pattern.setPlaceholderText(tr("ai_cls_rule_pattern_placeholder"))
        self._folder.setPlaceholderText(tr("ai_cls_rule_folder_placeholder"))
        self._regex.setText(tr("ai_cls_rule_row_regex"))

    def apply_theme(self) -> None:
        err = PALETTE.get("error", "#ef4444")
        self.del_btn.setStyleSheet(
            f"QPushButton {{ background-color: {err}; border: none; border-radius: 8px; }}"
            f"QPushButton:hover {{ background-color: {err}; }}"
        )
        self._sep.setStyleSheet(f"color: {PALETTE['text_secondary']};")

def _strip_row_label(s: str) -> str:
    """InputRow etiketine `:` iki kez eklenmesin diye çeviri sonundaki ':'/boşlukları kırp."""
    return (s or "").rstrip().rstrip(":").strip()

class AiDrivenClassificationPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = FileMode.BATCH
        self._worker: AiClassificationWorker | None = None
        self._runner = WorkerRunner(self)
        self._cls_rule_rows: list[AiClsRuleRow] = []
        self._cls_label_rows: list[AiClsLabelRow] = []
        self._last_real_op: str = "copy"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(20)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        # 1. HEADER
        self._hdr = QLabel(tr("ai_cls_title"))
        self._subhdr = QLabel(tr("ai_cls_method_blocks_hint"))
        root.addWidget(self._hdr)
        root.addWidget(self._subhdr)

        # 2. PRESET BLOCK
        self._preset_block = PresetBlock(
            "ai_classification", self.get_params, self.set_params
        )
        root.addLayout(self._preset_block)

        # 3. IO GROUP
        self._io_frame = QFrame()
        self._io_frame.setObjectName("ioFrame")
        io_lay = QVBoxLayout(self._io_frame)
        io_lay.setContentsMargins(20, 20, 20, 20)
        io_lay.setSpacing(12)
        self._input_batch = folder_row(
            io_lay,
            _strip_row_label(tr("ai_cls_input_folder")),
            tr("placeholder_input_folder"),
        )
        self._input_single = file_row(
            io_lay,
            _strip_row_label(tr("ai_cls_input_file")),
            tr("placeholder_input_file"),
        )
        self._input_single.setVisible(False)
        self._output_edit = folder_row(
            io_lay,
            _strip_row_label(tr("ai_cls_output_label")),
            tr("ai_cls_output_placeholder"),
        )
        root.addWidget(self._io_frame)

        # 4. METHOD SELECTOR ROW
        method_row = QHBoxLayout()
        method_row.setSpacing(24)
        
        # 4a. Left Controls
        controls_frame = QFrame()
        controls_frame.setObjectName("controlsFrame")
        controls_lay = QVBoxLayout(controls_frame)
        controls_lay.setContentsMargins(20, 20, 20, 20)
        controls_lay.setSpacing(16)
        
        # Segmented Buttons (Small)
        seg_row = QHBoxLayout()
        self._seg_lbl = QLabel(tr("ai_cls_method"))
        seg_row.addWidget(self._seg_lbl)

        self.seg_btn_rule = QPushButton(tr("ai_cls_method_rule"))
        self.seg_btn_excel = QPushButton(tr("ai_cls_method_excel"))
        self.seg_btn_ai = QPushButton(tr("ai_cls_method_ai"))
        for b in [self.seg_btn_rule, self.seg_btn_excel, self.seg_btn_ai]:
            b.setCheckable(True)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            seg_row.addWidget(b)
        seg_row.addStretch()
        
        # Operation Radio Buttons
        op_row = QHBoxLayout()
        self._op_lbl = QLabel(tr("ai_cls_operation_mode"))
        op_row.addWidget(self._op_lbl)

        self.radio_copy = QRadioButton(tr("ai_cls_mode_copy"))
        self.radio_copy.setChecked(True)
        self.radio_move = QRadioButton(tr("ai_cls_mode_move"))
        self.radio_sim = QRadioButton(tr("ai_cls_mode_simulate"))
        for r in [self.radio_copy, self.radio_move, self.radio_sim]:
            r.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            op_row.addWidget(r)
        
        self.op_btn_group = QButtonGroup()
        self.op_btn_group.addButton(self.radio_copy, 0)
        self.op_btn_group.addButton(self.radio_move, 1)
        self.op_btn_group.addButton(self.radio_sim, 2)
        
        self.radio_sim.toggled.connect(self._sync_dry_run_from_radio)
        op_row.addStretch()

        def _remember_real_op(*_: object) -> None:
            if self.radio_copy.isChecked():
                self._last_real_op = "copy"
            elif self.radio_move.isChecked():
                self._last_real_op = "move"

        self.radio_copy.toggled.connect(_remember_real_op)
        self.radio_move.toggled.connect(_remember_real_op)

        # Dry-run checkbox
        self._dry_run_chk = QCheckBox(tr("ai_cls_dry_run"))
        self._dry_run_chk.setChecked(True)
        self._dry_run_chk.toggled.connect(self._sync_radio_from_dry_run)
        
        controls_lay.addLayout(seg_row)
        controls_lay.addLayout(op_row)
        controls_lay.addWidget(self._dry_run_chk)
        method_row.addWidget(controls_frame, 3)

        # 4b. Right Big Cards
        cards_lay = QHBoxLayout()
        cards_lay.setSpacing(12)
        
        self.card_rule = QFrame()
        self.card_excel = QFrame()
        self.card_ai = QFrame()
        
        self._setup_card(self.card_rule, tr("ai_cls_method_rule"), SVG_ICONS["flowchart"])
        self._setup_card(self.card_excel, tr("ai_cls_method_excel"), SVG_ICONS["excel"])
        self._setup_card(self.card_ai, tr("ai_cls_method_ai"), SVG_ICONS["atom"])
        
        cards_lay.addWidget(self.card_rule)
        cards_lay.addWidget(self.card_excel)
        cards_lay.addWidget(self.card_ai)
        method_row.addLayout(cards_lay, 4)
        
        root.addLayout(method_row)

        # Signal connections for Method Sync
        self.seg_btn_rule.clicked.connect(lambda: self._set_method_index(0))
        self.seg_btn_excel.clicked.connect(lambda: self._set_method_index(1))
        self.seg_btn_ai.clicked.connect(lambda: self._set_method_index(2))

        # 5. METHOD STACKED WIDGET
        self._method_stack = QStackedWidget()
        self._rule_page = self._build_rule_page()
        self._excel_page = self._build_excel_page()
        self._ai_page = self._build_ai_page()
        self._method_stack.addWidget(self._rule_page)
        self._method_stack.addWidget(self._excel_page)
        self._method_stack.addWidget(self._ai_page)
        self._method_stack.setObjectName("methodStack")
        root.addWidget(self._method_stack)

        # 6. EXECUTION AREA
        self._exec_frame = QFrame()
        self._exec_frame.setObjectName("execFrame")
        exec_lay = QVBoxLayout(self._exec_frame)
        exec_lay.setContentsMargins(20, 20, 20, 20)
        exec_lay.setSpacing(16)
        
        self._lbl_start = QLabel(tr("start"))
        exec_lay.addWidget(self._lbl_start)

        btn_row = QHBoxLayout()
        self._start_btn = QPushButton(tr("ai_cls_start"))
        self._start_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._cancel_btn = QPushButton(tr("cancel"))
        self._cancel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._cancel_btn.setEnabled(False)
        self._start_btn.clicked.connect(self._start)
        self._cancel_btn.clicked.connect(self._cancel)
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._cancel_btn)
        btn_row.addStretch()
        exec_lay.addLayout(btn_row)

        prog_row = QHBoxLayout()
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setTextVisible(False)
        self._prog_label = QLabel("0%")
        self._prog_label.setFixedWidth(40)
        prog_row.addWidget(self._progress, 1)
        prog_row.addWidget(self._prog_label)
        exec_lay.addLayout(prog_row)

        self._log_lbl = QLabel(tr("analyzer_log_title"))
        self._log = LogPanel()
        exec_lay.addWidget(self._log_lbl)
        exec_lay.addWidget(self._log, 1)
        
        root.addWidget(self._exec_frame, 1)

        register_theme_refresh_callback(self._refresh_theme)
        register_language_change_callback(self._refresh_labels)
        self._set_method_index(0)  # default Rule based
        self._refresh_theme()
        self._refresh_labels()

    def _setup_card(self, frame: QFrame, title: str, svg_data: str):
        frame.setObjectName("methodCard")
        frame.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        frame.mousePressEvent = lambda e, f=frame: self._on_card_clicked(f)
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(16, 16, 16, 16)
        
        text_lbl = QLabel(title)
        text_lbl.setObjectName("cardTitle")
        frame._title_lbl = text_lbl  # type: ignore[attr-defined]

        icon = create_svg_widget(svg_data, 32, 32)

        lay.addWidget(text_lbl)
        lay.addStretch()
        lay.addWidget(icon)

    def _on_card_clicked(self, frame: QFrame):
        if frame == self.card_rule:
            self._set_method_index(0)
        elif frame == self.card_excel:
            self._set_method_index(1)
        elif frame == self.card_ai:
            if not self._is_ai_model_cached():
                QMessageBox.information(
                    self,
                    tr("info_title"),
                    tr("model_not_cached_hint"),
                )
                return
            self._set_method_index(2)

    def _set_method_index(self, idx: int):
        self._method_stack.setCurrentIndex(idx)
        # Update Segmented Buttons
        self.seg_btn_rule.setChecked(idx == 0)
        self.seg_btn_excel.setChecked(idx == 1)
        self.seg_btn_ai.setChecked(idx == 2)
        
        # Update Big Cards styling via property
        self.card_rule.setProperty("selected", idx == 0)
        self.card_excel.setProperty("selected", idx == 1)
        self.card_ai.setProperty("selected", idx == 2)
        
        for c in [self.card_rule, self.card_excel, self.card_ai]:
            c.style().unpolish(c)
            c.style().polish(c)

    def _sync_dry_run_from_radio(self, checked: bool):
        self._dry_run_chk.blockSignals(True)
        if checked:
            self._dry_run_chk.setChecked(True)
        else:
            self._dry_run_chk.setChecked(False)
            self.radio_copy.blockSignals(True)
            self.radio_move.blockSignals(True)
            if self._last_real_op == "move":
                self.radio_move.setChecked(True)
            else:
                self.radio_copy.setChecked(True)
            self.radio_copy.blockSignals(False)
            self.radio_move.blockSignals(False)
        self._dry_run_chk.blockSignals(False)

    def _sync_radio_from_dry_run(self, checked: bool):
        self.radio_sim.blockSignals(True)
        self.radio_copy.blockSignals(True)
        self.radio_move.blockSignals(True)
        if checked:
            self.radio_sim.setChecked(True)
        else:
            self.radio_sim.setChecked(False)
            if self._last_real_op == "move":
                self.radio_move.setChecked(True)
            else:
                self.radio_copy.setChecked(True)
        self.radio_sim.blockSignals(False)
        self.radio_copy.blockSignals(False)
        self.radio_move.blockSignals(False)

    def _build_rule_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(16)
        
        self._rule_hint = QLabel(tr("ai_cls_rule_hint"))
        self._rule_hint.setObjectName("panelSubHint")
        self._rule_hint.setStyleSheet(
            "color: #94a3b8; font-size: 13px; background: transparent; border: none;"
        )
        lay.addWidget(self._rule_hint)

        self._rule_rows_wrap = QWidget()
        self._rule_rows_lay = QVBoxLayout(self._rule_rows_wrap)
        self._rule_rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rule_rows_lay.setSpacing(12)
        lay.addWidget(self._rule_rows_wrap)

        add_row = QHBoxLayout()
        self._add_rule_btn = QPushButton(tr("ai_cls_add_rule"))
        self._add_rule_btn.setObjectName("addRuleBtn")
        self._add_rule_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._add_rule_btn.clicked.connect(self._add_classification_rule_row)
        add_row.addWidget(self._add_rule_btn)
        add_row.addStretch()
        lay.addLayout(add_row)

        self._fallback_label = QLineEdit()
        self._fallback_label.setPlaceholderText(tr("ai_cls_fallback_placeholder"))
        self._fallback_label.setText("unclassified")
        lay.addWidget(self._fallback_label)

        self._add_classification_rule_row()
        return w

    def _add_classification_rule_row(self) -> None:
        row = AiClsRuleRow(self._remove_classification_rule_row)
        self._cls_rule_rows.append(row)
        self._rule_rows_lay.addWidget(row)

    def _remove_classification_rule_row(self, row: AiClsRuleRow) -> None:
        if row not in self._cls_rule_rows:
            return
        if len(self._cls_rule_rows) <= 1:
            row.apply_spec(RuleSpec(pattern="", target="", is_regex=False))
            return
        self._rule_rows_lay.removeWidget(row)
        self._cls_rule_rows.remove(row)
        row.deleteLater()

    def _rule_lines_from_rows(self) -> str:
        lines: list[str] = []
        for row in self._cls_rule_rows:
            p, f, rx = row.values()
            if not f or not p:
                continue
            pat = f"re:{p}" if rx else p
            lines.append(f"{pat} => {f}")
        return "\n".join(lines)

    def _load_rule_rows_from_text(self, raw: str) -> None:
        specs = parse_rule_lines(raw or "")
        for row in list(self._cls_rule_rows):
            self._rule_rows_lay.removeWidget(row)
            row.deleteLater()
        self._cls_rule_rows.clear()
        for sp in specs:
            row = AiClsRuleRow(self._remove_classification_rule_row)
            row.apply_spec(sp)
            self._cls_rule_rows.append(row)
            self._rule_rows_lay.addWidget(row)
        if not self._cls_rule_rows:
            self._add_classification_rule_row()

    def _update_ai_label_counter(self) -> None:
        total = len(self._cls_label_rows)
        filled = sum(1 for r in self._cls_label_rows if r.text())
        if hasattr(self, "_ai_label_counter_lbl"):
            self._ai_label_counter_lbl.setText(
                tr("ai_cls_label_counter").format(filled=filled, total=total)
            )

    def _add_ai_label_row(self) -> None:
        if len(self._cls_label_rows) >= MAX_SIGLIP_ZERO_SHOT_LABELS:
            return
        row = AiClsLabelRow(self._remove_ai_label_row, on_text_changed=self._update_ai_label_counter)
        self._cls_label_rows.append(row)
        self._ai_label_rows_lay.addWidget(row)
        self._update_ai_label_counter()

    def _remove_ai_label_row(self, row: AiClsLabelRow) -> None:
        if row not in self._cls_label_rows:
            return
        if len(self._cls_label_rows) <= 1:
            row.set_text("")
            self._update_ai_label_counter()
            return
        self._ai_label_rows_lay.removeWidget(row)
        self._cls_label_rows.remove(row)
        row.deleteLater()
        self._update_ai_label_counter()

    def _ai_labels_from_rows(self) -> str:
        parts: list[str] = []
        for row in self._cls_label_rows:
            t = row.text()
            if t:
                parts.append(t)
        return ",".join(parts)

    def _load_ai_label_rows_from_string(self, raw: str) -> None:
        labels = parse_ai_labels(raw or "")
        for row in list(self._cls_label_rows):
            self._ai_label_rows_lay.removeWidget(row)
            row.deleteLater()
        self._cls_label_rows.clear()
        for lab in labels:
            row = AiClsLabelRow(self._remove_ai_label_row, on_text_changed=self._update_ai_label_counter)
            row.set_text(lab)
            self._cls_label_rows.append(row)
            self._ai_label_rows_lay.addWidget(row)
        if not self._cls_label_rows:
            self._add_ai_label_row()
        self._update_ai_label_counter()

    def _build_excel_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(16)
        
        self._excel_hint_lbl = QLabel(tr("ai_cls_excel_page_hint"))
        self._excel_hint_lbl.setObjectName("panelSubHint")
        self._excel_hint_lbl.setStyleSheet(
            "font-size: 13px; color: #94a3b8; background: transparent; border: none;"
        )
        lay.addWidget(self._excel_hint_lbl)

        self._excel_file = file_row(lay, tr("ai_cls_excel_file"), tr("ai_cls_excel_file_placeholder"))
        self._excel_sheet = QLineEdit()
        self._excel_sheet.setPlaceholderText(tr("ai_cls_excel_sheet_placeholder"))
        self._excel_key_col = QLineEdit()
        self._excel_key_col.setPlaceholderText(tr("ai_cls_excel_key_col_placeholder"))
        self._excel_key_col.setText("filename")
        self._excel_label_col = QLineEdit()
        self._excel_label_col.setPlaceholderText(tr("ai_cls_excel_label_col_placeholder"))
        self._excel_label_col.setText("label")
        lay.addWidget(self._excel_sheet)
        lay.addWidget(self._excel_key_col)
        lay.addWidget(self._excel_label_col)
        lay.addStretch()
        return w

    def _build_ai_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(16)
        
        self._ai_hint_lbl = QLabel(tr("ai_cls_ai_labels_hint"))
        self._ai_hint_lbl.setObjectName("panelSubHint")
        self._ai_hint_lbl.setStyleSheet(
            "font-size: 13px; color: #94a3b8; background: transparent; border: none;"
        )
        lay.addWidget(self._ai_hint_lbl)

        self._ai_label_rows_wrap = QWidget()
        self._ai_label_rows_lay = QVBoxLayout(self._ai_label_rows_wrap)
        self._ai_label_rows_lay.setContentsMargins(0, 0, 0, 0)
        self._ai_label_rows_lay.setSpacing(12)
        lay.addWidget(self._ai_label_rows_wrap)

        add_lay = QHBoxLayout()
        self._add_label_btn = QPushButton(tr("ai_cls_add_label"))
        self._add_label_btn.setObjectName("addRuleBtn")
        self._add_label_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._add_label_btn.clicked.connect(self._add_ai_label_row)
        add_lay.addWidget(self._add_label_btn)

        self._ai_label_counter_lbl = QLabel()
        self._ai_label_counter_lbl.setStyleSheet(
            f"color: {PALETTE.get('text_secondary', '#94A3B8')}; font-size: 12px;"
        )
        add_lay.addWidget(self._ai_label_counter_lbl)
        add_lay.addStretch()
        lay.addLayout(add_lay)

        self._add_ai_label_row()

        thr_row = QHBoxLayout()
        self._ai_thr_lbl = QLabel(tr("ai_cls_decision_threshold_label"))
        self._ai_threshold_spin = QDoubleSpinBox()
        self._ai_threshold_spin.setRange(0.0, 1.0)
        self._ai_threshold_spin.setSingleStep(0.05)
        self._ai_threshold_spin.setDecimals(2)
        self._ai_threshold_spin.setValue(0.0)
        thr_row.addWidget(self._ai_thr_lbl)
        thr_row.addWidget(self._ai_threshold_spin, 1)
        lay.addLayout(thr_row)
        return w

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            self._mode = FileMode.BATCH if mode == 0 else FileMode.SINGLE
        else:
            self._mode = mode
        self._input_batch.setVisible(self._mode == FileMode.BATCH)
        self._input_single.setVisible(self._mode == FileMode.SINGLE)

    def get_params(self) -> dict:
        idx = self._method_stack.currentIndex()
        method = ["rule", "excel", "ai"][idx]
        if self.radio_sim.isChecked():
            op = self._last_real_op
        else:
            op = "move" if self.radio_move.isChecked() else "copy"
        return {
            "mode": file_mode_to_json(self._mode),
            "method": method,
            "operation_mode": op,
            "dry_run": bool(self._dry_run_chk.isChecked()),
            "rule_lines": self._rule_lines_from_rows(),
            "fallback_label": self._fallback_label.text().strip(),
            "excel_path": self._excel_file.text().strip(),
            "excel_sheet": self._excel_sheet.text().strip(),
            "excel_key_col": self._excel_key_col.text().strip(),
            "excel_label_col": self._excel_label_col.text().strip(),
            "ai_labels": self._ai_labels_from_rows(),
            "ai_decision_threshold": float(self._ai_threshold_spin.value()),
        }

    def set_params(self, p: dict) -> None:
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p.get("mode")))
        if "operation_mode" in p or "dry_run" in p:
            self.radio_sim.blockSignals(True)
            self.radio_copy.blockSignals(True)
            self.radio_move.blockSignals(True)
            self._dry_run_chk.blockSignals(True)
            try:
                if "operation_mode" in p:
                    om = str(p.get("operation_mode") or "copy").strip().lower()
                    self._last_real_op = "move" if om == "move" else "copy"
                if "dry_run" in p:
                    dr = bool(p.get("dry_run"))
                    self._dry_run_chk.setChecked(dr)
                    if dr:
                        self.radio_sim.setChecked(True)
                    else:
                        self.radio_sim.setChecked(False)
                        if self._last_real_op == "move":
                            self.radio_move.setChecked(True)
                        else:
                            self.radio_copy.setChecked(True)
                elif "operation_mode" in p:
                    if self._dry_run_chk.isChecked():
                        self.radio_sim.setChecked(True)
                    else:
                        self.radio_sim.setChecked(False)
                        if self._last_real_op == "move":
                            self.radio_move.setChecked(True)
                        else:
                            self.radio_copy.setChecked(True)
            finally:
                self.radio_sim.blockSignals(False)
                self.radio_copy.blockSignals(False)
                self.radio_move.blockSignals(False)
                self._dry_run_chk.blockSignals(False)
        if "excel_path" in p and hasattr(self, "_excel_file"):
            self._excel_file.setText(str(p.get("excel_path") or ""))
        if "excel_sheet" in p and hasattr(self, "_excel_sheet"):
            self._excel_sheet.setText(str(p.get("excel_sheet") or ""))
        if "excel_key_col" in p and hasattr(self, "_excel_key_col"):
            self._excel_key_col.setText(str(p.get("excel_key_col") or ""))
        if "excel_label_col" in p and hasattr(self, "_excel_label_col"):
            self._excel_label_col.setText(str(p.get("excel_label_col") or ""))
        if "rule_lines" in p:
            self._load_rule_rows_from_text(str(p.get("rule_lines") or ""))
        if "fallback_label" in p and hasattr(self, "_fallback_label"):
            self._fallback_label.setText(str(p.get("fallback_label") or ""))
        if "ai_decision_threshold" in p and hasattr(self, "_ai_threshold_spin"):
            try:
                v = float(p.get("ai_decision_threshold", 0.0))
                self._ai_threshold_spin.setValue(max(0.0, min(1.0, v)))
            except (TypeError, ValueError):
                pass
        if "ai_labels" in p and hasattr(self, "_ai_label_rows_lay"):
            self._load_ai_label_rows_from_string(str(p.get("ai_labels") or ""))
        if "method" in p:
            m = str(p.get("method") or "rule").strip().lower()
            midx = {"rule": 0, "excel": 1, "ai": 2}.get(m, 0)
            self._set_method_index(midx)

    def _start(self):
        if self._runner.is_running():
            return
        input_path = (
            self._input_batch.text().strip()
            if self._mode == FileMode.BATCH
            else self._input_single.text().strip()
        )
        output_path = self._output_edit.text().strip()
        if not input_path:
            QMessageBox.warning(self, tr("warning_title"), tr("ai_cls_select_input"))
            return
        if not output_path:
            QMessageBox.warning(self, tr("warning_title"), tr("ai_cls_select_output"))
            return

        params = self.get_params()
        if params.get("method") == "excel" and not params.get("excel_path"):
            QMessageBox.warning(self, tr("warning_title"), tr("ai_cls_select_excel"))
            return
        if params.get("method") == "ai" and not params.get("ai_labels"):
            QMessageBox.warning(self, tr("warning_title"), tr("ai_cls_enter_ai_labels"))
            return
        if params.get("method") == "ai":
            labels = [r.text() for r in self._cls_label_rows if r.text()]
            empty_count = len(self._cls_label_rows) - len(labels)
            if empty_count > 0:
                self._log.append_log(
                    tr("ai_cls_empty_rows_skipped").format(count=empty_count), "warn"
                )
        params["input_dir"] = input_path if self._mode == FileMode.BATCH else str(Path(input_path).parent)
        params["output_dir"] = output_path

        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._log.clear_log()
        self._set_running(True)

        self._last_input_path = input_path
        self._worker = AiClassificationWorker(params)
        self._runner.start(
            self._worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_thread_finished,
        )
        event_bus.publish("worker.started", {"panel": "ai_classification"})

    def _cancel(self):
        self._runner.cancel_and_wait()
        self._set_running(False)
        event_bus.publish("worker.cancelled", {"panel": "ai_classification"})

    def _bind_worker_signals(self, worker: AiClassificationWorker):
        worker.progress.connect(self._on_progress)
        worker.log_message.connect(self._on_log)
        worker.error.connect(self._on_error)
        worker.finished.connect(self._on_finished)

    def _on_thread_finished(self):
        # worker.finished olayı _on_finished içinde metriklerle yayınlanır.
        pass

    def _on_progress(self, pct: int):
        self._progress.setValue(int(pct))
        self._prog_label.setText(f"{int(pct)}%")

    def _on_log(self, msg: str, level: str):
        self._log.append_log(msg, level)

    def _on_error(self, err: str):
        self._log.append_log(err, "err")

    def _on_finished(self, result: dict):
        self._set_running(False)
        event_bus.publish(
            "worker.finished",
            {
                "panel": "ai_classification",
                "processed": int(result.get("processed", 0) or 0),
                "total": int(result.get("total", 0) or 0),
                "errors": int(result.get("errors", 0) or 0),
                "error": None if bool(result.get("ok", False)) else "worker_failed",
                "bytes_input": measure_input_bytes(getattr(self, "_last_input_path", None)),
            },
        )
        if result.get("ok"):
            self._log.append_log(tr("ai_cls_finished").format(count=result.get("processed", 0)), "ok")
        else:
            self._log.append_log(
                tr("ai_cls_finished_with_errors").format(
                    processed=result.get("processed", 0),
                    total=result.get("total", 0),
                    errors=result.get("errors", 0),
                ),
                "warn",
            )

    def _set_running(self, running: bool):
        self._start_btn.setEnabled(not running)
        self._cancel_btn.setEnabled(running)

    def _style_form_controls(self) -> None:
        bg_deep = PALETTE.get("bg_deep", "#11121a")
        bg_card = PALETTE.get("bg_card", "#1a1e2f")
        border = PALETTE.get("border", "#292e42")
        accent = PALETTE.get("accent_blue", "#3b82f6")
        
        label_style = f"color: {PALETTE['text_secondary']}; font-size: 13px; font-weight: 600;"
        input_style = (
            f"QLineEdit, QDoubleSpinBox {{"
            f"background-color: {bg_deep};"
            f"color: {PALETTE['text_primary']};"
            f"border: 1px solid {border};"
            "border-radius: 8px; padding: 10px 14px; font-size: 13px;}"
            f"QLineEdit:focus, QDoubleSpinBox:focus {{ border: 1px solid {accent}; background-color: {bg_card}; }}"
        )
        
        skip = {
            self._hdr,
            self._subhdr,
            getattr(self, "_prog_label", None),
            getattr(self, "_rule_hint", None),
            getattr(self, "_excel_hint_lbl", None),
            getattr(self, "_ai_hint_lbl", None),
        }
        for w in self.findChildren(QLabel):
            if w in skip or w.objectName() in ("cardTitle", "panelSubHint"):
                continue
            if w.styleSheet():
                continue
            w.setStyleSheet(label_style)
            
        for cls in (QDoubleSpinBox, QLineEdit):
            for w in self.findChildren(cls):
                parent = w.parentWidget()
                if parent and isinstance(parent, AiClsLabelRow):
                    continue
                w.setStyleSheet(input_style)
                
        self._dry_run_chk.setStyleSheet(f"color: {PALETTE['text_primary']}; font-size: 13px; font-weight: 500; margin-top: 8px;")
        
        for r in [self.radio_copy, self.radio_move, self.radio_sim]:
            r.setStyleSheet(f"color: {PALETTE['text_primary']}; font-size: 13px; font-weight: 500;")

    def _refresh_theme(self):
        bg_deep = PALETTE.get("bg_deep", "#11121a")
        bg_card = PALETTE.get("bg_card", "#1a1e2f")
        border = PALETTE.get("border", "#292e42")
        accent = PALETTE.get("accent_blue", "#3b82f6")
        
        self._hdr.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {PALETTE['text_primary']}; "
            "background: transparent; border: none; padding: 2px 0 6px 0;"
        )
        self._subhdr.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 13px; background: transparent; border: none;")
        
        frame_style = f"QFrame#ioFrame, QFrame#controlsFrame, QFrame#execFrame, QStackedWidget#methodStack {{ background-color: {bg_card}; border-radius: 12px; border: 1px solid {border}; }}"
        self._io_frame.setStyleSheet(frame_style)
        controls_frame = self.findChild(QFrame, "controlsFrame")
        if controls_frame:
            controls_frame.setStyleSheet(frame_style)
        self._exec_frame.setStyleSheet(frame_style)
        self._method_stack.setStyleSheet(frame_style)
        
        # Segmented Buttons
        def _seg_qss(radius_left: bool = False, radius_right: bool = False) -> str:
            r_tl = "6px" if radius_left  else "0px"
            r_bl = "6px" if radius_left  else "0px"
            r_tr = "6px" if radius_right else "0px"
            r_br = "6px" if radius_right else "0px"
            return (
                f"QPushButton {{ background: {bg_deep}; color: {PALETTE['text_secondary']};"
                f" border: 1px solid {border}; padding: 6px 12px; font-size: 12px;"
                f" font-weight: bold;"
                f" border-top-left-radius: {r_tl}; border-bottom-left-radius: {r_bl};"
                f" border-top-right-radius: {r_tr}; border-bottom-right-radius: {r_br}; }}"
                f"QPushButton:checked {{ background: {accent}; color: white; border: 1px solid {accent}; }}"
            )
        self.seg_btn_rule.setStyleSheet(_seg_qss(radius_left=True))
        self.seg_btn_excel.setStyleSheet(_seg_qss())
        self.seg_btn_ai.setStyleSheet(_seg_qss(radius_right=True))
        
        # Big Cards
        card_style = (
            "QFrame#methodCard {"
            f"background-color: {bg_deep};"
            f"border: 1px solid {border};"
            "border-radius: 12px;"
            "}"
            "QFrame#methodCard[selected=\"true\"] {"
            f"background-color: {bg_card};"
            f"border: 2px solid {accent};"
            "}"
        )
        for c in [self.card_rule, self.card_excel, self.card_ai]:
            c.setStyleSheet(card_style)
            lbl = c.findChild(QLabel, "cardTitle")
            if lbl:
                if c.property("selected"):
                    lbl.setStyleSheet(f"color: {PALETTE['text_primary']}; font-size: 16px; font-weight: bold; background: transparent; border: none;")
                else:
                    lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 16px; font-weight: bold; background: transparent; border: none;")
        
        # Start Buttons
        self._start_btn.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {PALETTE.get('accent_purple', accent)}, stop:1 {PALETTE.get('accent_magenta', accent)}); color: white; font-weight: bold; font-size: 14px; border-radius: 8px; padding: 12px 24px; }}"
            f"QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {PALETTE.get('accent_pink', accent)}); }}"
            f"QPushButton:disabled {{ background: {bg_deep}; color: {PALETTE['text_dim']}; border: none; }}"
        )
        self._cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {bg_deep}; color: {PALETTE.get('error', '#f87171')}; border: none; border-radius: 8px; padding: 12px 24px; font-weight: bold; }}"
            f"QPushButton:hover {{ background: {PALETTE.get('error', '#f87171')}; color: white; }}"
            f"QPushButton:disabled {{ background: transparent; color: {PALETTE['text_dim']}; }}"
        )
        
        # Add Rule Buttons & Delete Buttons
        add_btn_style = (
            f"QPushButton#addRuleBtn {{ background: transparent; color: {PALETTE['text_primary']}; border: 1px solid {border}; border-radius: 8px; padding: 8px 16px; font-size: 13px; font-weight: bold; }}"
            f"QPushButton#addRuleBtn:hover {{ background: {bg_deep}; }}"
        )
        if hasattr(self, "_add_rule_btn"):
            self._add_rule_btn.setStyleSheet(add_btn_style)
        if hasattr(self, "_add_label_btn"):
            self._add_label_btn.setStyleSheet(add_btn_style)
        
        # Progress Bar (Thin line)
        self._progress.setStyleSheet(
            f"QProgressBar {{ background-color: {bg_deep}; border: none; border-radius: 2px; text-align: right; color: transparent; height: 4px; }}"
            f"QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {accent}, stop:1 {PALETTE.get('accent_purple', accent)}); border-radius: 2px; }}"
        )
        self._prog_label.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-weight: bold; font-size: 12px;")
        for row in self._cls_rule_rows:
            row.apply_theme()
        for row in self._cls_label_rows:
            row.apply_theme()
        
        self._style_form_controls()

    def _refresh_labels(self) -> None:
        self._hdr.setText(tr("ai_cls_title"))
        self._subhdr.setText(tr("ai_cls_method_blocks_hint"))
        self._input_batch.setLabel(_strip_row_label(tr("ai_cls_input_folder")))
        self._input_batch.setPlaceholderText(tr("placeholder_input_folder"))
        self._input_single.setLabel(_strip_row_label(tr("ai_cls_input_file")))
        self._input_single.setPlaceholderText(tr("placeholder_input_file"))
        self._output_edit.setLabel(_strip_row_label(tr("ai_cls_output_label")))
        self._output_edit.setPlaceholderText(tr("ai_cls_output_placeholder"))
        self._seg_lbl.setText(tr("ai_cls_method"))
        self.seg_btn_rule.setText(tr("ai_cls_method_rule"))
        self.seg_btn_excel.setText(tr("ai_cls_method_excel"))
        self.seg_btn_ai.setText(tr("ai_cls_method_ai"))
        self._op_lbl.setText(tr("ai_cls_operation_mode"))
        self.radio_copy.setText(tr("ai_cls_mode_copy"))
        self.radio_move.setText(tr("ai_cls_mode_move"))
        self.radio_sim.setText(tr("ai_cls_mode_simulate"))
        self._dry_run_chk.setText(tr("ai_cls_dry_run"))
        self._lbl_start.setText(tr("start"))
        self._start_btn.setText(tr("ai_cls_start"))
        self._cancel_btn.setText(tr("cancel"))
        self._log_lbl.setText(tr("analyzer_log_title"))
        self._add_rule_btn.setText(tr("ai_cls_add_rule"))
        self._add_label_btn.setText(tr("ai_cls_add_label"))
        self._rule_hint.setText(tr("ai_cls_rule_hint"))
        self._excel_hint_lbl.setText(tr("ai_cls_excel_page_hint"))
        self._ai_hint_lbl.setText(tr("ai_cls_ai_labels_hint"))
        self._ai_thr_lbl.setText(tr("ai_cls_decision_threshold_label"))
        if hasattr(self.card_rule, "_title_lbl"):
            self.card_rule._title_lbl.setText(tr("ai_cls_method_rule"))  # type: ignore[attr-defined]
        if hasattr(self.card_excel, "_title_lbl"):
            self.card_excel._title_lbl.setText(tr("ai_cls_method_excel"))  # type: ignore[attr-defined]
        if hasattr(self.card_ai, "_title_lbl"):
            self.card_ai._title_lbl.setText(tr("ai_cls_method_ai"))  # type: ignore[attr-defined]
        for row in self._cls_rule_rows:
            row.refresh_labels()
        for row in self._cls_label_rows:
            row.refresh_labels()
        if hasattr(self, "_preset_block") and hasattr(self._preset_block, "refresh_labels"):
            self._preset_block.refresh_labels()
        self._update_ai_label_counter()

    def _is_ai_model_cached(self) -> bool:
        return model_cache_dir_for(vision_siglip_model_id()).exists()
