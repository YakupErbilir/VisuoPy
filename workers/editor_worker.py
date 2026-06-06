"""
Editor worker: preview (QImage) and batch 2-pass LAB/spatial pipeline.
"""

from __future__ import annotations

import gc
import logging
from pathlib import Path

import sys
import numpy as np
from PySide6.QtCore import QObject, Signal

from application.services.editor_job import bgr_to_preview_qimage
from utils.translations import tr
from domain.use_cases.editor_batch_pass1 import (
    EditorBatchPass1Acc,
    editor_batch_pass1_add_image,
    editor_batch_pass1_finalize,
    editor_batch_pass1_needs,
)
from domain.use_cases.editor_io import decode_bgr_from_path, encode_bgr_to_path, encode_sf_lossless_to_path
from domain.use_cases.editor_pipeline_dispatch import apply_editor_pipeline_step
from domain.use_cases.editor_legacy_transform import apply_legacy_ui_flags
from domain.use_cases.editor_batch_pass2 import apply_batch_pass2_spatial_lab
from domain.use_cases.editor_postprocess import (
    apply_chromatic_if_enabled,
    apply_lms_opponent_if_enabled,
    apply_science_stack,
    apply_simultaneous_if_enabled,
)
from domain.use_cases.worker_fs import list_supported_image_files

from .file_mode import FileMode
from .gc_policy import GC_BATCH_INTERVAL

logger = logging.getLogger(__name__)

