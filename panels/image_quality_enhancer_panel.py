"""Image Quality Enhancer panel (phase-1 AuraSR-first)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSpinBox,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from domain.use_cases.image_quality_enhancer.provider_registry import list_model_meta
from domain.use_cases.worker_fs import list_supported_image_files
from infrastructure.events import event_bus
from infrastructure.runtime import WorkerRunner
from utils.translations import register_language_change_callback, tr
from utils.ui_components import (
    PALETTE,
    Divider,
    LogPanel,
    PresetBlock,
    SectionGroup,
    StyledButton,
    build_intersect_groupbox_qss,
    file_row,
    folder_row,
    register_theme_refresh_callback,
)
from workers.file_mode import FileMode, file_mode_to_json, parse_file_mode
from workers.image_quality_enhancer_worker import ImageQualityEnhancerWorker
from application.services.profile_service import measure_input_bytes

class IqeCompareView(QWidget):
    """Single-canvas before/after compare with draggable vertical divider."""

    splitChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._before: QPixmap | None = None
        self._after: QPixmap | None = None
        self._split_pct = 50
        self.setMinimumHeight(320)
        self.setObjectName("iqePreviewImage")
        self.setMouseTracking(True)

    def set_images(self, before: QPixmap | None, after: QPixmap | None) -> None:
        self._before = before
        self._after = after
        self.update()

    def set_split_pct(self, pct: int) -> None:
        self._split_pct = max(0, min(100, int(pct)))
        self.update()
        self.splitChanged.emit(self._split_pct)

    def _set_split_from_x(self, x: int) -> None:
        w = max(1, self.width())
        self.set_split_pct(int((max(0, min(w, x)) / float(w)) * 100.0))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._set_split_from_x(int(event.position().x()))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._set_split_from_x(int(event.position().x()))
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        r = self.rect().adjusted(2, 2, -2, -2)
        if self._before is None:
            painter.end()
            return
        if self._after is None:
            one = self._before.scaled(
                max(120, r.width()),
                max(120, r.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            ox = r.x() + (r.width() - one.width()) // 2
            oy = r.y() + (r.height() - one.height()) // 2
            painter.drawPixmap(ox, oy, one)
            painter.end()
            return
        before_s = self._before.scaled(
            max(120, r.width()),
            max(120, r.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        after_s = self._after.scaled(
            max(120, r.width()),
            max(120, r.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cw = min(before_s.width(), after_s.width())
        ch = min(before_s.height(), after_s.height())
        if cw <= 0 or ch <= 0:
            painter.end()
            return
        ox = r.x() + (r.width() - cw) // 2
        oy = r.y() + (r.height() - ch) // 2
        split_x = max(0, min(cw, int(cw * (float(self._split_pct) / 100.0))))
        painter.drawPixmap(ox, oy, before_s, 0, 0, cw, ch)
        if split_x < cw:
            painter.drawPixmap(ox + split_x, oy, after_s, split_x, 0, cw - split_x, ch)
        pen = QPen(QColor(PALETTE.get("accent_orange", "#f59e0b")), 2)
        painter.setPen(pen)
        painter.drawLine(ox + split_x, oy, ox + split_x, oy + ch)
        painter.end()

class ImageQualityEnhancerPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = FileMode.BATCH
        self._runner = WorkerRunner(self)
        self._worker: ImageQualityEnhancerWorker | None = None
        self._preview_before_pm: QPixmap | None = None
        self._preview_after_pm: QPixmap | None = None
        self._last_preview_src: Path | None = None
        self._last_preview_before_pm: QPixmap | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        self._hdr = QLabel(tr("iqe_title"))
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;"
        )
        root.addWidget(self._hdr)
        self._subhdr = QLabel(tr("iqe_config_title"))
        self._subhdr.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:13px;background:transparent;border:none;"
        )
        root.addWidget(self._subhdr)
        root.addWidget(Divider())

        # Split into two columns
        main_h_lay = QHBoxLayout()
        main_h_lay.setSpacing(24)
        root.addLayout(main_h_lay, 1)

        left_col = QVBoxLayout()
        left_col.setSpacing(16)
        right_col = QVBoxLayout()
        right_col.setSpacing(16)
        
        main_h_lay.addLayout(left_col, 5)  # Left column gets more space
        main_h_lay.addLayout(right_col, 3) # Right column gets less

        # --- LEFT COLUMN ---
        # Mock Before/After Widget
        self._mock_before_after = QFrame()
        self._mock_before_after.setObjectName("mockBeforeAfter")
        self._mock_before_after.setMinimumHeight(400)
        mock_lay = QVBoxLayout(self._mock_before_after)
        mock_lay.setContentsMargins(12, 12, 12, 12)
        mock_lay.setSpacing(8)
        self._preview_state_lbl = QLabel("")
        self._preview_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_state_lbl.setWordWrap(True)
        self._preview_titles_row = QHBoxLayout()
        self._before_title_lbl = QLabel(tr("iqe_before"))
        self._after_title_lbl = QLabel(tr("iqe_after"))
        self._preview_titles_row.addWidget(self._before_title_lbl, 1)
        self._preview_titles_row.addWidget(self._after_title_lbl, 1)
        self._preview_compare = IqeCompareView()
        mock_lay.addWidget(self._preview_state_lbl)
        mock_lay.addLayout(self._preview_titles_row)
        mock_lay.addWidget(self._preview_compare, 1)
        left_col.addWidget(self._mock_before_after, 1)

        # Exec Group (Progress & Log) inside Left Column
        self._exec_grp = SectionGroup(tr("start"))
        self._exec_grp.setTitle("  " + tr("start"))
        exec_lay = QVBoxLayout(self._exec_grp)
        exec_lay.setContentsMargins(10, 20, 10, 10)
        exec_lay.setSpacing(12)
        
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
        left_col.addWidget(self._exec_grp)

        # --- RIGHT COLUMN ---
        self._preset_block = PresetBlock("image_quality_enhancer", self.get_params, self.set_params)
        right_col.addLayout(self._preset_block)

        self._io_grp = SectionGroup(tr("hash_input_group"))
        self._io_grp.setTitle("  " + tr("hash_input_group"))
        io_lay = QVBoxLayout(self._io_grp)
        io_lay.setContentsMargins(10, 20, 10, 10)
        io_lay.setSpacing(8)
        self._input_batch = folder_row(io_lay, tr("iqe_input_folder"), tr("placeholder_input_folder"))
        self._input_single = file_row(io_lay, tr("hash_file_label"), tr("placeholder_input_file"))
        self._input_single.setVisible(False)
        self._output_edit = folder_row(io_lay, tr("scenario_output"), tr("iqe_output_placeholder"))
        right_col.addWidget(self._io_grp)

        self._cfg_grp = SectionGroup(tr("iqe_config_title"))
        self._cfg_grp.setTitle("  " + tr("iqe_config_title"))
        cfg_lay = QVBoxLayout(self._cfg_grp)
        cfg_lay.setContentsMargins(10, 20, 10, 10)
        cfg_lay.setSpacing(12)

        # Task Selection
        self._task_lbl = QLabel(tr("iqe_task_label"))
        self._task_combo = QComboBox()
        self._task_combo.addItems(
            [tr("iqe_task_super_resolution"), tr("iqe_task_denoise"), tr("iqe_task_deblur")]
        )
        self._task_combo.currentIndexChanged.connect(self._sync_task_controls)
        cfg_lay.addWidget(self._task_lbl)
        cfg_lay.addWidget(self._task_combo)

        # Model selection + cache durumu (LED)
        model_row = QHBoxLayout()
        self._model_lbl = QLabel(tr("iqe_model_label"))
        self._model_combo = QComboBox()

        self._led_lbl = QLabel()
        self._led_lbl.setFixedSize(10, 10)
        self._led_lbl.setStyleSheet(
            f"background-color:{PALETTE.get('error', '#ef4444')};border-radius:5px;"
        )
        self._led_lbl.setToolTip(tr("model_not_cached_hint"))

        model_row.addWidget(self._model_lbl)
        model_row.addWidget(self._model_combo, 1)
        model_row.addWidget(self._led_lbl)
        cfg_lay.addLayout(model_row)
        
        self._cache_hint = QLabel("")
        self._cache_hint.setWordWrap(True)
        self._cache_hint.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;")
        cfg_lay.addWidget(self._cache_hint)

        # Upscale Slider
        self._upscale_lbl = QLabel(tr("iqe_upscale_factor"))
        self._upscale_spin = QSpinBox()
        self._upscale_spin.setRange(1, 8)
        self._upscale_spin.setValue(2)
        self._upscale_slider = QSlider(Qt.Orientation.Horizontal)
        self._upscale_slider.setRange(1, 8)
        self._upscale_slider.setValue(2)
        self._upscale_slider.valueChanged.connect(self._sync_upscale_from_slider)
        self._upscale_spin.valueChanged.connect(self._sync_upscale_from_spin)
        
        up_row = QHBoxLayout()
        up_row.addWidget(self._upscale_lbl)
        up_row.addStretch()
        up_row.addWidget(self._upscale_spin)
        cfg_lay.addLayout(up_row)
        cfg_lay.addWidget(self._upscale_slider)

        # Denoise Slider
        self._denoise_lbl = QLabel(tr("iqe_denoise_strength"))
        self._denoise_spin = QDoubleSpinBox()
        self._denoise_spin.setRange(0.0, 1.0)
        self._denoise_spin.setSingleStep(0.05)
        self._denoise_spin.setValue(0.35)
        self._denoise_slider = QSlider(Qt.Orientation.Horizontal)
        self._denoise_slider.setRange(0, 100)
        self._denoise_slider.setValue(35)
        self._denoise_slider.valueChanged.connect(self._sync_denoise_from_slider)
        self._denoise_spin.valueChanged.connect(self._sync_denoise_from_spin)
        
        dn_row = QHBoxLayout()
        dn_row.addWidget(self._denoise_lbl)
        dn_row.addStretch()
        dn_row.addWidget(self._denoise_spin)
        cfg_lay.addLayout(dn_row)
        cfg_lay.addWidget(self._denoise_slider)

        # Deblur Slider
        self._deblur_lbl = QLabel(tr("iqe_deblur_strength"))
        self._deblur_spin = QDoubleSpinBox()
        self._deblur_spin.setRange(0.0, 1.0)
        self._deblur_spin.setSingleStep(0.05)
        self._deblur_spin.setValue(0.35)
        self._deblur_slider = QSlider(Qt.Orientation.Horizontal)
        self._deblur_slider.setRange(0, 100)
        self._deblur_slider.setValue(35)
        self._deblur_slider.valueChanged.connect(self._sync_deblur_from_slider)
        self._deblur_spin.valueChanged.connect(self._sync_deblur_from_spin)
        
        db_row = QHBoxLayout()
        db_row.addWidget(self._deblur_lbl)
        db_row.addStretch()
        db_row.addWidget(self._deblur_spin)
        cfg_lay.addLayout(db_row)
        cfg_lay.addWidget(self._deblur_slider)

        # Pre-clean
        self._preclean_chk = QCheckBox(tr("iqe_preclean_enable"))
        self._preclean_chk.setChecked(True)
        self._preclean_chk.toggled.connect(self._sync_pipeline_controls)
        self._preclean_strength_lbl = QLabel(tr("iqe_preclean_strength"))
        self._preclean_strength_spin = QDoubleSpinBox()
        self._preclean_strength_spin.setRange(0.0, 1.0)
        self._preclean_strength_spin.setSingleStep(0.05)
        self._preclean_strength_spin.setValue(0.25)
        pc_row = QHBoxLayout()
        pc_row.addWidget(self._preclean_strength_lbl)
        pc_row.addStretch()
        pc_row.addWidget(self._preclean_strength_spin)
        cfg_lay.addWidget(self._preclean_chk)
        cfg_lay.addLayout(pc_row)

        # Tile / overlap
        self._tile_chk = QCheckBox(tr("iqe_tile_enable"))
        self._tile_chk.setChecked(True)
        self._tile_chk.toggled.connect(self._sync_pipeline_controls)
        self._tile_size_lbl = QLabel(tr("iqe_tile_size"))
        self._tile_size_spin = QSpinBox()
        self._tile_size_spin.setRange(128, 4096)
        self._tile_size_spin.setSingleStep(64)
        self._tile_size_spin.setValue(768)
        self._tile_overlap_lbl = QLabel(tr("iqe_tile_overlap"))
        self._tile_overlap_spin = QSpinBox()
        self._tile_overlap_spin.setRange(8, 512)
        self._tile_overlap_spin.setSingleStep(8)
        self._tile_overlap_spin.setValue(64)
        ts_row = QHBoxLayout()
        ts_row.addWidget(self._tile_size_lbl)
        ts_row.addStretch()
        ts_row.addWidget(self._tile_size_spin)
        to_row = QHBoxLayout()
        to_row.addWidget(self._tile_overlap_lbl)
        to_row.addStretch()
        to_row.addWidget(self._tile_overlap_spin)
        cfg_lay.addWidget(self._tile_chk)
        cfg_lay.addLayout(ts_row)
        cfg_lay.addLayout(to_row)

        # Operation Mode & Dry Run
        self._op_lbl = QLabel(tr("iqe_operation_mode"))
        self._op_combo = QComboBox()
        self._op_combo.addItems([tr("ai_cls_mode_copy"), tr("ai_cls_mode_move")])
        self._dry_run_chk = QCheckBox(tr("iqe_dry_run"))
        self._dry_run_chk.setChecked(False)
        
        cfg_lay.addWidget(self._op_lbl)
        op_row = QHBoxLayout()
        op_row.addWidget(self._op_combo, 1)
        op_row.addWidget(self._dry_run_chk)
        cfg_lay.addLayout(op_row)
        right_col.addWidget(self._cfg_grp)

        # Start / Cancel Buttons
        self._status_chip = QLabel(tr("ready"))
        self._status_chip.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;padding:4px 8px;"
            f"border:1px solid {PALETTE['border']};border-radius:6px;background:{PALETTE['bg_deep']};"
        )
        self._start_btn = StyledButton(tr("iqe_start"), "primary")
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn = StyledButton(tr("hash_cancel"), "danger")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.setEnabled(False)
        self._start_btn.clicked.connect(self._start)
        self._cancel_btn.clicked.connect(self._cancel)
        
        btn_row = QHBoxLayout()
        btn_row.addWidget(self._status_chip)
        btn_row.addStretch()
        btn_row.addWidget(self._cancel_btn)
        right_col.addLayout(btn_row)
        right_col.addWidget(self._start_btn)
        
        right_col.addStretch()

        register_theme_refresh_callback(self._refresh_theme)
        register_language_change_callback(self._refresh_labels)
        self._input_batch.line_edit().textChanged.connect(self._refresh_preview)
        self._input_single.line_edit().textChanged.connect(self._refresh_preview)
        self._output_edit.line_edit().textChanged.connect(self._refresh_preview)
        self._sync_task_controls()
        self._refresh_model_availability()
        self._sync_pipeline_controls()
        self._refresh_theme()
        self._refresh_preview()

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            self._mode = FileMode.BATCH if mode == 0 else FileMode.SINGLE
        else:
            self._mode = mode
        self._input_batch.setVisible(self._mode == FileMode.BATCH)
        self._input_single.setVisible(self._mode == FileMode.SINGLE)
        self._refresh_preview()

    def get_params(self) -> dict:
        return {
            "mode": file_mode_to_json(self._mode),
            "task": self._task_key(),
            "model_key": str(self._model_combo.currentData() or "aura_sr"),
            "operation_mode": "copy" if self._op_combo.currentIndex() == 0 else "move",
            "upscale_factor": int(self._upscale_spin.value()),
            "denoise_strength": float(self._denoise_spin.value()),
            "deblur_strength": float(self._deblur_spin.value()),
            "preclean_enabled": self._preclean_chk.isChecked(),
            "preclean_strength": float(self._preclean_strength_spin.value()),
            "tile_enabled": self._tile_chk.isChecked(),
            "tile_size": int(self._tile_size_spin.value()),
            "tile_overlap": int(self._tile_overlap_spin.value()),
            "dry_run": self._dry_run_chk.isChecked(),
        }

    def set_params(self, p: dict) -> None:
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p.get("mode")))
        if "task" in p:
            idx = {"super_resolution": 0, "denoise": 1, "deblur": 2}.get(str(p.get("task")), 0)
            self._task_combo.setCurrentIndex(idx)
        if "model_key" in p:
            k = str(p.get("model_key") or "aura_sr")
            idx = self._model_combo.findData(k)
            if idx >= 0:
                self._model_combo.setCurrentIndex(idx)
        if "operation_mode" in p:
            self._op_combo.setCurrentIndex(1 if str(p.get("operation_mode")).lower() == "move" else 0)
        if "upscale_factor" in p:
            self._upscale_spin.setValue(max(1, min(8, int(p.get("upscale_factor", 2)))))
        if "denoise_strength" in p:
            self._denoise_spin.setValue(max(0.0, min(1.0, float(p.get("denoise_strength", 0.35)))))
        if "deblur_strength" in p:
            self._deblur_spin.setValue(max(0.0, min(1.0, float(p.get("deblur_strength", 0.35)))))
        if "preclean_enabled" in p:
            self._preclean_chk.setChecked(bool(p.get("preclean_enabled")))
        if "preclean_strength" in p:
            self._preclean_strength_spin.setValue(
                max(0.0, min(1.0, float(p.get("preclean_strength", 0.25))))
            )
        if "tile_enabled" in p:
            self._tile_chk.setChecked(bool(p.get("tile_enabled")))
        if "tile_size" in p:
            self._tile_size_spin.setValue(max(128, min(4096, int(p.get("tile_size", 768)))))
        if "tile_overlap" in p:
            self._tile_overlap_spin.setValue(max(8, min(512, int(p.get("tile_overlap", 64)))))
        if "dry_run" in p:
            self._dry_run_chk.setChecked(bool(p.get("dry_run")))
        self._sync_task_controls()
        self._refresh_model_availability()
        self._sync_pipeline_controls()

    def _task_key(self) -> str:
        return ["super_resolution", "denoise", "deblur"][self._task_combo.currentIndex()]

    def _sync_upscale_from_slider(self, v: int) -> None:
        self._upscale_spin.blockSignals(True)
        self._upscale_spin.setValue(int(v))
        self._upscale_spin.blockSignals(False)

    def _sync_upscale_from_spin(self, v: int) -> None:
        self._upscale_slider.blockSignals(True)
        self._upscale_slider.setValue(int(v))
        self._upscale_slider.blockSignals(False)

    def _sync_denoise_from_slider(self, v: int) -> None:
        self._denoise_spin.blockSignals(True)
        self._denoise_spin.setValue(float(v) / 100.0)
        self._denoise_spin.blockSignals(False)

    def _sync_denoise_from_spin(self, v: float) -> None:
        self._denoise_slider.blockSignals(True)
        self._denoise_slider.setValue(int(round(float(v) * 100.0)))
        self._denoise_slider.blockSignals(False)

    def _sync_deblur_from_slider(self, v: int) -> None:
        self._deblur_spin.blockSignals(True)
        self._deblur_spin.setValue(float(v) / 100.0)
        self._deblur_spin.blockSignals(False)

    def _sync_deblur_from_spin(self, v: float) -> None:
        self._deblur_slider.blockSignals(True)
        self._deblur_slider.setValue(int(round(float(v) * 100.0)))
        self._deblur_slider.blockSignals(False)

    def _refresh_model_availability(self) -> None:
        selected_key = str(self._model_combo.currentData() or "")
        current_task = self._task_key()
        metas = list_model_meta()
        self._model_combo.blockSignals(True)
        self._model_combo.clear()
        for meta in metas:
            if meta.task == current_task:
                self._model_combo.addItem(f"{meta.label}", meta.key)
        self._model_combo.blockSignals(False)
        if self._model_combo.count() <= 0:
            self._cache_hint.setText(tr("iqe_no_model_for_task"))
            self._cache_hint.setToolTip("")
            if hasattr(self, "_led_lbl"):
                self._led_lbl.setStyleSheet(
                    f"background-color:{PALETTE.get('error', '#ef4444')};border-radius:5px;"
                )
            self._sync_param_controls_for_task(current_task)
            return
        restore_idx = self._model_combo.findData(selected_key)
        self._model_combo.setCurrentIndex(restore_idx if restore_idx >= 0 else 0)
        active_key = str(self._model_combo.currentData() or "")
        active_meta = next((m for m in metas if m.key == active_key), None)
        if active_meta is None:
            self._cache_hint.setText(tr("iqe_no_model_for_task"))
            self._cache_hint.setToolTip("")
            if hasattr(self, "_led_lbl"):
                self._led_lbl.setStyleSheet(
                    f"background-color:{PALETTE.get('error', '#ef4444')};border-radius:5px;"
                )
            self._sync_param_controls_for_task(current_task)
            return
        ready = bool(active_meta.available)
        model = self._model_combo.model()
        for row in range(self._model_combo.count()):
            item = model.item(row) if hasattr(model, "item") else None
            key = str(self._model_combo.itemData(row) or "")
            m = next((x for x in metas if x.key == key), None)
            enabled = bool(m and m.available and m.task == current_task)
            if item is not None:
                item.setEnabled(enabled)
        if not ready:
            self._cache_hint.setText(tr("iqe_model_cache_missing").format(model=active_meta.model_id))
            self._cache_hint.setToolTip(
                tr("model_not_cached_tooltip").format(model=active_meta.model_id, hint=tr("model_not_cached_hint"))
            )
            if hasattr(self, "_led_lbl"):
                self._led_lbl.setStyleSheet(
                    f"background-color:{PALETTE.get('error', '#ef4444')};border-radius:5px;"
                )
        else:
            self._cache_hint.setText(tr("iqe_model_cache_ready").format(model=active_meta.model_id))
            self._cache_hint.setToolTip("")
            if hasattr(self, "_led_lbl"):
                self._led_lbl.setStyleSheet(
                    f"background-color:{PALETTE['accent_green']};border-radius:5px;"
                )
        self._sync_param_controls_for_task(active_meta.task)

    def _sync_task_controls(self) -> None:
        """Görev değişince model listesini güncelle ve görev/modele uygun parametreleri aç."""
        self._refresh_model_availability()
        self._refresh_preview()

    def _sync_param_controls_for_task(self, task_key: str) -> None:
        task = str(task_key or "").strip().lower()
        sr = task == "super_resolution"
        dn = task == "denoise"
        db = task == "deblur"
        self._upscale_lbl.setEnabled(sr)
        self._upscale_spin.setEnabled(sr)
        self._upscale_slider.setEnabled(sr)
        self._denoise_lbl.setEnabled(dn)
        self._denoise_spin.setEnabled(dn)
        self._denoise_slider.setEnabled(dn)
        self._deblur_lbl.setEnabled(db)
        self._deblur_spin.setEnabled(db)
        self._deblur_slider.setEnabled(db)

    def _sync_pipeline_controls(self) -> None:
        pre = bool(self._preclean_chk.isChecked())
        tile = bool(self._tile_chk.isChecked())
        self._preclean_strength_lbl.setEnabled(pre)
        self._preclean_strength_spin.setEnabled(pre)
        self._tile_size_lbl.setEnabled(tile)
        self._tile_size_spin.setEnabled(tile)
        self._tile_overlap_lbl.setEnabled(tile)
        self._tile_overlap_spin.setEnabled(tile)

    def _scaled_preview_pixmap(self, path: Path, target: QWidget) -> QPixmap | None:
        w = max(120, target.width() - 8)
        h = max(120, target.height() - 8)
        # Qt image loader can reject very large files due to allocation limits.
        # First try native QPixmap, then fallback to PIL thumbnail decode.
        pix = QPixmap(str(path))
        if not pix.isNull():
            return pix.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        try:
            from PIL import Image

            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((w, h), Image.Resampling.LANCZOS)
                data = im.tobytes("raw", "RGB")
                qimg = QImage(
                    data,
                    im.width,
                    im.height,
                    im.width * 3,
                    QImage.Format.Format_RGB888,
                ).copy()
                p2 = QPixmap.fromImage(qimg)
                if p2.isNull():
                    return None
                return p2
        except Exception:
            return None

    def _update_compare_preview(self) -> None:
        self._preview_compare.set_images(self._preview_before_pm, self._preview_after_pm)

    def _refresh_preview(self) -> None:
        input_path = (
            self._input_batch.text().strip()
            if self._mode == FileMode.BATCH
            else self._input_single.text().strip()
        )
        out_root = self._output_edit.text().strip()
        if not input_path:
            self._preview_state_lbl.setText(tr("iqe_preview_empty"))
            self._preview_before_pm = None
            self._preview_after_pm = None
            self._preview_compare.set_images(None, None)
            return
        src_file: Path | None = None
        if self._mode == FileMode.BATCH:
            src_dir = Path(input_path)
            if src_dir.is_dir():
                files = list_supported_image_files(src_dir)
                src_file = files[0] if files else None
        else:
            one = Path(input_path)
            if one.is_file():
                src_file = one
        if src_file is None:
            # move modunda kaynak taşınmış olsa da son başarılı öncesi/sonrası görseli koru
            # ve kullanıcıya son işlenen dosyanın preview'ini göster.
            if (
                self._last_preview_src is not None
                and self._last_preview_before_pm is not None
                and out_root
            ):
                out_path = Path(out_root) / self._last_preview_src.name
                self._preview_before_pm = self._last_preview_before_pm
                if out_path.is_file():
                    self._preview_after_pm = self._scaled_preview_pixmap(out_path, self._preview_compare)
                    self._preview_state_lbl.setText(
                        f"{tr('iqe_before')} / {tr('iqe_after')}: {self._last_preview_src.name}"
                    )
                else:
                    self._preview_after_pm = None
                    self._preview_state_lbl.setText(
                        f"{tr('iqe_before')}: {self._last_preview_src.name}  |  {tr('iqe_after')}: {tr('iqe_preview_empty')}"
                    )
                self._update_compare_preview()
                return
            self._preview_state_lbl.setText(tr("iqe_preview_empty"))
            self._preview_before_pm = None
            self._preview_after_pm = None
            self._preview_compare.set_images(None, None)
            return
        before_pm = self._scaled_preview_pixmap(src_file, self._preview_compare)
        if before_pm is not None:
            self._preview_before_pm = before_pm
            self._last_preview_before_pm = before_pm
            self._last_preview_src = src_file
        else:
            self._preview_before_pm = None
        out_path = Path(out_root) / src_file.name if out_root else None
        if out_path is not None and out_path.is_file():
            after_pm = self._scaled_preview_pixmap(out_path, self._preview_compare)
            if after_pm is not None:
                self._preview_after_pm = after_pm
            else:
                self._preview_after_pm = None
            self._preview_state_lbl.setText(f"{tr('iqe_before')} / {tr('iqe_after')}: {src_file.name}")
        else:
            self._preview_after_pm = None
            self._preview_state_lbl.setText(
                f"{tr('iqe_before')}: {src_file.name}  |  {tr('iqe_after')}: {tr('iqe_preview_empty')}"
            )
        self._update_compare_preview()

    def _start(self):
        if self._runner.is_running():
            return
        self._refresh_model_availability()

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

        p = self.get_params()
        meta = next((m for m in list_model_meta() if m.key == str(p.get("model_key"))), None)
        if not meta:
            QMessageBox.warning(self, tr("warning_title"), tr("iqe_no_model_for_task"))
            return
        if not meta.available:
            QMessageBox.warning(
                self,
                tr("warning_title"),
                tr("iqe_model_cache_missing").format(model=meta.model_id),
            )
            return

        if self._mode == FileMode.BATCH:
            p["input_dir"] = input_path
            p["input_file"] = ""
        else:
            p["input_dir"] = str(Path(input_path).parent)
            p["input_file"] = input_path
            one = Path(input_path)
            if one.is_file():
                self._last_preview_src = one
                self._last_preview_before_pm = self._scaled_preview_pixmap(one, self._preview_compare)
        p["output_dir"] = output_path

        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._log.clear_log()
        self._set_running(True)

        self._last_input_path = input_path
        self._worker = ImageQualityEnhancerWorker(p)
        self._runner.start(
            self._worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_thread_finished,
        )
        self._set_status_chip("processing")
        event_bus.publish("worker.started", {"panel": "image_quality_enhancer"})

    def _cancel(self):
        self._runner.cancel_and_wait()
        self._set_running(False)
        self._set_status_chip("cancelled")
        event_bus.publish("worker.cancelled", {"panel": "image_quality_enhancer"})

    def _bind_worker_signals(self, worker: ImageQualityEnhancerWorker):
        worker.progress.connect(self._on_progress)
        worker.log_message.connect(self._on_log)
        worker.error.connect(self._on_error)
        worker.finished.connect(self._on_finished)

    def _on_thread_finished(self):
        # worker.finished olayı _on_finished içinde sonuç metrikleriyle yayınlanır.
        pass

    def _on_progress(self, pct: int):
        self._progress.setValue(int(pct))
        self._prog_label.setText(f"{int(pct)}%")

    def _on_log(self, msg: str, level: str):
        self._log.append_log(msg, level)

    def _on_error(self, err: str):
        self._log.append_log(err, "err")
        self._set_status_chip("error")

    def _on_finished(self, result: dict):
        self._set_running(False)
        event_bus.publish(
            "worker.finished",
            {
                "panel": "image_quality_enhancer",
                "processed": int(result.get("processed", 0) or 0),
                "total": int(result.get("total", 0) or 0),
                "errors": int(result.get("errors", 0) or 0),
                "error": None if bool(result.get("ok", False)) else "worker_failed",
                "bytes_input": measure_input_bytes(getattr(self, "_last_input_path", None)),
            },
        )
        if result.get("cache_missing"):
            self._set_status_chip("failed")
            meta = next((m for m in list_model_meta() if m.key == str(result.get("model_key", ""))), None)
            model_id = meta.model_id if meta else str(result.get("model", "unknown"))
            self._log.append_log(
                tr("iqe_model_cache_missing").format(model=model_id),
                "warn",
            )
            return
        if result.get("ok"):
            self._set_status_chip("completed")
            self._log.append_log(
                tr("iqe_finished").format(count=int(result.get("processed", 0))),
                "ok",
            )
        else:
            self._set_status_chip("failed")
            self._log.append_log(
                tr("iqe_finished_with_errors").format(
                    processed=int(result.get("processed", 0)),
                    total=int(result.get("total", 0)),
                    errors=int(result.get("errors", 0)),
                ),
                "warn",
            )
        self._refresh_preview()

    def _set_running(self, running: bool):
        self._start_btn.setEnabled(not running)
        self._cancel_btn.setEnabled(running)

    def _set_status_chip(self, key: str) -> None:
        colors = {
            "ready": PALETTE["text_secondary"],
            "processing": PALETTE["accent_blue"],
            "completed": PALETTE["accent_green"],
            "failed": PALETTE.get("error", PALETTE["accent_orange"]),
            "cancelled": PALETTE["accent_orange"],
            "error": PALETTE.get("error", PALETTE["accent_orange"]),
        }
        text = {
            "ready": tr("ready"),
            "processing": tr("processing"),
            "completed": tr("completed"),
            "failed": tr("failed"),
            "cancelled": tr("cancelled"),
            "error": tr("error"),
        }.get(key, tr("ready"))
        c = colors.get(key, PALETTE["text_secondary"])
        self._status_chip.setText(text)
        self._status_chip.setStyleSheet(
            f"color:{c};font-size:11px;padding:4px 8px;"
            f"border:1px solid {PALETTE['border']};border-radius:6px;background:{PALETTE['bg_deep']};"
        )

    def _style_form_controls(self) -> None:
        ctrl_h = 36
        bg_deep = PALETTE.get('bg_deep', '#15161e')
        border = PALETTE.get('border', '#292e42')
        accent = PALETTE.get('accent_blue', '#7aa2f7')
        
        label_style = f"color:{PALETTE['text_secondary']};font-size:12px;font-weight:600;"
        input_style = (
            f"QComboBox, QSpinBox, QDoubleSpinBox {{"
            f"background-color: {bg_deep};"
            f"color: {PALETTE['text_primary']};"
            f"border: 1px solid {border};"
            "border-radius: 8px; padding: 6px 12px;}"
            f"QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {accent}; background-color: {PALETTE.get('bg_card', '#1a1b26')}; }}"
            f"QComboBox::drop-down {{ border: 0px; }}"
            f"QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 16px; border-left: 1px solid {border}; }}"
            f"QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 16px; border-left: 1px solid {border}; }}"
        )
        slider_style = (
            f"QSlider::groove:horizontal {{ height: 6px; background: {bg_deep}; border-radius: 3px; }}"
            f"QSlider::handle:horizontal {{ background: #8b5cf6; width: 16px; margin: -5px 0; border-radius: 8px; }}"
            f"QSlider::add-page:horizontal {{ background: {bg_deep}; border-radius: 3px; }}"
            f"QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #8b5cf6); border-radius: 3px; }}"
        )
        
        for w in self.findChildren(QLabel):
            if w in (self._hdr, self._subhdr, getattr(self, '_log_lbl', None), getattr(self, '_status_chip', None), getattr(self, '_prog_label', None), getattr(self, '_led_lbl', None)):
                continue
            if w.styleSheet() != "":
                continue
            w.setStyleSheet(label_style)
            
        for cls in (QComboBox, QSpinBox, QDoubleSpinBox):
            for w in self.findChildren(cls):
                w.setMinimumHeight(ctrl_h)
                w.setStyleSheet(input_style)
                
        for w in self.findChildren(QSlider):
            w.setStyleSheet(slider_style)
            
        self._dry_run_chk.setStyleSheet(f"color:{PALETTE['text_primary']};font-size:13px; font-weight: 500;")

    def _refresh_theme(self):
        self._hdr.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {PALETTE['text_primary']}; background: transparent; border: none;"
        )
        self._subhdr.setStyleSheet(
            f"color: {PALETTE['text_secondary']}; font-size: 13px; background: transparent; border: none;"
        )
        
        bg_card = PALETTE.get('bg_card', '#1a1b26')
        bg_deep = PALETTE.get('bg_deep', '#15161e')
        border = PALETTE.get('border', '#292e42')
        accent = PALETTE.get('accent_blue', '#7aa2f7')
        
        grp_style = build_intersect_groupbox_qss(
            selector="QGroupBox",
            radius=12,
            margin_top=22,
            title_left=14,
            title_font_size=12,
        )
        for grp in (self._io_grp, self._cfg_grp, self._exec_grp):
            grp.setStyleSheet(grp_style)
            
        self._mock_before_after.setStyleSheet(
            f"QFrame#mockBeforeAfter {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {bg_deep}, stop:1 {bg_card}); border: 1px solid {border}; border-radius: 12px; }}"
            f"QWidget#iqePreviewImage {{ border: 1px dashed {border}; border-radius: 8px; background: {PALETTE.get('bg_panel', bg_deep)}; }}"
        )
        self._preview_state_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;font-weight:600;background:transparent;border:none;"
        )
        self._before_title_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;font-weight:700;background:transparent;border:none;"
        )
        self._after_title_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;font-weight:700;background:transparent;border:none;"
        )
        self._progress.setStyleSheet(
            f"QProgressBar {{ background-color: {bg_deep}; border: 1px solid {border}; border-radius: 4px; text-align: center; color: transparent; height: 8px; }}"
            f"QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #8b5cf6); border-radius: 4px; }}"
        )
        self._prog_label.setStyleSheet(f"color: {accent}; font-weight: bold; font-size: 13px;")
        
        if hasattr(self, "_cache_hint"):
            self._cache_hint.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;"
            )

        self._style_form_controls()
        if hasattr(self, "_log_lbl"):
            self._log_lbl.setStyleSheet(
                f"font-size:13px;font-weight:700;color:{PALETTE['text_primary']};"
                "background:transparent;border:none;"
            )

    def _refresh_labels(self):
        self._hdr.setText(tr("iqe_title"))
        self._subhdr.setText(tr("iqe_config_title"))
        self._io_grp.setTitle("  " + tr("hash_input_group"))
        self._cfg_grp.setTitle("  " + tr("iqe_config_title"))
        self._exec_grp.setTitle("  " + tr("start"))
        self._log_lbl.setText(tr("analyzer_log_title"))
        self._task_lbl.setText(tr("iqe_task_label"))
        self._model_lbl.setText(tr("iqe_model_label"))
        self._op_lbl.setText(tr("iqe_operation_mode"))
        self._upscale_lbl.setText(tr("iqe_upscale_factor"))
        self._denoise_lbl.setText(tr("iqe_denoise_strength"))
        self._deblur_lbl.setText(tr("iqe_deblur_strength"))
        self._preclean_chk.setText(tr("iqe_preclean_enable"))
        self._preclean_strength_lbl.setText(tr("iqe_preclean_strength"))
        self._tile_chk.setText(tr("iqe_tile_enable"))
        self._tile_size_lbl.setText(tr("iqe_tile_size"))
        self._tile_overlap_lbl.setText(tr("iqe_tile_overlap"))
        self._dry_run_chk.setText(tr("iqe_dry_run"))
        self._start_btn.setText(tr("iqe_start"))
        self._cancel_btn.setText(tr("hash_cancel"))
        self._task_combo.setItemText(0, tr("iqe_task_super_resolution"))
        self._task_combo.setItemText(1, tr("iqe_task_denoise"))
        self._task_combo.setItemText(2, tr("iqe_task_deblur"))
        self._op_combo.setItemText(0, tr("ai_cls_mode_copy"))
        self._op_combo.setItemText(1, tr("ai_cls_mode_move"))
        self._before_title_lbl.setText(tr("iqe_before"))
        self._after_title_lbl.setText(tr("iqe_after"))
        if hasattr(self, "_preset_block") and hasattr(self._preset_block, "refresh_labels"):
            self._preset_block.refresh_labels()
        self._refresh_model_availability()
        self._refresh_preview()
        self._set_status_chip("ready")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_compare_preview()
