"""
YERB Suite - Image Resizer Panel
Adapted from yerb_suite_main.py
"""
from PySide6.QtCore import Qt, QThread, Signal, QObject
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QProgressBar, QComboBox, QCheckBox, QSpinBox,
    QSlider, QMessageBox, QFileDialog, QScrollArea, QFrame,
    QDoubleSpinBox
)

import sys
import os
import traceback
from pathlib import Path

from PIL import Image, ImageOps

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

# [AI_AGENT_NOTE]: ResizeWorker workers.py'den import ediliyor - duplikasyon kalktı
from workers.workers import ResizeWorker, FileMode, file_mode_to_json, parse_file_mode
from application.services.profile_service import measure_input_bytes

# ResizeWorker class removed - imported from workers.workers

class ResizerPanel(QWidget):
    """Resizer Panel - from yerb_suite_main.py"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode   = FileMode.BATCH
        self._thread: QThread | None = None
        self._worker: ResizeWorker | None = None
        self._runner = WorkerRunner(self)

        # Scroll wrapper
        _outer = QVBoxLayout(self)
        _outer.setContentsMargins(0, 0, 0, 0)
        _outer.setSpacing(0)
        _scroll = QScrollArea()
        _scroll.setWidgetResizable(True)
        _scroll.setFrameShape(QFrame.Shape.NoFrame)
        _inner = QWidget()
        root = QVBoxLayout(_inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        _scroll.setWidget(_inner)
        _outer.addWidget(_scroll)

        self._hdr = QLabel(tr("resizer_title"))
        self._hdr.setWordWrap(True)
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        root.addWidget(self._hdr)
        root.addWidget(Divider())

        # ── Profil Yönetimi ──
        # PresetBlock - teknik ID "resizer" kullan (çeviri bağımsız)
        self._preset_block = PresetBlock("resizer", self.get_params, self.set_params)
        
        # Dil değişikliğine kaydol
        register_language_change_callback(self._refresh_labels)
        root.addLayout(self._preset_block)
        root.addWidget(Divider())

        main_row = QHBoxLayout()
        main_row.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(12)

        # I/O
        self._io_grp = SectionGroup(tr("hash_input_group"))
        io_lay  = QVBoxLayout(self._io_grp)
        self._input_batch  = folder_row(io_lay, tr("hash_folder_label"), tr("placeholder_input_folder"))
        self._input_single = file_row(io_lay, tr("hash_file_label"), tr("placeholder_input_file"))
        self._input_single.setVisible(False)
        self._output_edit  = folder_row(io_lay, tr("scenario_output"), tr("placeholder_output_folder"))
        left.addWidget(self._io_grp)

        # Size group
        self._size_grp = SectionGroup(tr("resizer_mode_pixels"))
        size_lay = QVBoxLayout(self._size_grp)

        # Size mode tabs
        mode_row = QHBoxLayout()
        self._mode_lbl = QLabel(tr("resizer_mode_pixels"))
        self._mode_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._size_mode_combo = QComboBox()
        self._size_mode_combo.addItems([tr("resizer_mode_px"), tr("resizer_mode_percent")])
        self._size_mode_combo.currentIndexChanged.connect(self._on_size_mode_changed)
        mode_row.addWidget(self._mode_lbl)
        mode_row.addWidget(self._size_mode_combo)
        mode_row.addStretch()
        size_lay.addLayout(mode_row)

        # Pixel controls
        self._px_widget = QWidget()
        self._px_widget.setObjectName("sectionRowShell")
        px_vlay = QVBoxLayout(self._px_widget)
        px_vlay.setContentsMargins(0, 4, 0, 0)
        px_vlay.setSpacing(8)

        # Row 1: width + height
        px_row1 = QHBoxLayout()
        px_row1.setSpacing(10)
        self._w_lbl = QLabel(tr("resizer_width"))
        self._w_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._width_spin = QSpinBox()
        self._width_spin.setRange(1, 20000)
        self._width_spin.setValue(1920)
        self._width_spin.setSingleStep(10)
        self._width_spin.setMinimumWidth(90)
        self._h_lbl = QLabel(tr("resizer_height"))
        self._h_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._height_spin = QSpinBox()
        self._height_spin.setRange(1, 20000)
        self._height_spin.setValue(1080)
        self._height_spin.setSingleStep(10)
        self._height_spin.setMinimumWidth(90)
        px_row1.addWidget(self._w_lbl)
        px_row1.addWidget(self._width_spin)
        px_row1.addSpacing(12)
        px_row1.addWidget(self._h_lbl)
        px_row1.addWidget(self._height_spin)
        px_row1.addStretch()
        px_vlay.addLayout(px_row1)

        # Row 2: method + preset
        px_row2 = QHBoxLayout()
        px_row2.setSpacing(10)
        self._m_lbl = QLabel(tr("resizer_method"))
        self._m_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._method_combo = QComboBox()
        # Metod combo - index'e göre teknik ID: 0=stretch, 1=crop
        self._method_combo.addItems([tr("resizer_method_stretch"), tr("resizer_method_crop")])
        self._method_combo.setProperty("tech_ids", ["stretch", "crop"])
        self._preset_lbl = QLabel(tr("resizer_preset"))
        self._preset_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._preset_combo = QComboBox()
        self._preset_combo.addItems([
            tr("resizer_preset_custom"),
            tr("resizer_preset_fhd"),
            tr("resizer_preset_hd"),
            tr("resizer_preset_qhd"),
            tr("resizer_preset_4k"),
            tr("resizer_preset_square_1024"),
            tr("resizer_preset_square_512"),
            tr("resizer_preset_shine"),
        ])
        self._preset_combo.currentIndexChanged.connect(self._on_preset)
        px_row2.addWidget(self._m_lbl)
        px_row2.addWidget(self._method_combo)
        px_row2.addSpacing(12)
        px_row2.addWidget(self._preset_lbl)
        px_row2.addWidget(self._preset_combo, 1)
        px_row2.addStretch()
        px_vlay.addLayout(px_row2)

        size_lay.addWidget(self._px_widget)

        # Ratio controls
        self._ratio_widget = QWidget()
        self._ratio_widget.setObjectName("sectionRowShell")
        ratio_lay = QHBoxLayout(self._ratio_widget)
        ratio_lay.setContentsMargins(0, 0, 0, 0)
        self._ratio_lbl = QLabel(tr("resizer_scale_ratio"))
        self._ratio_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._ratio_spin = QDoubleSpinBox()
        self._ratio_spin.setRange(1.0, 400.0)
        self._ratio_spin.setValue(50.0)
        self._ratio_spin.setSingleStep(5.0)
        self._ratio_spin.setSuffix(" %")
        self._ratio_spin.setFixedWidth(110)
        ratio_lay.addWidget(self._ratio_lbl)
        ratio_lay.addWidget(self._ratio_spin)
        ratio_lay.addStretch()
        self._ratio_widget.setVisible(False)
        size_lay.addWidget(self._ratio_widget)
        left.addWidget(self._size_grp)

        # Rotation group
        self._rot_grp = SectionGroup(tr("resizer_rotation_group"))
        rot_lay = QVBoxLayout(self._rot_grp)

        deg_row = QHBoxLayout()
        self._deg_lbl = QLabel(tr("resizer_rotation_angle"))
        self._deg_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._rotate_spin = QDoubleSpinBox()
        self._rotate_spin.setRange(-359.0, 359.0)
        self._rotate_spin.setValue(0.0)
        self._rotate_spin.setSuffix("°")
        self._rotate_spin.setSingleStep(90.0)
        self._rotate_spin.setFixedWidth(90)

        self._angle_combo_lbl = QLabel(tr("resizer_quick_angle"))
        self._angle_combo_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._angle_combo = QComboBox()
        self._angle_combo.addItems(["0°", "90°", "180°", "270°", "-90°", "45°", "-45°"])
        self._angle_combo.currentIndexChanged.connect(self._on_angle_preset)

        deg_row.addWidget(self._deg_lbl)
        deg_row.addWidget(self._rotate_spin)
        deg_row.addWidget(self._angle_combo_lbl)
        deg_row.addWidget(self._angle_combo)
        deg_row.addStretch()
        rot_lay.addLayout(deg_row)

        # Rotation checkboxes
        chk_row = QHBoxLayout()
        self._vert_to_hor_chk = QCheckBox(tr("resizer_auto_vert_to_hor"))
        self._hor_to_vert_chk = QCheckBox(tr("resizer_auto_hor_to_vert"))
        chk_row.addWidget(self._vert_to_hor_chk)
        chk_row.addWidget(self._hor_to_vert_chk)
        chk_row.addStretch()
        rot_lay.addLayout(chk_row)

        self._rot_hint = QLabel(tr("resizer_rotation_hint"))
        self._rot_hint.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:10px;background:transparent;border:none;")
        rot_lay.addWidget(self._rot_hint)
        left.addWidget(self._rot_grp)

        # Format & Quality
        self._fmt_grp = SectionGroup(tr("resizer_format_quality"))
        fmt_lay = QHBoxLayout(self._fmt_grp)
        fmt_lay.setSpacing(14)

        self._fmt_lbl = QLabel(tr("resizer_format_label"))
        self._fmt_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._fmt_combo = QComboBox()
        # Format combo - index'e göre teknik ID
        self._fmt_combo.addItems(["JPEG", "PNG", "BMP", "TIFF", "WEBP"])
        self._fmt_combo.setProperty("tech_ids", ["JPEG", "PNG", "BMP", "TIFF", "WEBP"])
        self._fmt_combo.currentTextChanged.connect(self._on_fmt_changed)

        self._qual_lbl = QLabel(tr("resizer_quality_label"))
        self._qual_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._quality_spin = QSpinBox()
        self._quality_spin.setRange(1, 100)
        self._quality_spin.setValue(92)
        self._quality_spin.setFixedWidth(70)

        for w in (self._fmt_lbl, self._fmt_combo, self._qual_lbl, self._quality_spin):
            fmt_lay.addWidget(w)
        fmt_lay.addStretch()
        left.addWidget(self._fmt_grp)

        # Buttons + Progress
        btn_row = QHBoxLayout()
        self._start_btn  = StyledButton(tr("resizer_start"), "primary")
        self._start_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._cancel_btn = StyledButton(tr("resizer_cancel"), "ghost")
        self._cancel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._cancel_btn.setEnabled(False)
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._cancel_btn)
        btn_row.addStretch()
        left.addLayout(btn_row)

        prog_row = QHBoxLayout()
        self._progress   = QProgressBar()
        self._progress.setObjectName("thinProgress")
        self._progress.setTextVisible(False)
        self._status_lbl = QLabel(tr("resizer_ready"))
        self._status_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;")
        prog_row.addWidget(self._progress, 1)
        left.addLayout(prog_row)
        left.addWidget(self._status_lbl)

        # Right: log
        right = QVBoxLayout()
        self._log_lbl = QLabel(tr("resizer_log_title"))
        self._log_lbl.setStyleSheet(f"font-size:12px;font-weight:600;color:{PALETTE['text_secondary']};background:transparent;border:none;")
        right.addWidget(self._log_lbl)
        self._log = LogPanel()
        right.addWidget(self._log, 1)

        main_row.addLayout(left, 3)
        main_row.addLayout(right, 2)
        root.addLayout(main_row, 1)

        # Connections
        self._start_btn.clicked.connect(self._start)
        self._cancel_btn.clicked.connect(self._cancel)

        register_theme_refresh_callback(self._refresh_resizer_chrome)
        self._refresh_resizer_chrome()
        self._refresh_labels()

    def _refresh_resizer_chrome(self):
        bg_deep = PALETTE.get("bg_deep", "#0f172a")
        bg_card = PALETTE.get("bg_card", "#1e293b")
        border = PALETTE.get("border", "#334155")
        accent = PALETTE.get("accent_purple", "#8b5cf6")

        self._hdr.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {PALETTE['text_primary']}; "
            "background: transparent; border: none; padding: 2px 0 6px 0;"
        )
        self._mode_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._w_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._h_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._m_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._preset_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._ratio_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._deg_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._angle_combo_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._rot_hint.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:10px;background:transparent;border:none;")
        self._fmt_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._qual_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._status_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;background:transparent;border:none;")
        self._log_lbl.setStyleSheet(f"font-size:12px;font-weight:600;color:{PALETTE['text_secondary']};background:transparent;border:none;")

        group_qss = build_intersect_groupbox_qss(selector="QGroupBox", radius=12, margin_top=18, title_left=14, title_font_size=12)
        input_style = (
            f"{group_qss}"
            f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{"
            f"  background-color: {bg_deep};"
            f"  color: {PALETTE['text_primary']};"
            f"  border: 1px solid {border};"
            f"  border-radius: 6px;"
            f"  padding: 8px 12px;"
            f"  font-size: 13px;"
            f"}}"
            f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{"
            f"  border: 1px solid {accent};"
            f"  background-color: {bg_card};"
            f"}}"
            f"QProgressBar#thinProgress {{"
            f"  background-color: {bg_deep}; border: none; border-radius: 2px; height: 4px;"
            f"}}"
            f"QProgressBar#thinProgress::chunk {{"
            f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {PALETTE.get('accent_blue', accent)}, stop:1 {accent});"
            f"  border-radius: 2px;"
            f"}}"
        )
        # Birikimli QSS birikmesini önlemek için tam değiştir (her tema yenilemede append yok).
        self.setStyleSheet(input_style)

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            mode = FileMode.BATCH if mode == BatchSingleMode.BATCH else FileMode.SINGLE
        self._mode = mode
        self._input_batch.setVisible(mode == FileMode.BATCH)
        self._input_single.setVisible(mode == FileMode.SINGLE)

    def get_params(self) -> dict:
        vert_to_hor = self._vert_to_hor_chk.isChecked()
        hor_to_vert = self._hor_to_vert_chk.isChecked()
        rotate_deg  = self._rotate_spin.value()
        size_mode_str = "ratio" if self._size_mode_combo.currentIndex() == 1 else "px"
        tech_ids = self._method_combo.property("tech_ids") or ["stretch", "crop"]
        midx = self._method_combo.currentIndex()
        method_str = (
            tech_ids[midx]
            if isinstance(tech_ids, list) and 0 <= midx < len(tech_ids)
            else ("crop" if midx == 1 else "stretch")
        )
        fmt = self._fmt_combo.currentText()
        return {
            "mode": file_mode_to_json(self._mode),
            "size_mode": size_mode_str,
            "width": self._width_spin.value(),
            "height": self._height_spin.value(),
            "ratio": self._ratio_spin.value(),
            "vert_to_hor": vert_to_hor,
            "hor_to_vert": hor_to_vert,
            "rotate_deg": rotate_deg,
            "resize_method": method_str,
            "format": fmt,
            "quality": self._quality_spin.value(),
            "folder_path": self._input_batch.text().strip(),
            "single_path": self._input_single.text().strip(),
            "output_dir": self._output_edit.text().strip(),
        }

    def set_params(self, p: dict):
        """Restore Resizer panel from a saved preset dict."""
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p["mode"]))
        if "folder_path" in p:
            self._input_batch.setText(str(p.get("folder_path") or ""))
        if "single_path" in p:
            self._input_single.setText(str(p.get("single_path") or ""))
        if "output_dir" in p:
            self._output_edit.setText(str(p.get("output_dir") or ""))
        if "size_mode" in p:
            self._size_mode_combo.setCurrentIndex(0 if p["size_mode"] == "px" else 1)
        if "width" in p:   self._width_spin.setValue(p["width"])
        if "height" in p:  self._height_spin.setValue(p["height"])
        if "ratio" in p:   self._ratio_spin.setValue(p["ratio"])
        if "vert_to_hor" in p: self._vert_to_hor_chk.setChecked(p["vert_to_hor"])
        if "hor_to_vert" in p: self._hor_to_vert_chk.setChecked(p["hor_to_vert"])
        if "rotate_deg" in p:  self._rotate_spin.setValue(p["rotate_deg"])
        if "resize_method" in p:
            idx = 1 if p["resize_method"] == "crop" else 0
            self._method_combo.setCurrentIndex(idx)
        if "format" in p:
            fmt = p["format"].lstrip(".")
            self._fmt_combo.setCurrentText(fmt.upper())
        if "quality" in p: self._quality_spin.setValue(p["quality"])

    def _on_size_mode_changed(self, idx: int):
        px_mode = (idx == 0)
        self._px_widget.setVisible(px_mode)
        self._ratio_widget.setVisible(not px_mode)

    def _on_preset(self, idx: int):
        presets = {1: (1920, 1080), 2: (1280, 720), 3: (2560, 1440),
                   4: (3840, 2160), 5: (1024, 1024), 6: (512, 512), 7: (1439, 573)}
        if idx in presets:
            self._width_spin.setValue(presets[idx][0])
            self._height_spin.setValue(presets[idx][1])

    def _on_angle_preset(self, idx: int):
        angles = [0.0, 90.0, 180.0, 270.0, -90.0, 45.0, -45.0]
        if 0 <= idx < len(angles):
            self._rotate_spin.setValue(angles[idx])

    def _on_fmt_changed(self, fmt: str):
        has_quality = fmt in ("JPEG", "WEBP")
        self._quality_spin.setVisible(has_quality)

    def _start(self):
        if self._runner.is_running():
            self._runner.cancel_and_wait()

        in_path = (self._input_batch.text().strip() if self._mode == FileMode.BATCH
                   else self._input_single.text().strip())
        out_path = self._output_edit.text().strip()

        if not in_path:
            QMessageBox.warning(self, tr("warning_title"), tr("resizer_error_no_input"))
            return
        if self._mode == FileMode.BATCH and not os.path.isdir(in_path):
            QMessageBox.warning(self, tr("warning_title"), tr("resizer_error_invalid_folder"))
            return
        if self._mode == FileMode.SINGLE and not os.path.isfile(in_path):
            QMessageBox.warning(self, tr("warning_title"), tr("resizer_error_invalid_file"))
            return
        if not out_path:
            QMessageBox.warning(self, tr("warning_title"), tr("resizer_error_no_output"))
            return

        vert_to_hor = self._vert_to_hor_chk.isChecked()
        hor_to_vert = self._hor_to_vert_chk.isChecked()
        rotate_deg  = self._rotate_spin.value()

        size_mode_str = "ratio" if self._size_mode_combo.currentIndex() == 1 else "px"
        # Teknik ID'yi property'den al, çevrilmiş metinden değil
        method_str = self._method_combo.property("tech_ids")[self._method_combo.currentIndex()]

        params = {
            "input_path":   in_path,
            "output_dir":   out_path,
            "mode":         self._mode,
            "size_mode":    size_mode_str,
            "width":        self._width_spin.value(),
            "height":       self._height_spin.value(),
            "ratio":        self._ratio_spin.value(),
            "vert_to_hor":  vert_to_hor,
            "hor_to_vert":  hor_to_vert,
            "rotate_deg":   rotate_deg,
            "resize_method": method_str,
            "format":       self._fmt_combo.currentText(),
            "quality":      self._quality_spin.value(),
        }

        self._log.clear_log()
        self._progress.setRange(0, 0)
        self._status_lbl.setText(tr("processing"))
        self._start_btn.setEnabled(False)
        self._cancel_btn.setEnabled(True)

        self._log.append_log(
            tr("resizer_log_start").format(
                size_mode=size_mode_str.upper(),
                v2h=vert_to_hor,
                h2v=hor_to_vert,
                fmt=params["format"],
            ),
            "info",
        )

        self._last_input_path = in_path
        self._worker = ResizeWorker(params)
        self._runner.start(
            self._worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_thread_finished,
        )
        event_bus.publish("worker.started", {"panel": "resizer"})

    def _bind_worker_signals(self, worker: ResizeWorker):
        worker.log.connect(lambda m, l: self._log.append_log(m, l))
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_worker_error)

    def _on_thread_finished(self):
        # worker.finished olayı _on_finished içinde metriklerle yayınlanır.
        pass

    def _on_progress(self, cur: int, total: int):
        self._progress.setRange(0, total)
        self._progress.setValue(cur)

    def _on_finished(self, ok: int, fail: int):
        self._start_btn.setEnabled(True)
        self._cancel_btn.setEnabled(False)
        summary = f"✔ {ok} {tr('completed')}"
        if fail:
            summary += f"  |  ✘ {fail} {tr('error')}"
        self._status_lbl.setText(summary)
        self._log.append_log(f"{tr('completed')} — {summary}", "ok")
        event_bus.publish(
            "worker.finished",
            {
                "panel": "resizer",
                "processed": int(ok),
                "total": int(ok + fail),
                "errors": int(fail),
                "error": None if int(fail) <= 0 else "worker_partial_fail",
                "bytes_input": measure_input_bytes(getattr(self, "_last_input_path", None)),
            },
        )

    def _on_worker_error(self, error_text: str):
        # Keep UI operable even when worker hits unexpected exceptions.
        self._log.append_log(error_text, "err")
        self._start_btn.setEnabled(True)
        self._cancel_btn.setEnabled(False)
        self._status_lbl.setText(tr("error"))

    def _cancel(self):
        self._runner.cancel_and_wait()
        self._start_btn.setEnabled(True)
        self._cancel_btn.setEnabled(False)
        self._status_lbl.setText(tr("cancelled"))
        event_bus.publish("worker.cancelled", {"panel": "resizer"})

    def _refresh_labels(self):
        """Dil değişikliğinde etiketleri yenile"""
        # Başlık
        if hasattr(self, '_hdr'):
            self._hdr.setText(tr("resizer_title"))
        # PresetBlock
        if hasattr(self, '_preset_block') and hasattr(self._preset_block, 'refresh_labels'):
            self._preset_block.refresh_labels()
        # SectionGroup başlıkları
        if hasattr(self, '_io_grp'):
            self._io_grp.setTitle(tr("hash_input_group"))
        if hasattr(self, '_size_grp'):
            self._size_grp.setTitle(tr("resizer_mode_pixels"))
        if hasattr(self, '_rot_grp'):
            self._rot_grp.setTitle(tr("resizer_rotation_group"))
        if hasattr(self, '_fmt_grp'):
            self._fmt_grp.setTitle(tr("resizer_format_quality"))
        # InputRow etiket ve placeholder'ları
        if hasattr(self, '_input_batch'):
            self._input_batch.setLabel(tr("hash_folder_label"))
            self._input_batch.setPlaceholderText(tr("placeholder_input_folder"))
        if hasattr(self, '_input_single'):
            self._input_single.setLabel(tr("hash_file_label"))
            self._input_single.setPlaceholderText(tr("placeholder_input_file"))
        if hasattr(self, '_output_edit'):
            self._output_edit.setLabel(tr("scenario_output"))
            self._output_edit.setPlaceholderText(tr("placeholder_output_folder"))
        # QLabel etiketleri
        if hasattr(self, '_mode_lbl'):
            self._mode_lbl.setText(tr("resizer_mode_pixels"))
        if hasattr(self, '_w_lbl'):
            self._w_lbl.setText(tr("resizer_width"))
        if hasattr(self, '_h_lbl'):
            self._h_lbl.setText(tr("resizer_height"))
        if hasattr(self, '_m_lbl'):
            self._m_lbl.setText(tr("resizer_method"))
        if hasattr(self, '_preset_lbl'):
            self._preset_lbl.setText(tr("resizer_preset"))
        if hasattr(self, '_ratio_lbl'):
            self._ratio_lbl.setText(tr("resizer_scale_ratio"))
        if hasattr(self, '_deg_lbl'):
            self._deg_lbl.setText(tr("resizer_rotation_angle"))
        if hasattr(self, '_angle_combo_lbl'):
            self._angle_combo_lbl.setText(tr("resizer_quick_angle"))
        if hasattr(self, '_rot_hint'):
            self._rot_hint.setText(tr("resizer_rotation_hint"))
        if hasattr(self, '_fmt_lbl'):
            self._fmt_lbl.setText(tr("resizer_format_label"))
        if hasattr(self, '_qual_lbl'):
            self._qual_lbl.setText(tr("resizer_quality_label"))
        if hasattr(self, '_log_lbl'):
            self._log_lbl.setText(tr("resizer_log_title"))
        if hasattr(self, '_status_lbl'):
            self._status_lbl.setText(tr("resizer_ready"))
        # QComboBox item'ları
        if hasattr(self, '_size_mode_combo'):
            self._size_mode_combo.blockSignals(True)
            current = self._size_mode_combo.currentIndex()
            self._size_mode_combo.clear()
            self._size_mode_combo.addItems([tr("resizer_mode_px"), tr("resizer_mode_percent")])
            self._size_mode_combo.setCurrentIndex(current)
            self._size_mode_combo.blockSignals(False)
        if hasattr(self, '_method_combo'):
            self._method_combo.blockSignals(True)
            current = self._method_combo.currentIndex()
            self._method_combo.clear()
            self._method_combo.addItems([tr("resizer_method_stretch"), tr("resizer_method_crop")])
            self._method_combo.setProperty("tech_ids", ["stretch", "crop"])
            self._method_combo.setCurrentIndex(current)
            self._method_combo.blockSignals(False)
        if hasattr(self, '_preset_combo'):
            self._preset_combo.blockSignals(True)
            current = self._preset_combo.currentIndex()
            self._preset_combo.clear()
            self._preset_combo.addItems([
                tr("resizer_preset_custom"),
                tr("resizer_preset_fhd"),
                tr("resizer_preset_hd"),
                tr("resizer_preset_qhd"),
                tr("resizer_preset_4k"),
                tr("resizer_preset_square_1024"),
                tr("resizer_preset_square_512"),
                tr("resizer_preset_shine"),
            ])
            self._preset_combo.setCurrentIndex(current)
            self._preset_combo.blockSignals(False)
        # QCheckBox metinleri
        if hasattr(self, '_vert_to_hor_chk'):
            self._vert_to_hor_chk.setText(tr("resizer_auto_vert_to_hor"))
        if hasattr(self, '_hor_to_vert_chk'):
            self._hor_to_vert_chk.setText(tr("resizer_auto_hor_to_vert"))
        # Buton metinleri
        if hasattr(self, '_start_btn'):
            self._start_btn.setText(tr("resizer_start"))
        if hasattr(self, '_cancel_btn'):
            self._cancel_btn.setText(tr("resizer_cancel"))
