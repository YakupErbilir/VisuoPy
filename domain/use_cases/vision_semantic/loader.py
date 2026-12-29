"""Load optional Torch/HF/ONNX predictors for analyzer metrics."""

from __future__ import annotations

from typing import AbstractSet, Any, Callable

from domain.use_cases.vision_semantic.device_util import pick_torch_device
from domain.use_cases.vision_semantic.emotic_predictor import EmoticPredictor
from domain.use_cases.vision_semantic.florence2_analyzer import Florence2Analyzer
from domain.use_cases.vision_semantic.grounding_dino_detector import (
    GroundingDinoDetector,
)
from domain.use_cases.vision_semantic.perceptclip_emotions_predictor import (
    PerceptclipEmotionsPredictor,
)
from domain.use_cases.vision_semantic.siglip_scorer import SiglipScorer

VISION_SEMANTIC_METRICS = frozenset(
    {
        "emotion_emotic",
        "emotion_perceptclip",
        "scene_siglip",
        "caption_blip",
        "caption_florence2",
        "ocr_florence2",
        "spatial_florence2",
        "spatial_grounding_dino",
        "depth_anything_v2",
        "similarity_dinov2",
        "saliency_deepgaze",
        "memorability_perceptclip",
    },
)

_FLORENCE_METRICS = frozenset(
    {"caption_blip", "caption_florence2", "ocr_florence2", "spatial_florence2"}
)


def load_vision_semantic_predictors(
    selected_metrics: AbstractSet[str],
    *,
    emotic_model_id: str,
    siglip_model_id: str,
    blip_model_id: str,
    perceptclip_repo_id: str,
    florence2_model_id: str | None = None,
    grounding_dino_model_id: str | None = None,
    device_override: str | None = None,
    stage_callback: Callable[[str, int], None] | None = None,
) -> tuple[Any | None, Any | None, Any | None, Any | None, list[tuple[Any, ...]]]:
    """
    Backward-compatible loader returning ``(emotic, siglip, florence_or_blip, perceptclip, effects)``.

    For Grounding DINO, use ``load_grounding_dino_detector()``.
    """
    effects: list[tuple[Any, ...]] = []
    need = VISION_SEMANTIC_METRICS.intersection(selected_metrics)
    if not need:
        return None, None, None, None, effects

    try:
        import torch  # noqa: F401
    except Exception as e:
        effects.append(
            (
                "log_tr",
                "vision_semantic_torch_missing",
                "err",
                {"error": str(e)},
            )
        )
        return None, None, None, None, effects

    device = pick_torch_device(device_override)
    florence_id = (florence2_model_id or blip_model_id or "").strip()

    emotic: Any | None = None
    siglip: Any | None = None
    florence: Any | None = None
    perceptclip: Any | None = None

    need_florence = bool(_FLORENCE_METRICS.intersection(need))

    stages: list[tuple[str, str]] = []
    if "emotion_emotic" in need:
        stages.append(("emotion_emotic", "analyzer_loading_emotic_short"))
    if "emotion_perceptclip" in need:
        stages.append(("emotion_perceptclip", "analyzer_loading_perceptclip_short"))
    if "scene_siglip" in need:
        stages.append(("scene_siglip", "analyzer_loading_siglip_short"))
    if need_florence:
        stages.append(("caption_florence2", "analyzer_loading_blip_short"))

    total_stages = max(1, len(stages))

    def _emit_stage(stage_key: str) -> None:
        if not stage_callback:
            return
        idx = 0
        for i, (_metric, key) in enumerate(stages, start=1):
            if key == stage_key:
                idx = i
                break
        pct = min(90, 10 + int((idx / total_stages) * 70))
        stage_callback(stage_key, pct)

    if "emotion_emotic" in need:
        mid = emotic_model_id
        try:
            _emit_stage("analyzer_loading_emotic_short")
            emotic = EmoticPredictor(mid, device)
            effects.append(
                (
                    "log_tr",
                    "vision_emotic_loaded",
                    "ok",
                    {"model": mid, "device": device},
                )
            )
        except Exception as e:
            effects.append(
                (
                    "log_tr",
                    "vision_emotic_load_error",
                    "err",
                    {"error": str(e), "model": mid},
                )
            )

    if "emotion_perceptclip" in need:
        rid = perceptclip_repo_id
        try:
            _emit_stage("analyzer_loading_perceptclip_short")
            perceptclip = PerceptclipEmotionsPredictor(rid, device)
            effects.append(
                (
                    "log_tr",
                    "vision_perceptclip_loaded",
                    "ok",
                    {"model": rid, "device": device},
                )
            )
        except Exception as e:
            effects.append(
                (
                    "log_tr",
                    "vision_perceptclip_load_error",
                    "err",
                    {"error": str(e), "model": rid},
                )
            )

    if "scene_siglip" in need:
        mid = siglip_model_id
        try:
            _emit_stage("analyzer_loading_siglip_short")
            siglip = SiglipScorer(mid, device)
            effects.append(
                (
                    "log_tr",
                    "vision_siglip_loaded",
                    "ok",
                    {"model": mid, "device": device},
                )
            )
        except Exception as e:
            effects.append(
                ("log_tr", "vision_siglip_load_error", "err", {"error": str(e), "model": mid})
            )

    if need_florence and florence_id:
        try:
            _emit_stage("analyzer_loading_blip_short")
            florence = Florence2Analyzer(florence_id, device)
            effects.append(
                (
                    "log_raw",
                    f"Florence-2 loaded ({florence_id}, device={device})",
                    "ok",
                )
            )
        except Exception as e:
            effects.append(
                (
                    "log_raw",
                    f"Florence-2 load error ({florence_id}): {e}",
                    "err",
                )
            )

    return emotic, siglip, florence, perceptclip, effects


