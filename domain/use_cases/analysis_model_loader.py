"""
Load OpenCV + ONNXRuntime resources for AnalysisWorker (Haar, saliency, NAPS, RT-DETR, seg).

Pure orchestration: returns handles plus structured log/graceful side-effects for the worker to emit.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from typing import AbstractSet, Any, Callable

import cv2

from domain.use_cases.analyzer_metrics import get_naps_categories
from domain.use_cases.vision_semantic.loader import (
    load_grounding_dino_detector,
    load_phase2_predictors,
    load_vision_semantic_predictors,
)
from domain.use_cases.model_cache_paths import model_cache_dir_for
from utils.config_manager import (
    check_segmentation_onnx_path,
    default_vision_blip_hf_id,
    default_vision_deepgaze_hf_id,
    default_vision_depth_anything_hf_id,
    default_vision_dinov2_hf_id,
    default_vision_emotic_hf_id,
    default_vision_florence2_hf_id,
    default_vision_grounding_dino_hf_id,
    default_vision_memorability_hf_id,
    default_vision_perceptclip_hf_id,
    default_vision_rtdetr_hf_id,
    default_vision_siglip_hf_id,
)
from domain.use_cases.vision_semantic.device_util import pick_torch_device
from domain.use_cases.vision_semantic.rtdetr_detector import RTDetrDetector

@dataclass
class AnalysisInferenceState:
    face_cascade: Any | None
    saliency_model: Any | None
    onnx_session: Any | None
    naps_categories: list[str] | None
    onnx_session_hq: Any | None
    naps_categories_hq: list[str] | None
    yolo_session: Any | None
    yolo_input_name: str | None
    seg_session: Any | None
    seg_input_name: str | None
    emotic_predictor: Any | None
    siglip_scorer: Any | None
    blip_captioner: Any | None
    perceptclip_predictor: Any | None
    rtdetr_detector: Any | None
    grounding_dino_detector: Any | None = None
    depth_estimator: Any | None = None
    dinov2_embedder: Any | None = None
    deepgaze_predictor: Any | None = None
    memorability_predictor: Any | None = None

def _graceful(panel: str, reason: str, **extra: Any) -> dict[str, Any]:
    return {"panel": panel, "reason": reason, **extra}

_log_ort = logging.getLogger(__name__)

def create_onnx_inference_session(model_path: str) -> Any:
    """
    ONNX Runtime oturumu: mümkünse hızlandırıcı
    (CUDA / DirectML / CoreML (macOS) / ROCm / TensorRT), aksi CPU.

    Not: Bazı sistemlerde CUDA provider listede görünse bile (eksik DLL vb.) açılışta
    başarısız olabilir. Bu yüzden zincirde diğer provider'lar da sırayla denenir;
    tüm GPU zinciri başarısız olursa yalnızca ``CPUExecutionProvider`` ile tek deneme.
    """
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    available = set(ort.get_available_providers())
    providers: list[Any] = []
    if "CUDAExecutionProvider" in available:
        providers.append(("CUDAExecutionProvider", {"device_id": 0}))
    if "DmlExecutionProvider" in available:
        providers.append("DmlExecutionProvider")
    if "CoreMLExecutionProvider" in available:
        # Apple: ANE / GPU hızlandırma (masaüstü PyPI onnxruntime sürümlerinde varsa)
        providers.append("CoreMLExecutionProvider")
    if "ROCMExecutionProvider" in available:
        providers.append("ROCMExecutionProvider")
    if "TensorrtExecutionProvider" in available:
        providers.append("TensorrtExecutionProvider")
    providers.append("CPUExecutionProvider")
    try:
        return ort.InferenceSession(
            model_path, sess_options=so, providers=providers
        )
    except Exception as e:
        _log_ort.warning(
            "ONNX session accelerate chain failed for %s (%s); retrying CPU-only",
            model_path,
            e,
        )
        return ort.InferenceSession(
            model_path,
            sess_options=so,
            providers=["CPUExecutionProvider"],
        )

def _win_short_path(path: str) -> str | None:
    """Non-ASCII paths: OpenCV Haar yükleyicisi boş kalabiliyor; 8.3 kısa yol denenir."""
    if sys.platform != "win32":
        return None
    from ctypes import create_unicode_buffer, windll  # type: ignore[misc, attr-defined]

    buf = create_unicode_buffer(32768)
    k32 = windll.kernel32
    p = str(path)
    n = k32.GetShortPathNameW(p, buf, 32768)  # type: ignore[operator, attr-defined]
    if 0 < n < 32768:
        return str(buf.value)
    return None

def _cascade_from_path(cascade_path: str) -> Any | None:
    if not cascade_path or not os.path.isfile(cascade_path):
        return None
    cc = cv2.CascadeClassifier(cascade_path)
    if not cc.empty():
        return cc
    # Windows: Unicode (ör. Masaüstü/OneDrive) yol adlarında sınıf boş kalabiliyor
    if sys.platform == "win32":
        short = _win_short_path(cascade_path)
        if short and short != cascade_path:
            cc2 = cv2.CascadeClassifier(short)
            if not cc2.empty():
                return cc2
        tdir = tempfile.gettempdir()
        if tdir:
            dest = os.path.join(tdir, "visuopy_haarcascade_frontalface_default.xml")
            try:
                shutil.copy2(cascade_path, dest)
                cc3 = cv2.CascadeClassifier(dest)
                if not cc3.empty():
                    return cc3
            except OSError:
                pass
    return None

def _load_haarcascade_frontalface() -> Any | None:
    """
    ``cv2.CascadeClassifier`` must load a real XML. In PyInstaller ``cv2.data.haarcascades``
    often points to a missing path unless ``cv2`` data is collected; try fallbacks and
    verify ``.empty()``.

    (cv2 4.8+ bundle'da bu XML ``cv2/data/`` altında; ``haarcascades/`` alt klasörü
    yok. Windows'ta Unicode yol: ``--collect-data`` yeter olsa da sınıf ``.empty()``
    kalabilir; kısa yol / temp ASCII yolu denenir.)
    """
    name = "haarcascade_frontalface_default.xml"
    candidates: list[str] = []
    seen: set[str] = set()
    try:
        d = cv2.data.haarcascades
        if d:
            p0 = os.path.join(d, name)
            if p0 not in seen:
                seen.add(p0)
                candidates.append(p0)
    except Exception as e:
        _log_ort.debug("cv2.data.haarcascades probe failed: %s", e)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        me = sys._MEIPASS
        for p in (
            os.path.join(me, "cv2", "data", "haarcascades", name),
            os.path.join(me, "cv2", "data", name),
        ):
            if p not in seen:
                seen.add(p)
                candidates.append(p)
        try:
            for root, _dirs, files in os.walk(me):
                if name in files:
                    w = os.path.join(root, name)
                    if w not in seen:
                        seen.add(w)
                        candidates.append(w)
        except OSError:
            pass
    for path in candidates:
        cc = _cascade_from_path(path)
        if cc is not None:
            return cc
    return None

def load_analysis_inference_state(
    selected_metrics: AbstractSet[str],
    *,
    resolve_onnx_classifier_path: Callable[[], str | None],
    resolve_onnx_classifier_hq_path: Callable[[], str | None],
    get_models_base_dir: Callable[[], str],
    on_loading_stage: Callable[[str, int], None] | None = None,
    detection_mode: str = "quality",
) -> tuple[AnalysisInferenceState, list[tuple[str, ...]]]:
    """
    Build Haar cascade, optional saliency, and ONNX sessions requested by `selected_metrics`.

    ``resolve_onnx_classifier_path`` / ``resolve_onnx_classifier_hq_path`` /
    ``get_models_base_dir`` uygulama tarafından sağlanmalıdır
    (``check_onnx_model`` / ``check_onnx_classifier_hq`` / ``get_models_dir``).
    ONNX dosya önceliği (seg/HQ): ``utils.config_manager.resolve_prefer_accurate`` —
    GPU hızlandırıcısı varsa daha büyük modeller önce; ``VISUOPY_ONNX_PREFER_ACCURATE`` ile elle ayar.

    Second return value: side-effect tuples for AnalysisWorker:
    - ``("log_tr", translation_key, level, format_kwargs_dict)``
    - ``("log_raw", message, level)``
    - ``("graceful", payload_dict)`` — spread into ``notify_graceful_degradation(**payload_dict)``
    """
    effects: list[tuple[str, ...]] = []

    face_cascade = _load_haarcascade_frontalface()
    if face_cascade is None:
        effects.append(
            ("log_tr", "analyzer_haar_cascade_unavailable", "warn", {}),
        )
    try:
        saliency_model = cv2.saliency.StaticSaliencyFineGrained_create()
    except AttributeError:
        saliency_model = None

    onnx_session: Any | None = None
    naps_categories: list[str] | None = None
    onnx_session_hq: Any | None = None
    naps_categories_hq: list[str] | None = None
    yolo_session: Any | None = None
    yolo_input_name: str | None = None
    seg_session: Any | None = None
    seg_input_name: str | None = None
    rtdetr_detector: Any | None = None

    if "classification_mobilenet" in selected_metrics or "classification_mobilevit" in selected_metrics:
        try:
            model_path = os.environ.get("VISUOPY_ONNX_MODEL_PATH")
            if not model_path:
                model_path = resolve_onnx_classifier_path()
                if model_path:
                    os.environ["VISUOPY_ONNX_MODEL_PATH"] = model_path

            if model_path and os.path.exists(model_path):
                onnx_session = create_onnx_inference_session(model_path)
                version = "V3-Large" if "v3" in model_path.lower() else "V2"
                prov = (
                    onnx_session.get_providers()[0]
                    if onnx_session.get_providers()
                    else "?"
                )
                effects.append(
                    (
                        "log_tr",
                        "onnx_model_loaded",
                        "ok",
                        {
                            "version": version,
                            "name": os.path.basename(model_path),
                            "provider": prov,
                        },
                    )
                )
                out_shape = onnx_session.get_outputs()[0].shape
                num_classes = out_shape[1] if len(out_shape) > 1 else 9
                naps_categories = get_naps_categories(num_classes)
            else:
                effects.append(("log_tr", "onnx_model_not_found", "warn", {}))
                effects.append(
                    (
                        "graceful",
                        _graceful("analyzer", "onnx_model_missing", source="analysis_worker"),
                    )
                )
        except Exception as e:
            effects.append(("log_tr", "onnx_model_error", "err", {"error": str(e)}))
            effects.append(
                (
                    "graceful",
                    _graceful(
                        "analyzer",
                        "onnx_load_error",
                        error=str(e),
                        source="analysis_worker",
                    ),
                )
            )

    if "classification_imagenet_hq" in selected_metrics:
        try:
            hq_path = resolve_onnx_classifier_hq_path()
            if hq_path and os.path.isfile(hq_path):
                onnx_session_hq = create_onnx_inference_session(hq_path)
                prov = (
                    onnx_session_hq.get_providers()[0]
                    if onnx_session_hq.get_providers()
                    else "?"
                )
                effects.append(
                    (
                        "log_tr",
                        "onnx_hq_model_loaded",
                        "ok",
                        {
                            "name": os.path.basename(hq_path),
                            "provider": prov,
                        },
                    )
                )
                out_shape = onnx_session_hq.get_outputs()[0].shape
                num_classes_hq = out_shape[1] if len(out_shape) > 1 else 1000
                naps_categories_hq = get_naps_categories(num_classes_hq)
            else:
                effects.append(("log_tr", "onnx_hq_model_not_found", "warn", {}))
                effects.append(
                    (
                        "graceful",
                        _graceful(
                            "analyzer",
                            "onnx_hq_model_missing",
                            source="analysis_worker",
                        ),
                    )
                )
        except Exception as e:
            effects.append(
                ("log_tr", "onnx_hq_model_error", "err", {"error": str(e)})
            )
            effects.append(
                (
                    "graceful",
                    _graceful(
                        "analyzer",
                        "onnx_hq_load_error",
                        error=str(e),
                        source="analysis_worker",
                    ),
                )
            )

    if "object_detection" in selected_metrics and detection_mode == "quality":
        rtdetr_id = default_vision_rtdetr_hf_id()
        if not model_cache_dir_for(rtdetr_id).exists():
            effects.append(
                (
                    "log_tr",
                    "analyzer_rtdetr_cache_required",
                    "warn",
                    {"model": rtdetr_id},
                )
            )
        else:
            try:
                if on_loading_stage:
                    on_loading_stage("analyzer_loading_rtdetr_short", 55)
                rtdetr_detector = RTDetrDetector(
                    rtdetr_id,
                    pick_torch_device(None),
                )
                effects.append(
                    (
                        "log_tr",
                        "analyzer_rtdetr_loaded",
                        "ok",
                        {"name": rtdetr_id},
                    )
                )
            except Exception as e:
                effects.append(
                    ("log_tr", "analyzer_rtdetr_error", "warn", {"error": str(e)})
                )

    if "semantic_segmentation" in selected_metrics:
        try:
            seg_path = check_segmentation_onnx_path()
            if seg_path and os.path.isfile(seg_path):
                seg_session = create_onnx_inference_session(seg_path)
                seg_input_name = seg_session.get_inputs()[0].name
                prov = (
                    seg_session.get_providers()[0]
                    if seg_session.get_providers()
                    else "?"
                )
                effects.append(
                    (
                        "log_tr",
                        "segmentation_model_loaded",
                        "ok",
                        {
                            "name": os.path.basename(seg_path),
                            "provider": prov,
                        },
                    )
                )
            else:
                effects.append(("log_tr", "segmentation_model_not_found", "warn", {}))
                effects.append(
                    ("graceful", _graceful("analyzer", "segmentation_model_missing"))
                )
        except Exception as e:
            effects.append(("log_raw", f"Segmentation yükleme hatası: {e}", "err"))
            effects.append(
                (
                    "graceful",
                    _graceful(
                        "analyzer",
                        "segmentation_load_error",
                        error=str(e),
                        source="analysis_worker",
                    ),
                )
            )

    emotic_predictor, siglip_scorer, blip_captioner, perceptclip_predictor, vs_effects = (
        load_vision_semantic_predictors(
            selected_metrics,
            emotic_model_id=default_vision_emotic_hf_id(),
            siglip_model_id=default_vision_siglip_hf_id(),
            blip_model_id=default_vision_blip_hf_id(),
            florence2_model_id=default_vision_florence2_hf_id(),
            perceptclip_repo_id=default_vision_perceptclip_hf_id(),
            stage_callback=on_loading_stage,
        )
    )
    effects.extend(vs_effects)

    grounding_dino_detector: Any | None = None
    if "spatial_grounding_dino" in selected_metrics:
        gd_id = default_vision_grounding_dino_hf_id()
        grounding_dino_detector, gd_effects = load_grounding_dino_detector(gd_id)
        effects.extend(gd_effects)

    depth_est, dinov2_emb, deepgaze_pred, mem_pred, p2_effects = load_phase2_predictors(
        selected_metrics,
        depth_model_id=default_vision_depth_anything_hf_id(),
        dinov2_model_id=default_vision_dinov2_hf_id(),
        deepgaze_model_id=default_vision_deepgaze_hf_id(),
        memorability_model_id=default_vision_memorability_hf_id(),
    )
    effects.extend(p2_effects)

    state = AnalysisInferenceState(
        face_cascade=face_cascade,
        saliency_model=saliency_model,
        onnx_session=onnx_session,
        naps_categories=naps_categories,
        onnx_session_hq=onnx_session_hq,
        naps_categories_hq=naps_categories_hq,
        yolo_session=yolo_session,
        yolo_input_name=yolo_input_name,
        seg_session=seg_session,
        seg_input_name=seg_input_name,
        emotic_predictor=emotic_predictor,
        siglip_scorer=siglip_scorer,
        blip_captioner=blip_captioner,
        perceptclip_predictor=perceptclip_predictor,
        rtdetr_detector=rtdetr_detector,
        grounding_dino_detector=grounding_dino_detector,
        depth_estimator=depth_est,
        dinov2_embedder=dinov2_emb,
        deepgaze_predictor=deepgaze_pred,
        memorability_predictor=mem_pred,
    )
    return state, effects

def apply_analysis_load_effects(
    effects: list[tuple[str, ...]],
    *,
    log_message: Any,
    notify_graceful: Any,
    tr: Any,
) -> None:
    """Apply side-effects from `load_analysis_inference_state` (worker wiring)."""
    for ev in effects:
        kind = ev[0]
        if kind == "log_tr":
            _, key, level, fmt_kwargs = ev
            log_message.emit(tr(key).format(**fmt_kwargs), level)
        elif kind == "log_raw":
            _, message, level = ev
            log_message.emit(message, level)
        elif kind == "graceful":
            payload = ev[1]
            notify_graceful(**payload)
