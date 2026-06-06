"""Load optional Torch/HF predictors for analyzer metrics."""

from __future__ import annotations

from typing import AbstractSet, Any, Callable

from domain.use_cases.vision_semantic.blip_captioner import BlipCaptioner
from domain.use_cases.vision_semantic.device_util import pick_torch_device
from domain.use_cases.vision_semantic.emotic_predictor import EmoticPredictor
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
    },
)

def load_vision_semantic_predictors(
    selected_metrics: AbstractSet[str],
    *,
    emotic_model_id: str,
    siglip_model_id: str,
    blip_model_id: str,
    perceptclip_repo_id: str,
    device_override: str | None = None,
    stage_callback: Callable[[str, int], None] | None = None,
) -> tuple[Any | None, Any | None, Any | None, Any | None, list[tuple[str, ...]]]:
    """
    Return ``(emotic, siglip, blip, perceptclip, effects)`` — unused slots stay ``None``.

    ``effects`` follow ``load_analysis_inference_state`` tuples.
    """
    effects: list[tuple[str, ...]] = []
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

    emotic: Any | None = None
    siglip: Any | None = None
    blip: Any | None = None
    perceptclip: Any | None = None

    stages: list[tuple[str, str]] = []
    if "emotion_emotic" in need:
        stages.append(("emotion_emotic", "analyzer_loading_emotic_short"))
    if "emotion_perceptclip" in need:
        stages.append(("emotion_perceptclip", "analyzer_loading_perceptclip_short"))
    if "scene_siglip" in need:
        stages.append(("scene_siglip", "analyzer_loading_siglip_short"))
    if "caption_blip" in need:
        stages.append(("caption_blip", "analyzer_loading_blip_short"))

    total_stages = max(1, len(stages))

    def _emit_stage(stage_key: str) -> None:
        if not stage_callback:
            return
        idx = 0
        for i, (_metric, key) in enumerate(stages, start=1):
            if key == stage_key:
                idx = i
                break
        # keep room for post-load image processing progress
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

    if "caption_blip" in need:
        mid = blip_model_id
        try:
            _emit_stage("analyzer_loading_blip_short")
            blip = BlipCaptioner(mid, device)
            effects.append(
                (
                    "log_tr",
                    "vision_blip_loaded",
                    "ok",
                    {"model": mid, "device": device},
                )
            )
        except Exception as e:
            effects.append(
                ("log_tr", "vision_blip_load_error", "err", {"error": str(e), "model": mid})
            )

    return emotic, siglip, blip, perceptclip, effects