def load_grounding_dino_detector(
    model_id: str,
    *,
    device_override: str | None = None,
) -> tuple[GroundingDinoDetector | None, list[tuple[Any, ...]]]:
    effects: list[tuple[Any, ...]] = []
    device = pick_torch_device(device_override)
    try:
        detector = GroundingDinoDetector(model_id, device)
        effects.append(
            ("log_raw", f"Grounding DINO loaded ({model_id}, device={device})", "ok")
        )
        return detector, effects
    except Exception as e:
        effects.append(
            ("log_raw", f"Grounding DINO load error ({model_id}): {e}", "err")
        )
        return None, effects


def load_phase2_predictors(
    selected_metrics: AbstractSet[str],
    *,
    depth_model_id: str,
    dinov2_model_id: str,
    deepgaze_model_id: str,
    memorability_model_id: str,
    device_override: str | None = None,
) -> tuple[Any | None, Any | None, Any | None, Any | None, list[tuple[Any, ...]]]:
    """Load optional Phase 2 predictors: (depth, dinov2, deepgaze, memorability, effects)."""
    effects: list[tuple[Any, ...]] = []
    device = pick_torch_device(device_override)
    depth_est: Any | None = None
    dinov2_emb: Any | None = None
    deepgaze: Any | None = None
    memorability: Any | None = None

    if "depth_anything_v2" in selected_metrics:
        try:
            from domain.use_cases.vision_semantic.depth_anything_estimator import (
                DepthAnythingEstimator,
            )

            depth_est = DepthAnythingEstimator(depth_model_id, device)
            effects.append(
                ("log_raw", f"Depth Anything V2 loaded ({depth_model_id}, device={device})", "ok")
            )
        except Exception as e:
            effects.append(
                ("log_raw", f"Depth Anything V2 load error ({depth_model_id}): {e}", "err")
            )

    if "similarity_dinov2" in selected_metrics:
        try:
            from domain.use_cases.vision_semantic.dinov2_embedder import Dinov2Embedder

            dinov2_emb = Dinov2Embedder(dinov2_model_id, device)
            effects.append(
                ("log_raw", f"DINOv2 loaded ({dinov2_model_id}, device={device})", "ok")
            )
        except Exception as e:
            effects.append(
                ("log_raw", f"DINOv2 load error ({dinov2_model_id}): {e}", "err")
            )

    if "saliency_deepgaze" in selected_metrics:
        try:
            from domain.use_cases.vision_semantic.deepgaze_saliency import (
                DeepGazeSaliencyPredictor,
            )

            deepgaze = DeepGazeSaliencyPredictor(deepgaze_model_id, device)
            effects.append(
                ("log_raw", f"DeepGaze IIE loaded ({deepgaze_model_id}, device={device})", "ok")
            )
        except Exception as e:
            effects.append(
                ("log_raw", f"DeepGaze IIE load error ({deepgaze_model_id}): {e}", "err")
            )

    if "memorability_perceptclip" in selected_metrics:
        try:
            from domain.use_cases.vision_semantic.perceptclip_memorability_predictor import (
                PerceptclipMemorabilityPredictor,
            )

            memorability = PerceptclipMemorabilityPredictor(memorability_model_id, device)
            effects.append(
                (
                    "log_raw",
                    f"PerceptCLIP Memorability loaded ({memorability_model_id}, device={device})",
                    "ok",
                )
            )
        except Exception as e:
            effects.append(
                (
                    "log_raw",
                    f"PerceptCLIP Memorability load error ({memorability_model_id}): {e}",
                    "err",
                )
            )

    return depth_est, dinov2_emb, deepgaze, memorability, effects
