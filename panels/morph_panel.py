from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QRect
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from application.services.profile_service import measure_input_bytes
from infrastructure.events import event_bus
from infrastructure.runtime import WorkerRunner
from utils.translations import register_language_change_callback, tr
from utils.ui_components import (
    BatchSingleMode,
    build_intersect_groupbox_qss,
    Divider,
    LogPanel,
    PALETTE,
    PanelShell,
    PresetBlock,
    SectionGroup,
    StyledButton,
    file_row,
    folder_row,
    stylesheet_palette_snapshot,
)
from workers.batch_morph_worker import BatchMorphWorker
from workers.dynamic_morph_worker import DynamicMorphWorker
from workers.static_morph_worker import StaticMorphWorker

class _PointPreviewCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self._manual = False
        self._source_path = ""
        self._source: QPixmap | None = None
        self._points: list[QPoint] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        self._title = QLabel(title)
        self._state = QLabel(tr("morph_preview_hint"))
        self._state.setWordWrap(True)
        self._canvas = QLabel()
        self._canvas.setMinimumHeight(260)
        self._canvas.setMaximumHeight(400)
        self._canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._canvas.setScaledContents(False)
        self._canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas.mousePressEvent = self._on_mouse_press

        lay.addWidget(self._title)
        lay.addWidget(self._state)
        lay.addWidget(self._canvas, 1)
        self._apply_theme()

    def _apply_theme(self) -> None:
        border = PALETTE.get("glass_border_soft", PALETTE.get("border", "#334155"))
        bg = PALETTE.get("glass_surface_1", PALETTE.get("bg_card", "#1f2937"))
        self.setStyleSheet(
            f"background:{bg};"
            f"border:1.5px solid {border};"
            "border-radius:12px;"
        )
        self._title.setStyleSheet(
            f"font-size:12px;font-weight:700;color:{PALETTE.get('text_primary', '#e5e7eb')};"
            "background:transparent;border:none;"
        )
        self._state.setStyleSheet(
            f"font-size:11px;color:{PALETTE.get('text_secondary', '#94a3b8')};"
            "background:transparent;border:none;"
        )
        self._canvas.setStyleSheet(
            f"background:{PALETTE.get('bg_panel', '#111827')};"
            f"border:1px dashed {border};border-radius:10px;"
        )

    def set_manual(self, enabled: bool) -> None:
        self._manual = bool(enabled)
        self._state.setText(
            tr("morph_manual_hint") if self._manual else tr("morph_preview_hint")
        )
        self._render()

    def clear_points(self) -> None:
        self._points.clear()
        self._render()

    def points_xy(self) -> list[tuple[int, int]]:
        return [(int(p.x()), int(p.y())) for p in self._points]

    def set_image_path(self, path: str) -> None:
        self._source_path = str(path or "").strip()
        self._source = QPixmap(self._source_path) if self._source_path else None
        self._render()

    def _image_target_rect(self):
        rect = self._canvas.rect()
        if self._source is None or self._source.isNull():
            return rect
        scaled = self._source.scaled(
            rect.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        return QRect(
            (rect.width() - scaled.width()) // 2,
            (rect.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )

    def _on_mouse_press(self, event):
        if not self._manual or self._source is None or self._source.isNull():
            return
        pos = event.position().toPoint()
        draw_rect = self._image_target_rect()
        if not draw_rect.contains(pos):
            return
        x = int((pos.x() - draw_rect.left()) * self._source.width() / max(1, draw_rect.width()))
        y = int((pos.y() - draw_rect.top()) * self._source.height() / max(1, draw_rect.height()))
        self._points.append(QPoint(x, y))
        self._render()

    def _render(self) -> None:
        if self._source is None or self._source.isNull():
            self._canvas.setText(tr("morph_no_preview"))
            self._canvas.setPixmap(QPixmap())
            return
        canvas_rect = self._canvas.rect()
        if canvas_rect.width() <= 2 or canvas_rect.height() <= 2:
            return
        out = QPixmap(canvas_rect.size())
        out.fill(Qt.GlobalColor.transparent)
        painter = QPainter(out)
        try:
            scaled = self._source.scaled(
                canvas_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            ox = (canvas_rect.width() - scaled.width()) // 2
            oy = (canvas_rect.height() - scaled.height()) // 2
            painter.drawPixmap(ox, oy, scaled)
            if self._points:
                painter.setPen(QPen(QColor(PALETTE.get("accent_purple", "#a855f7")), 2))
                for idx, p in enumerate(self._points, start=1):
                    sx = ox + int(p.x() * scaled.width() / max(1, self._source.width()))
                    sy = oy + int(p.y() * scaled.height() / max(1, self._source.height()))
                    painter.drawEllipse(QPoint(sx, sy), 4, 4)
                    painter.drawText(sx + 6, sy - 6, str(idx))
        finally:
            painter.end()
        self._canvas.setPixmap(out)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Prevent render loops by checking if size actually changed meaningfully
        if abs(event.size().width() - event.oldSize().width()) > 2 or \
           abs(event.size().height() - event.oldSize().height()) > 2:
            self._render()

class _OverlayPreviewCard(_PointPreviewCard):
    def __init__(self, title: str, parent=None):
        super().__init__(title, parent)
        self._overlay: QPixmap | None = None

    def set_overlay_path(self, path: str) -> None:
        raw = str(path or "").strip()
        self._overlay = QPixmap(raw) if raw else None
        self._render()

    def _render(self) -> None:
        if self._source is None or self._source.isNull():
            return super()._render()
        canvas_rect = self._canvas.rect()
        if canvas_rect.width() <= 2 or canvas_rect.height() <= 2:
            return
        out = QPixmap(canvas_rect.size())
        out.fill(Qt.GlobalColor.transparent)
        painter = QPainter(out)
        try:
            base = self._source.scaled(
                canvas_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            ox = (canvas_rect.width() - base.width()) // 2
            oy = (canvas_rect.height() - base.height()) // 2
            painter.drawPixmap(ox, oy, base)
            if self._overlay is not None and not self._overlay.isNull():
                ov = self._overlay.scaled(
                    base.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                painter.setOpacity(0.45)
                painter.drawPixmap(ox, oy, ov)
                painter.setOpacity(1.0)
            if self._points:
                painter.setPen(QPen(QColor(PALETTE.get("accent_purple", "#a855f7")), 2))
                for idx, p in enumerate(self._points, start=1):
                    sx = ox + int(p.x() * base.width() / max(1, self._source.width()))
                    sy = oy + int(p.y() * base.height() / max(1, self._source.height()))
                    painter.drawEllipse(QPoint(sx, sy), 4, 4)
                    painter.drawText(sx + 6, sy - 6, str(idx))
        finally:
            painter.end()
        self._canvas.setPixmap(out)

class MorphPanel(PanelShell):
    _GAP_OUTER = 18
    _GAP_INNER = 10
    _CARD_MARGIN = (14, 14, 14, 14)
    _ROW_MIN_HEIGHT = 38

    def __init__(self, parent=None):
        super().__init__(scroll=True, show_title=False, parent=parent)
        self._runner = WorkerRunner(self)
        self._worker = None
        self._mode = BatchSingleMode.BATCH

        # PanelShell provides content_layout (QVBoxLayout inside QScrollArea).
        # We use it as _root, matching existing internal builder methods.
        # Remove the default trailing stretch inserted by PanelShell.__init__.
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.spacerItem():
                del item
        self.content_layout.setSpacing(self._GAP_OUTER)
        self.content_layout.setContentsMargins(24, 20, 24, 20)
        self._root = self.content_layout

        self._build_header()
        self._build_preview_area()
        self._build_tabs()
        self._build_execution_area()

        register_language_change_callback(self._refresh_labels)
        self._apply_theme()
        self.set_mode(BatchSingleMode.BATCH)

    def _make_safe_vbox(
        self,
        parent=None,
        *,
        spacing: int | None = None,
        margins: tuple[int, int, int, int] | None = None,
    ) -> QVBoxLayout:
        lay = QVBoxLayout(parent)
        lay.setSpacing(self._GAP_INNER if spacing is None else spacing)
        lay.setContentsMargins(*(self._CARD_MARGIN if margins is None else margins))
        return lay

    def _make_safe_hbox(
        self,
        parent=None,
        *,
        spacing: int | None = None,
        margins: tuple[int, int, int, int] | None = None,
    ) -> QHBoxLayout:
        lay = QHBoxLayout(parent)
        lay.setSpacing(self._GAP_INNER if spacing is None else spacing)
        lay.setContentsMargins(*(self._CARD_MARGIN if margins is None else margins))
        return lay

    def _make_card(self, object_name: str) -> QFrame:
        card = QFrame()
        card.setObjectName(object_name)
        return card

    def _build_header(self) -> None:
        self._hdr = QLabel(tr("morph_title"))
        self._subhdr = QLabel(tr("morph_subtitle"))
        self._root.addWidget(self._hdr)
        self._root.addWidget(self._subhdr)
        self._preset_block = PresetBlock("morph", self.get_params, self.set_params)
        self._root.addLayout(self._preset_block)
        self._root.addWidget(Divider())

    def get_params(self) -> dict:
        return {
            "mode": "single" if self._mode == BatchSingleMode.SINGLE else "batch",
            "active_tab": int(self._tabs.currentIndex()) if hasattr(self, "_tabs") else 0,
            "static": {
                "engine": str(self.st_engine.currentText()),
                "steps": int(self.st_steps.value()),
                "easing": str(self.st_easing.currentText()),
                "align": bool(self.st_align.isChecked()),
                "manual": bool(self.st_manual.isChecked()),
            },
            "dynamic": {
                "engine": str(self.dy_engine.currentText()),
                "fps": int(self.dy_fps.value()),
                "duration_ms": int(self.dy_duration.value()),
                "easing": str(self.dy_easing.currentText()),
                "pingpong": bool(self.dy_pingpong.isChecked()),
                "align": bool(self.dy_align.isChecked()),
                "manual": bool(self.dy_manual.isChecked()),
            },
            "batch": {
                "engine": str(self.bt_engine.currentText()),
                "steps": int(self.bt_steps.value()),
                "easing": str(self.bt_easing.currentText()),
                "align": bool(self.bt_align.isChecked()),
            },
        }

    def set_params(self, p: dict) -> None:
        if not isinstance(p, dict):
            return
        mode_raw = str(p.get("mode", "batch")).strip().lower()
        self.set_mode(BatchSingleMode.SINGLE if mode_raw == "single" else BatchSingleMode.BATCH)
        if "active_tab" in p and hasattr(self, "_tabs"):
            idx = int(p.get("active_tab", 0) or 0)
            self._tabs.setCurrentIndex(max(0, min(self._tabs.count() - 1, idx)))
        st = p.get("static", {}) if isinstance(p.get("static"), dict) else {}
        dy = p.get("dynamic", {}) if isinstance(p.get("dynamic"), dict) else {}
        bt = p.get("batch", {}) if isinstance(p.get("batch"), dict) else {}
        if st:
            self.st_engine.setCurrentText(str(st.get("engine", self.st_engine.currentText())))
            self.st_steps.setValue(int(st.get("steps", self.st_steps.value()) or self.st_steps.value()))
            self.st_easing.setCurrentText(str(st.get("easing", self.st_easing.currentText())))
            self.st_align.setChecked(bool(st.get("align", self.st_align.isChecked())))
            self.st_manual.setChecked(bool(st.get("manual", self.st_manual.isChecked())))
        if dy:
            self.dy_engine.setCurrentText(str(dy.get("engine", self.dy_engine.currentText())))
            self.dy_fps.setValue(int(dy.get("fps", self.dy_fps.value()) or self.dy_fps.value()))
            self.dy_duration.setValue(int(dy.get("duration_ms", self.dy_duration.value()) or self.dy_duration.value()))
            self.dy_easing.setCurrentText(str(dy.get("easing", self.dy_easing.currentText())))
            self.dy_pingpong.setChecked(bool(dy.get("pingpong", self.dy_pingpong.isChecked())))
            self.dy_align.setChecked(bool(dy.get("align", self.dy_align.isChecked())))
            self.dy_manual.setChecked(bool(dy.get("manual", self.dy_manual.isChecked())))
        if bt:
            self.bt_engine.setCurrentText(str(bt.get("engine", self.bt_engine.currentText())))
            self.bt_steps.setValue(int(bt.get("steps", self.bt_steps.value()) or self.bt_steps.value()))
            self.bt_easing.setCurrentText(str(bt.get("easing", self.bt_easing.currentText())))
            self.bt_align.setChecked(bool(bt.get("align", self.bt_align.isChecked())))

    def _build_preview_area(self) -> None:
        self._preview_card = self._make_card("morphPreviewCard")
        lay = self._make_safe_vbox(self._preview_card, spacing=10)
        self._preview_title = QLabel(tr("morph_preview_title"))
        lay.addWidget(self._preview_title)

        self._preview_stack = QStackedWidget()

        static_wrap = QWidget()
        static_lay = self._make_safe_vbox(static_wrap, spacing=0, margins=(0, 0, 0, 0))
        self._preview_static = _OverlayPreviewCard(tr("morph_static_overlay_title"))
        static_lay.addWidget(self._preview_static)

        dynamic_wrap = QWidget()
        dynamic_lay = self._make_safe_vbox(dynamic_wrap, spacing=0, margins=(0, 0, 0, 0))
        split = QSplitter(Qt.Orientation.Horizontal)
        self._preview_dyn_a = _PointPreviewCard(tr("morph_dynamic_preview_a"))
        self._preview_dyn_b = _PointPreviewCard(tr("morph_dynamic_preview_b"))
        split.addWidget(self._preview_dyn_a)
        split.addWidget(self._preview_dyn_b)
        split.setSizes([1, 1])
        dynamic_lay.addWidget(split)

        self._preview_stack.addWidget(static_wrap)
        self._preview_stack.addWidget(dynamic_wrap)
        lay.addWidget(self._preview_stack, 1)
        self._root.addWidget(self._preview_card)

    def _build_tabs(self) -> None:
        self._tabs = QTabWidget()
        self._tab_static = QWidget()
        self._tab_dynamic = QWidget()
        self._tab_batch = QWidget()
        self._tabs.addTab(self._tab_static, tr("morph_tab_static"))
        self._tabs.addTab(self._tab_dynamic, tr("morph_tab_dynamic"))
        self._tabs.addTab(self._tab_batch, tr("morph_tab_batch"))
        self._tabs.currentChanged.connect(self._on_tab_changed)
        self._root.addWidget(self._tabs)

        self._build_static_tab()
        self._build_dynamic_tab()
        self._build_batch_tab()

    def _build_static_tab(self) -> None:
        lay = self._make_safe_vbox(self._tab_static, spacing=self._GAP_OUTER, margins=(0, 0, 0, 0))
        io_grp = SectionGroup(tr("morph_section_io"))
        io_lay = self._make_safe_vbox(io_grp, spacing=8)
        self.st_img_a = file_row(io_lay, tr("morph_label_image_a"), tr("morph_hint_image_a"))
        self.st_img_b = file_row(io_lay, tr("morph_label_image_b"), tr("morph_hint_image_b"))
        self.st_out = folder_row(io_lay, tr("morph_label_output"), tr("morph_hint_output"))
        self.st_img_a.line_edit().textChanged.connect(self._refresh_static_preview)
        self.st_img_b.line_edit().textChanged.connect(self._refresh_static_preview)
        lay.addWidget(io_grp)

        cfg_grp = SectionGroup(tr("morph_section_params"))
        cfg_lay = self._make_safe_vbox(cfg_grp, spacing=8)
        form = QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(10)
        self.st_engine = QComboBox()
        self.st_engine.addItems(["MediaPipe (468 nokta)", "dlib (68 nokta)"])
        self.st_steps = QSpinBox()
        self.st_steps.setRange(3, 101)
        self.st_steps.setValue(11)
        self.st_easing = QComboBox()
        self.st_easing.addItems(["linear", "sigmoid", "ease-in", "ease-out"])
        self.st_align = QCheckBox(tr("morph_align"))
        self.st_manual = QCheckBox(tr("morph_manual"))
        self.st_manual.toggled.connect(self._toggle_static_manual)
        self.st_clear_points = StyledButton(tr("morph_clear_points"), "ghost")
        self.st_clear_points.clicked.connect(self._preview_static.clear_points)
        form.addRow(tr("morph_label_engine"), self.st_engine)
        form.addRow(tr("morph_label_steps"), self.st_steps)
        form.addRow(tr("morph_label_easing"), self.st_easing)
        form.addRow("", self.st_align)
        form.addRow("", self.st_manual)
        form.addRow("", self.st_clear_points)
        cfg_lay.addLayout(form)
        lay.addWidget(cfg_grp)

        btn_row = self._make_safe_hbox(spacing=8, margins=(0, 0, 0, 0))
        btn_row.addStretch()
        self.st_start = StyledButton(tr("morph_start_static"), "primary")
        self.st_start.clicked.connect(self._run_static)
        btn_row.addWidget(self.st_start)
        lay.addLayout(btn_row)

    def _build_dynamic_tab(self) -> None:
        lay = self._make_safe_vbox(self._tab_dynamic, spacing=self._GAP_OUTER, margins=(0, 0, 0, 0))
        io_grp = SectionGroup(tr("morph_section_io"))
        io_lay = self._make_safe_vbox(io_grp, spacing=8)
        self.dy_img_a = file_row(io_lay, tr("morph_label_image_a"), tr("morph_hint_image_a"))
        self.dy_img_b = file_row(io_lay, tr("morph_label_image_b"), tr("morph_hint_image_b"))
        self.dy_out = folder_row(io_lay, tr("morph_label_output"), tr("morph_hint_output"))
        self.dy_img_a.line_edit().textChanged.connect(self._refresh_dynamic_preview)
        self.dy_img_b.line_edit().textChanged.connect(self._refresh_dynamic_preview)
        lay.addWidget(io_grp)

        cfg_grp = SectionGroup(tr("morph_section_params"))
        cfg_lay = self._make_safe_vbox(cfg_grp, spacing=8)
        form = QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(10)
        self.dy_engine = QComboBox()
        self.dy_engine.addItems(["MediaPipe (468 nokta)", "dlib (68 nokta)"])
        self.dy_fps = QSpinBox()
        self.dy_fps.setRange(1, 120)
        self.dy_fps.setValue(25)
        self.dy_duration = QSpinBox()
        self.dy_duration.setRange(100, 10000)
        self.dy_duration.setValue(1000)
        self.dy_duration.setSuffix(" ms")
        self.dy_easing = QComboBox()
        self.dy_easing.addItems(["sigmoid", "linear", "ease-in", "ease-out"])
        self.dy_pingpong = QCheckBox(tr("morph_pingpong"))
        self.dy_align = QCheckBox(tr("morph_align"))
        self.dy_manual = QCheckBox(tr("morph_manual"))
        self.dy_manual.toggled.connect(self._toggle_dynamic_manual)
        self.dy_clear_points = StyledButton(tr("morph_clear_points"), "ghost")
        self.dy_clear_points.clicked.connect(self._clear_dynamic_points)
        self.dy_format = QComboBox()
        self.dy_format.addItems(["MP4", "GIF"])
        self.dy_format.currentTextChanged.connect(self._on_dy_format_changed)
        self.dy_resolution = QComboBox()
        self.dy_resolution.addItems(["Original", "1920×1080", "1280×720", "854×480", "640×360"])
        self.dy_gif_loop = QSpinBox()
        self.dy_gif_loop.setRange(0, 100)
        self.dy_gif_loop.setValue(0)
        self.dy_gif_loop.setToolTip("0 = infinite")
        self.dy_blend = QComboBox()
        self.dy_blend.addItems([tr("morph_blend_affine"), tr("morph_blend_poisson")])
        form.addRow(tr("morph_label_engine"), self.dy_engine)
        form.addRow(tr("morph_label_fps"), self.dy_fps)
        form.addRow(tr("morph_label_duration"), self.dy_duration)
        form.addRow(tr("morph_label_easing"), self.dy_easing)
        form.addRow(tr("morph_label_format"), self.dy_format)
        form.addRow(tr("morph_label_resolution"), self.dy_resolution)
        form.addRow(tr("morph_label_gif_loop"), self.dy_gif_loop)
        form.addRow(tr("morph_label_blend"), self.dy_blend)
        form.addRow("", self.dy_pingpong)
        form.addRow("", self.dy_align)
        form.addRow("", self.dy_manual)
        form.addRow("", self.dy_clear_points)
        self._dy_form = form
        cfg_lay.addLayout(form)
        lay.addWidget(cfg_grp)

        btn_row = self._make_safe_hbox(spacing=8, margins=(0, 0, 0, 0))
        btn_row.addStretch()
        self.dy_start = StyledButton(tr("morph_start_dynamic"), "primary")
        self.dy_start.clicked.connect(self._run_dynamic)
        btn_row.addWidget(self.dy_start)
        lay.addLayout(btn_row)

    def _build_batch_tab(self) -> None:
        lay = self._make_safe_vbox(self._tab_batch, spacing=self._GAP_OUTER, margins=(0, 0, 0, 0))
        io_grp = SectionGroup(tr("morph_section_io"))
        io_lay = self._make_safe_vbox(io_grp, spacing=8)
        self.bt_csv = file_row(io_lay, tr("morph_label_csv"), tr("morph_hint_csv"))
        self.bt_out = folder_row(io_lay, tr("morph_label_output"), tr("morph_hint_output"))
        lay.addWidget(io_grp)

        cfg_grp = SectionGroup(tr("morph_section_params"))
        cfg_lay = self._make_safe_vbox(cfg_grp, spacing=8)
        form = QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(10)
        self.bt_engine = QComboBox()
        self.bt_engine.addItems(["MediaPipe (468 nokta)", "dlib (68 nokta)"])
        self.bt_steps = QSpinBox()
        self.bt_steps.setRange(3, 101)
        self.bt_steps.setValue(11)
        self.bt_easing = QComboBox()
        self.bt_easing.addItems(["linear", "sigmoid", "ease-in", "ease-out"])
        self.bt_align = QCheckBox(tr("morph_align"))
        form.addRow(tr("morph_label_engine"), self.bt_engine)
        form.addRow(tr("morph_label_steps"), self.bt_steps)
        form.addRow(tr("morph_label_easing"), self.bt_easing)
        form.addRow("", self.bt_align)
        cfg_lay.addLayout(form)
        lay.addWidget(cfg_grp)

        btn_row = self._make_safe_hbox(spacing=8, margins=(0, 0, 0, 0))
        btn_row.addStretch()
        self.bt_start = StyledButton(tr("morph_start_batch"), "primary")
        self.bt_start.clicked.connect(self._run_batch)
        btn_row.addWidget(self.bt_start)
        lay.addLayout(btn_row)

    def _build_execution_area(self) -> None:
        self._exec_card = self._make_card("morphExecCard")
        lay = self._make_safe_vbox(self._exec_card, spacing=10)
        self._exec_title = QLabel(tr("morph_section_execution"))
        lay.addWidget(self._exec_title)

        prog_row = self._make_safe_hbox(spacing=8, margins=(0, 0, 0, 0))
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress_lbl = QLabel("0%")
        self._progress_lbl.setFixedWidth(48)
        prog_row.addWidget(self._progress, 1)
        prog_row.addWidget(self._progress_lbl, 0)
        lay.addLayout(prog_row)

        self._log = LogPanel()
        self._log.setMinimumHeight(130)
        self._log.setMaximumHeight(180)
        lay.addWidget(self._log)
        self._root.addWidget(self._exec_card)

    def _apply_motion(self) -> None:
        pass

    def _setup_a11y(self) -> None:
        pass

    def _apply_theme(self) -> None:
        p = stylesheet_palette_snapshot()
        self._hdr.setStyleSheet(
            f"font-size:22px;font-weight:800;color:{p.get('text_primary', '#e5e7eb')};"
            "background:transparent;border:none;"
        )
        self._subhdr.setStyleSheet(
            f"font-size:12px;color:{p.get('text_secondary', '#94a3b8')};"
            "background:transparent;border:none;"
        )
        card_bg = p.get("bg_card2", p.get("glass_surface_3", p.get("bg_card", "#1C1C30")))
        card_border = p.get("glass_border_soft", p.get("border", "#3a3a60"))
        tab_bg = p.get("bg_card", "#171726")
        tab_border = card_border
        text = p.get("text_primary", "#e5e7eb")
        accent = p.get("accent_blue", "#3b82f6")
        bg_deep = p.get("bg_deep", "#08080F")
        border = p.get("border", "#252540")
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
        # Apply groupbox QSS directly to each SectionGroup (QGroupBox blocks cascade)
        for sg in self.findChildren(SectionGroup):
            sg.setStyleSheet(group_qss)
            sg.refresh_chrome_palette()
        # Apply input QSS to scroll_content for cascade inside QScrollArea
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
        if hasattr(self, "_tabs"):
            self._tabs.setStyleSheet(f"""
                QTabWidget::pane {{
                    background: {card_bg};
                    border: 1.5px solid {tab_border};
                    border-radius: 10px;
                }}
                QTabBar::tab {{
                    background: {tab_bg};
                    color: {text};
                    padding: 6px 16px;
                    border: 1px solid {tab_border};
                    border-bottom: none;
                    border-top-left-radius: 6px;
                    border-top-right-radius: 6px;
                    margin-right: 2px;
                }}
                QTabBar::tab:selected {{
                    background: {card_bg};
                    color: {accent};
                    border-bottom: 2px solid {accent};
                }}
            """)
        for card in (self._preview_card, self._exec_card):
            n = card.objectName()
            card.setStyleSheet(
                f"QFrame#{n} {{ background:{card_bg};"
                f"border:1.5px solid {card_border};"
                "border-radius:14px; }"
            )
        self._preview_title.setStyleSheet(
            f"font-size:13px;font-weight:700;color:{p.get('text_primary', '#e5e7eb')};"
            "background:transparent;border:none;"
        )
        self._exec_title.setStyleSheet(
            f"font-size:13px;font-weight:700;color:{p.get('text_primary', '#e5e7eb')};"
            "background:transparent;border:none;"
        )
        self._progress_lbl.setStyleSheet(
            f"font-size:12px;font-weight:700;color:{p.get('accent_blue', '#3b82f6')};"
            "background:transparent;border:none;"
        )

        self._preview_static._apply_theme()
        self._preview_dyn_a._apply_theme()
        self._preview_dyn_b._apply_theme()

    def _refresh_theme(self) -> None:
        self._apply_theme()

    def _refresh_labels(self) -> None:
        self._hdr.setText(tr("morph_title"))
        self._subhdr.setText(tr("morph_subtitle"))
        self._preview_title.setText(tr("morph_preview_title"))
        self._preview_static._title.setText(tr("morph_static_overlay_title"))
        self._preview_dyn_a._title.setText(tr("morph_dynamic_preview_a"))
        self._preview_dyn_b._title.setText(tr("morph_dynamic_preview_b"))
        self._tabs.setTabText(self._tabs.indexOf(self._tab_static), tr("morph_tab_static"))
        self._tabs.setTabText(self._tabs.indexOf(self._tab_dynamic), tr("morph_tab_dynamic"))
        self._tabs.setTabText(self._tabs.indexOf(self._tab_batch), tr("morph_tab_batch"))
        self._exec_title.setText(tr("morph_section_execution"))
        self.st_align.setText(tr("morph_align"))
        self.st_manual.setText(tr("morph_manual"))
        self.st_clear_points.setText(tr("morph_clear_points"))
        self.dy_pingpong.setText(tr("morph_pingpong"))
        self.dy_align.setText(tr("morph_align"))
        self.dy_manual.setText(tr("morph_manual"))
        self.dy_clear_points.setText(tr("morph_clear_points"))
        self.bt_align.setText(tr("morph_align"))
        self._apply_theme()

    def set_mode(self, mode: int) -> None:
        self._mode = int(mode)
        single = self._mode == BatchSingleMode.SINGLE
        self._preview_card.setVisible(single)
        self._tabs.setTabVisible(self._tabs.indexOf(self._tab_batch), not single)
        if single and self._tabs.currentWidget() is self._tab_batch:
            self._tabs.setCurrentWidget(self._tab_static)
        self._on_tab_changed(self._tabs.currentIndex())

    def _on_tab_changed(self, idx: int) -> None:
        if idx == self._tabs.indexOf(self._tab_static):
            self._preview_stack.setCurrentIndex(0)
            self._refresh_static_preview()
        else:
            self._preview_stack.setCurrentIndex(1)
            self._refresh_dynamic_preview()

    def _on_dy_format_changed(self, fmt: str) -> None:
        is_gif = fmt.upper() == "GIF"
        self.dy_gif_loop.setVisible(is_gif)

    @staticmethod
    def _parse_resolution(text: str) -> tuple[int, int] | None:
        if text == "Original" or not text:
            return None
        try:
            parts = text.replace("×", "x").split("x")
            return int(parts[0].strip()), int(parts[1].strip())
        except (ValueError, IndexError):
            return None

    def _toggle_static_manual(self, enabled: bool) -> None:
        self._preview_static.set_manual(bool(enabled))
        if not enabled:
            self._preview_static.clear_points()

    def _toggle_dynamic_manual(self, enabled: bool) -> None:
        self._preview_dyn_a.set_manual(bool(enabled))
        self._preview_dyn_b.set_manual(bool(enabled))
        if not enabled:
            self._clear_dynamic_points()

    def _clear_dynamic_points(self) -> None:
        self._preview_dyn_a.clear_points()
        self._preview_dyn_b.clear_points()

    def _refresh_static_preview(self) -> None:
        self._preview_static.set_image_path(self.st_img_a.text().strip())
        self._preview_static.set_overlay_path(self.st_img_b.text().strip())

    def _refresh_dynamic_preview(self) -> None:
        self._preview_dyn_a.set_image_path(self.dy_img_a.text().strip())
        self._preview_dyn_b.set_image_path(self.dy_img_b.text().strip())

    def _manual_points(self, *, static_mode: bool) -> tuple[list[tuple[int, int]] | None, list[tuple[int, int]] | None]:
        if static_mode:
            if not self.st_manual.isChecked():
                return None, None
            pts = self._preview_static.points_xy()
            if len(pts) < 3:
                QMessageBox.warning(self, tr("error_title"), tr("morph_static_manual_points"))
                return None, None
            return pts, pts
        if not self.dy_manual.isChecked():
            return None, None
        a_pts = self._preview_dyn_a.points_xy()
        b_pts = self._preview_dyn_b.points_xy()
        if len(a_pts) < 3 or len(b_pts) < 3 or len(a_pts) != len(b_pts):
            QMessageBox.warning(
                self,
                tr("error_title"),
                tr("morph_dynamic_manual_points"),
            )
            return None, None
        return a_pts, b_pts

    def _run_static(self) -> None:
        a = self.st_img_a.text().strip()
        b = self.st_img_b.text().strip()
        out = self.st_out.text().strip()
        if not a or not b or not out:
            QMessageBox.warning(self, tr("error_title"), tr("morph_fill_io_fields"))
            return
        pts_a, pts_b = self._manual_points(static_mode=True)
        if self.st_manual.isChecked() and (pts_a is None or pts_b is None):
            return
        self._worker = StaticMorphWorker(
            a,
            b,
            out,
            self.st_steps.value(),
            self.st_engine.currentText().split()[0].lower(),
            self.st_align.isChecked(),
            self.st_easing.currentText(),
            pts_a,
            pts_b,
        )
        self._start_worker()

    def _run_dynamic(self) -> None:
        a = self.dy_img_a.text().strip()
        b = self.dy_img_b.text().strip()
        out = self.dy_out.text().strip()
        if not a or not b or not out:
            QMessageBox.warning(self, tr("error_title"), tr("morph_fill_io_fields"))
            return
        pts_a, pts_b = self._manual_points(static_mode=False)
        if self.dy_manual.isChecked() and (pts_a is None or pts_b is None):
            return
        fmt = self.dy_format.currentText().lower()
        blend_text = self.dy_blend.currentText()
        use_poisson = blend_text == tr("morph_blend_poisson")
        res_text = self.dy_resolution.currentText()
        target_size = self._parse_resolution(res_text)
        self._worker = DynamicMorphWorker(
            a,
            b,
            out,
            self.dy_fps.value(),
            self.dy_duration.value(),
            self.dy_engine.currentText().split()[0].lower(),
            self.dy_align.isChecked(),
            self.dy_easing.currentText(),
            self.dy_pingpong.isChecked(),
            pts_a,
            pts_b,
            output_format=fmt,
            gif_loop=self.dy_gif_loop.value(),
        )
        self._worker.use_poisson = use_poisson
        self._worker.target_size = target_size
        self._start_worker()

    def _run_batch(self) -> None:
        csv_path = self.bt_csv.text().strip()
        out = self.bt_out.text().strip()
        if not csv_path or not out:
            QMessageBox.warning(self, tr("error_title"), tr("morph_fill_csv_output"))
            return
        self._worker = BatchMorphWorker(
            csv_path,
            out,
            self.bt_steps.value(),
            self.bt_engine.currentText().split()[0].lower(),
            self.bt_align.isChecked(),
            self.bt_easing.currentText(),
        )
        self._start_worker()

    def _start_worker(self) -> None:
        if self._runner.is_running():
            self._runner.cancel_and_wait()
        self._log.clear_log()
        self._progress.setValue(0)
        self._progress_lbl.setText("0%")
        self._set_buttons_enabled(False)
        self._runner.start(
            self._worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_worker_finished,
        )

    def _bind_worker_signals(self, worker) -> None:
        worker.log.connect(lambda msg, lvl: self._log.append_log(msg, lvl))
        worker.progress.connect(self._on_progress)
        if hasattr(worker, "sub_progress"):
            worker.sub_progress.connect(self._on_sub_progress)
        # NOTE: worker.finished is already wired by WorkerRunner.start to
        # thread.quit + deleteLater. We do NOT connect it here to avoid
        # double-handling; completion logic lives in _on_worker_finished.

    def _on_sub_progress(self, cur: int, tot: int) -> None:
        if tot > 0:
            self._log.append_log(
                f"Batch sub-step: {cur}/{tot}", "info"
            )

    def _on_progress(self, cur: int, tot: int) -> None:
        if tot > 0:
            pct = int((cur / float(tot)) * 100.0)
            self._progress.setRange(0, 100)
            self._progress.setValue(pct)
            self._progress_lbl.setText(f"{pct}%")

    def _on_worker_finished(self) -> None:
        self._set_buttons_enabled(True)
        input_paths = []
        if hasattr(self, "st_img_a"):
            input_paths.append(self.st_img_a.text().strip())
        if hasattr(self, "st_img_b"):
            input_paths.append(self.st_img_b.text().strip())
        if hasattr(self, "dy_img_a"):
            input_paths.append(self.dy_img_a.text().strip())
        if hasattr(self, "dy_img_b"):
            input_paths.append(self.dy_img_b.text().strip())
        total_bytes = sum(measure_input_bytes(p) for p in input_paths if p)

        processed = 1
        total = 1
        errors = 0
        if isinstance(self._worker, BatchMorphWorker):
            total = getattr(self._worker, "_total_pairs", 0)
            processed = total
            errors = getattr(self._worker, "_pair_errors", 0)

        event_bus.publish(
            "worker.finished",
            {
                "panel": "morph",
                "processed": processed,
                "total": total,
                "errors": errors,
                "error": None,
                "bytes_input": total_bytes,
            },
        )

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.st_start.setEnabled(enabled)
        self.dy_start.setEnabled(enabled)
        self.bt_start.setEnabled(enabled)