class EditorWorker(QObject):
    """
    Backend worker for image processing. Runs on a separate QThread.
    - _process_preview: Applies selected filters to a single image and emits a QImage for live UI preview.
    - _process_batch: 2-Pass architecture. Pass 1 collects global statistics (FFT, Mean Lum/RMS) to prevent OOM. Pass 2 applies transformations and saves to disk.
    """

    progress = Signal(int)
    log_message = Signal(str, str)
    preview_ready = Signal(object)
    finished = Signal(bool)
    error = Signal(str)

    def __init__(self, mode: FileMode, is_preview: bool, params: dict):
        super().__init__()
        self._mode = mode
        self._is_preview = is_preview
        self._params = params
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            if self._is_preview:
                self._process_preview()
            else:
                self._process_batch()
        except Exception as e:
            logger.exception("EditorWorker failed")
            self.error.emit(str(e))
            self.finished.emit(False)

    def _process_preview(self) -> None:
        p = Path(self._params.get("single_path", ""))
        if not p.is_file():
            self.error.emit(tr("editor_error_no_file"))
            self.finished.emit(False)
            return

        bgr = decode_bgr_from_path(p)
        if bgr is None:
            self.error.emit(tr("editor_error_image_read"))
            self.finished.emit(False)
            return

        res = self._apply_single_transform(bgr)
        self.preview_ready.emit(bgr_to_preview_qimage(res))
        self.finished.emit(True)
        gc.collect()

    def _apply_single_transform(self, bgr: np.ndarray) -> np.ndarray:
        pipeline = self._params.get("pipeline", [])
        if pipeline:
            return self._apply_pipeline(bgr, pipeline)
        return self._apply_legacy_transform(bgr)

    def _apply_pipeline(self, bgr: np.ndarray, pipeline: list) -> np.ndarray:
        res_bgr = bgr.copy()
        for filt in pipeline:
            ftype = filt.get("type", "")
            fparams = filt.get("params", {})
            res_bgr = apply_editor_pipeline_step(res_bgr, ftype, fparams)
        return res_bgr

    def _apply_legacy_transform(self, bgr: np.ndarray) -> np.ndarray:
        res_bgr = apply_legacy_ui_flags(bgr, self._params)
        return self._apply_editor_neuro_tail(res_bgr, include_lms_opponent=False)

    def _apply_editor_neuro_tail(self, res_bgr: np.ndarray, *, include_lms_opponent: bool) -> np.ndarray:
        res_bgr = apply_science_stack(res_bgr, {})
        res_bgr = apply_chromatic_if_enabled(
            res_bgr,
            {
                "enabled": self._params.get("do_chromatic", False),
                "temp": self._params.get("chrom_temp", 6500),
            },
        )
        res_bgr = apply_simultaneous_if_enabled(
            res_bgr,
            {
                "enabled": self._params.get("do_simultaneous", False),
                "radius": self._params.get("sim_radius", 10),
            },
        )
        if include_lms_opponent and self._params.get("do_lms"):
            res_bgr = apply_lms_opponent_if_enabled(
                res_bgr,
                {
                    "enabled": True,
                    "channel": self._params.get("lms_channel", 0),
                },
            )
        return res_bgr

    def _process_batch(self):
        in_dir = Path(self._params.get("folder_path", ""))
        out_dir = Path(self._params.get("out_dir", ""))

        if not in_dir.is_dir() or not out_dir.is_dir():
            self.error.emit(tr("editor_error_invalid_folders"))
            self.finished.emit(False)
            return

        image_paths = list_supported_image_files(in_dir)
        total = len(image_paths)
        if total == 0:
            self.error.emit(tr("editor_error_no_images"))
            self.finished.emit(False)
            return

        self.log_message.emit(tr("editor_processing_started").format(count=total), "info")

        mean_amp = None
        global_l_mean = 0.0
        global_l_std = 0.0

        needs_pass1 = editor_batch_pass1_needs(self._params)
        if needs_pass1:
            self.log_message.emit(tr("editor_pass1_started"), "info")
            acc = EditorBatchPass1Acc()
            for idx, p in enumerate(image_paths):
                if self._cancel:
                    self.log_message.emit(tr("cancelled"), "warn")
                    self.finished.emit(False)
                    return
                self.progress.emit(int((idx / total) * 30))
                bgr = decode_bgr_from_path(p)
                if bgr is None:
                    continue
                st = editor_batch_pass1_add_image(acc, bgr, self._params)
                if st == "sf_size_mismatch":
                    self.log_message.emit(
                        tr("editor_warning_size_diff").format(name=p.name), "warn"
                    )
                gc.collect()

            fin = editor_batch_pass1_finalize(acc, self._params)
            if fin == "no_spectrum":
                self.error.emit(tr("editor_error_no_spectrum"))
                self.finished.emit(False)
                return
            mean_amp, global_l_mean, global_l_std = fin
            if acc.valid_lum_count > 0:
                self.log_message.emit(
                    tr("editor_global_stats").format(
                        l_mean=global_l_mean, contrast=global_l_std
                    ),
                    "info",
                )

        self.log_message.emit(tr("editor_pass2_started"), "info")
        for idx, p in enumerate(image_paths):
            if self._cancel:
                self.log_message.emit(tr("cancelled"), "warn")
                self.finished.emit(False)
                return

            self.progress.emit(30 + int((idx / total) * 70))

            bgr = decode_bgr_from_path(p)
            if bgr is None:
                self.log_message.emit(tr("editor_skipped").format(name=p.name), "err")
                continue

            res_bgr = apply_batch_pass2_spatial_lab(
                bgr,
                self._params,
                mean_amp=mean_amp,
                global_l_mean=global_l_mean,
                global_l_std=global_l_std,
            )
            res_bgr = self._apply_editor_neuro_tail(res_bgr, include_lms_opponent=True)

            out_p = out_dir / p.name
            sf_mode = self._params.get("sf_batch_mode", 0)
            _is_phys_sf = self._params.get("do_sf", False) and sf_mode in (1, 2, 3, 4)
            _save_ok = (
                encode_sf_lossless_to_path(res_bgr, out_p)
                if _is_phys_sf
                else encode_bgr_to_path(res_bgr, out_p)
            )
            if not _save_ok:
                self.log_message.emit(tr("editor_save_failed").format(name=p.name), "err")

            del bgr, res_bgr
            if (idx + 1) % GC_BATCH_INTERVAL == 0:
                gc.collect()

        self.progress.emit(100)
        self.log_message.emit(tr("editor_process_completed"), "ok")
        self.finished.emit(True)
