"""
Analysis worker: numpy metrics + optional ONNX (classification, YOLO, segmentation).
"""

from __future__ import annotations

import gc
import logging
import traceback
from pathlib import Path

import sys
from PySide6.QtCore import QObject, Signal

from application.services.app_config_service import app_config
from utils.config_manager import check_onnx_classifier_hq
from application.services.graceful_degradation import notify_graceful_degradation
from utils.translations import tr
from domain.use_cases.analysis_model_loader import (
    apply_analysis_load_effects,
    load_analysis_inference_state,
)
from domain.use_cases.analyzer_metrics import (
    compute_numpy_metrics,
    merge_onnx_branch_columns_into_row,
    saliency_map_from_opencv_or_numpy,
)
from domain.use_cases.analyzer_vision_semantic import (
    merge_vision_semantic_columns_into_row,
)
from domain.use_cases.analyzer_preprocess import (
    AnalyzerPreprocessConfig,
    load_bgr_for_analysis,
    normalize_preprocess_config,
)
from domain.use_cases.vision_semantic.siglip_scorer import MAX_SIGLIP_ZERO_SHOT_LABELS
from domain.use_cases.worker_fs import analysis_image_paths

from .file_mode import FileMode
from .gc_policy import GC_BATCH_INTERVAL

logger = logging.getLogger(__name__)

def _normalize_detection_threshold(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.35
    return max(0.01, min(0.99, v))

def _normalize_siglip_focus_profile(value) -> str:
    s = str(value or "").strip().lower()
    return s if s in ("default", "custom") else "default"

def _normalize_siglip_custom_prompts(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for x in raw:
        t = str(x).strip()
        if t:
            out.append(t)
    return out[:MAX_SIGLIP_ZERO_SHOT_LABELS]

class AnalysisWorker(QObject):
    progress = Signal(int)
    log_message = Signal(str, str)
    loading_stage = Signal(str)
    loading_progress = Signal(int)
    image_done = Signal(dict)
    finished = Signal(list)
    error = Signal(str)

    def __init__(
        self,
        path: str,
        mode: FileMode,
        selected_metrics: set,
        preprocess: AnalyzerPreprocessConfig | dict | None = None,
        detection_mode: str = "quality",
        detection_threshold: float | None = None,
        siglip_focus_profile: str = "default",
        siglip_custom_prompts: list[str] | None = None,
    ):
        super().__init__()
        self._path = path
        self._mode = mode
        self._metrics = selected_metrics
        self._preprocess = normalize_preprocess_config(preprocess)
        dm = str(detection_mode or "quality").strip().lower()
        if dm == "fast":
            dm = "quality"
        self._detection_mode = dm if dm in {"quality", "off"} else "quality"
        self._detection_threshold = _normalize_detection_threshold(
            detection_threshold if detection_threshold is not None else 0.35
        )
        self._siglip_focus_profile = _normalize_siglip_focus_profile(siglip_focus_profile)
        self._siglip_custom_prompts = _normalize_siglip_custom_prompts(
            siglip_custom_prompts
        )
        self._cancel = False
        self._face_cascade = None
        self._saliency_model = None
        self._onnx_session = None
        self._naps_categories = None
        self._onnx_session_hq = None
        self._naps_categories_hq = None
        self._yolo_session = None
        self._yolo_input_name = None
        self._seg_session = None
        self._seg_input_name = None
        self._emotic_predictor = None
        self._siglip_scorer = None
        self._blip_captioner = None
        self._perceptclip_predictor = None
        self._rtdetr_detector = None

    def _siglip_scene_labels_for_merge(self) -> list[str] | None:
        if self._siglip_focus_profile != "custom":
            return None
        if not self._siglip_custom_prompts:
            return None
        return list(self._siglip_custom_prompts)

    def _load_models(self):
        """Thread içinde ağır model yükleme — UI donmasın."""
        self.loading_stage.emit(tr("analyzer_loading_models_short"))
        self.loading_progress.emit(5)
        self.log_message.emit(tr("analyzer_loading_models"), "info")
        cfg = app_config()
        state, effects = load_analysis_inference_state(
            self._metrics,
            resolve_onnx_classifier_path=cfg.check_onnx_model,
            resolve_onnx_classifier_hq_path=check_onnx_classifier_hq,
            get_models_base_dir=cfg.get_models_dir,
            on_loading_stage=lambda key, pct: (
                self.loading_stage.emit(tr(key)),
                self.loading_progress.emit(int(pct)),
            ),
            detection_mode=self._detection_mode,
        )
        self._face_cascade = state.face_cascade
        self._saliency_model = state.saliency_model
        self._onnx_session = state.onnx_session
        self._naps_categories = state.naps_categories
        self._onnx_session_hq = state.onnx_session_hq
        self._naps_categories_hq = state.naps_categories_hq
        self._yolo_session = state.yolo_session
        self._yolo_input_name = state.yolo_input_name
        self._seg_session = state.seg_session
        self._seg_input_name = state.seg_input_name
        self._emotic_predictor = state.emotic_predictor
        self._siglip_scorer = state.siglip_scorer
        self._blip_captioner = state.blip_captioner
        self._perceptclip_predictor = state.perceptclip_predictor
        self._rtdetr_detector = state.rtdetr_detector
        apply_analysis_load_effects(
            effects,
            log_message=self.log_message,
            notify_graceful=notify_graceful_degradation,
            tr=tr,
        )
        self.loading_stage.emit(tr("analyzer_models_ready_short"))
        self.loading_progress.emit(95)
        self.log_message.emit(tr("analyzer_models_ready"), "ok")

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self._load_models()
            self._process()
        except Exception:
            exc_info = traceback.format_exc()
            logger.exception("AnalysisWorker processing failed")
            self.error.emit(exc_info)
            self.finished.emit([])

    def _process(self):
        p = Path(self._path)
        folder_mode = self._mode == FileMode.BATCH
        image_paths = analysis_image_paths(p, folder_mode=folder_mode)

        if self._mode == FileMode.SINGLE and not image_paths:
            self.log_message.emit(tr("unsupported_file_format"), "warn")
            self.finished.emit([])
            return

        total = len(image_paths)
        if total == 0:
            self.log_message.emit(tr("no_supported_images"), "warn")
            self.finished.emit([])
            return

        self.log_message.emit(
            tr("analyzer_processing_images").format(count=total), "info"
        )
        results = []

        for idx, img_path in enumerate(image_paths):
            if self._cancel:
                self.log_message.emit(tr("cancelled"), "warn")
                break
            self.log_message.emit(
                tr("analyzer_processing_file").format(
                    current=idx + 1, total=total, name=img_path.name
                ),
                "info",
            )
            try:
                row = self._analyze(img_path, self._metrics)
                results.append(row)
                self.image_done.emit(row)
            except Exception as e:
                self.log_message.emit(tr("analyzer_error").format(error=e), "err")
                error_row = {
                    "Filename": img_path.name,
                    "Error": str(e),
                    "Width_px": 0,
                    "Height_px": 0,
                }
                results.append(error_row)
                self.image_done.emit(error_row)

            self.progress.emit(int((idx + 1) / total * 100))

            if (idx + 1) % GC_BATCH_INTERVAL == 0:
                gc.collect()

        self.log_message.emit(
            tr("analyzer_finished").format(processed=len(results), total=total),
            "ok",
        )
        self.finished.emit(results)

    def _analyze(self, img_path: Path, metrics: set) -> dict:
        bgr = load_bgr_for_analysis(img_path, self._preprocess)
        if bgr is None:
            raise ValueError("Görsel okunamadı (bozuk veya desteklenmiyor).")

        H, W = bgr.shape[:2]
        row = {"Filename": img_path.name, "Width_px": W, "Height_px": H}

        saliency_map = None
        if "saliency" in metrics:
            saliency_map = saliency_map_from_opencv_or_numpy(bgr, self._saliency_model)

        row.update(
            compute_numpy_metrics(
                metrics, img_path, bgr, self._face_cascade, saliency_map=saliency_map
            )
        )

        merge_onnx_branch_columns_into_row(
            row,
            metrics,
            bgr,
            image_h=H,
            image_w=W,
            onnx_session=self._onnx_session,
            naps_categories=self._naps_categories,
            onnx_session_hq=self._onnx_session_hq,
            naps_categories_hq=self._naps_categories_hq,
            yolo_session=self._yolo_session,
            yolo_input_name=self._yolo_input_name,
            seg_session=self._seg_session,
            seg_input_name=self._seg_input_name,
            detection_mode=self._detection_mode,
            rtdetr_detector=self._rtdetr_detector,
            detection_threshold=self._detection_threshold,
        )

        merge_vision_semantic_columns_into_row(
            row,
            metrics,
            bgr,
            emotic=self._emotic_predictor,
            siglip=self._siglip_scorer,
            blip=self._blip_captioner,
            perceptclip=self._perceptclip_predictor,
            siglip_scene_labels=self._siglip_scene_labels_for_merge(),
        )

        return row
