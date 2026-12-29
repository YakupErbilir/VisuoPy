"""Merge HSEmotion, PerceptCLIP, SigLIP 2, Florence-2, and Grounding DINO outputs into analyzer rows."""

from __future__ import annotations

import re
from typing import Any, Set

import numpy as np

from domain.use_cases.spatial_layout import (
    enrich_detections_with_spatial_metrics,
    summarize_spatial_detections,
)
from domain.use_cases.vision_semantic.siglip_scorer import (
    DEFAULT_SCENE_SIGLIP_LABELS,
    MAX_SIGLIP_ZERO_SHOT_LABELS,
)

# Analyzer: fixed SigLIP prompts order → stable export keys
SIGLIP_SCENE_KEYS: tuple[str, ...] = ("person", "animal", "object", "landscape")


def _bgr_to_pil(bgr: np.ndarray) -> Any:
    import cv2
    from PIL import Image

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def _sanitize_col(name: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name)).strip("_")
    return (s or "x")[:96]


def _siglip_export_stems(labels: list[str]) -> list[str]:
    """Excel-safe sütun kökleri; çakışmalarda ``_2``, ``_3`` … eklenir."""
    used: set[str] = set()
    stems: list[str] = []
    for lab in labels:
        base = _sanitize_col(lab) or "label"
        k = base
        n = 2
        while k in used:
            k = f"{base}_{n}"
            n += 1
        used.add(k)
        stems.append(k)
    return stems


def merge_vision_semantic_columns_into_row(
    row: dict[str, Any],
    metrics: Set[str],
    bgr: np.ndarray,
    *,
    emotic: Any | None,
    siglip: Any | None,
    blip: Any | None,
    perceptclip: Any | None = None,
    siglip_scene_labels: list[str] | None = None,
    grounding_dino: Any | None = None,
    florence_spatial_mode: str = "od",
    grounding_queries: list[str] | None = None,
    grounding_threshold: float = 0.30,
    depth_estimator: Any | None = None,
    deepgaze_predictor: Any | None = None,
    memorability_predictor: Any | None = None,
    itti_saliency_map: np.ndarray | None = None,
    aux_out: dict[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Mutates ``row`` in place and returns ``{source_name: enriched_spatial_items}``."""
    spatial_outputs: dict[str, list[dict[str, Any]]] = {}
    need = {
        "emotion_emotic",
        "emotion_perceptclip",
        "scene_siglip",
        "caption_blip",
        "caption_florence2",
        "ocr_florence2",
        "spatial_florence2",
        "spatial_grounding_dino",
        "depth_anything_v2",
        "saliency_deepgaze",
        "memorability_perceptclip",
    }.intersection(metrics)
    if not need:
        return spatial_outputs

    h, w = bgr.shape[:2]
    pil = _bgr_to_pil(bgr)

    if "emotion_emotic" in metrics:
        if emotic is None:
            row["Emotic_Error"] = "Model not loaded"
        else:
            try:
                r = emotic.predict(pil)
                row["Emotic_Dominant"] = r.dominant_label
                row["Emotic_Dominant_Score"] = round(r.dominant_score, 6)
                row["Emotic_Valence"] = round(r.valence, 6)
                row["Emotic_Arousal"] = round(r.arousal, 6)
                row["Emotic_VA_Source"] = str(getattr(r, "va_source", "anew_lookup"))
                for lbl, p in sorted(r.label_probs.items(), key=lambda x: x[0]):
                    key = "Emotic_Prob_" + _sanitize_col(lbl)
                    row[key] = round(float(p), 6)
            except Exception as e:
                row["Emotic_Error"] = str(e)

    if "emotion_perceptclip" in metrics:
        if perceptclip is None:
            row["PerceptCLIP_Error"] = "Model not loaded"
        else:
            try:
                r = perceptclip.predict(pil)
                row["PerceptCLIP_Dominant"] = r.dominant_label
                row["PerceptCLIP_Dominant_Score"] = round(r.dominant_score, 6)
                row["PerceptCLIP_Valence"] = round(r.valence, 6)
                row["PerceptCLIP_Arousal"] = round(r.arousal, 6)
                for lbl, p in sorted(r.label_probs.items(), key=lambda x: x[0]):
                    key = "PerceptCLIP_Prob_" + _sanitize_col(lbl)
                    row[key] = round(float(p), 6)
            except Exception as e:
                row["PerceptCLIP_Error"] = str(e)

    if "scene_siglip" in metrics:
        if siglip is None:
            row["SigLIP_Error"] = "Model not loaded"
        else:
            default_labels = list(DEFAULT_SCENE_SIGLIP_LABELS)
            raw_custom = (
                [str(x).strip() for x in siglip_scene_labels if str(x).strip()]
                if siglip_scene_labels
                else []
            )[:MAX_SIGLIP_ZERO_SHOT_LABELS]
            use_builtin_keys = (not raw_custom) or (raw_custom == default_labels)
            labels = default_labels if use_builtin_keys else raw_custom
            try:
                probs = siglip.score_labels(pil, labels)
                if probs.size != len(labels):
                    row["SigLIP_Error"] = "score size mismatch"
                else:
                    idx = int(np.argmax(probs))
                    row["SigLIP_Category_Score"] = round(float(probs[idx]), 6)
                    if use_builtin_keys:
                        row["SigLIP_Category"] = (
                            SIGLIP_SCENE_KEYS[idx]
                            if idx < len(SIGLIP_SCENE_KEYS)
                            else str(idx)
                        )
                        for i, k in enumerate(SIGLIP_SCENE_KEYS):
                            if i < len(probs):
                                row[f"SigLIP_Prob_{k}"] = round(float(probs[i]), 6)
                    else:
                        stems = _siglip_export_stems(labels)
                        row["SigLIP_Category"] = (
                            stems[idx] if idx < len(stems) else str(idx)
                        )
                        for i, stem in enumerate(stems):
                            if i < len(probs):
                                row[f"SigLIP_Prob_{stem}"] = round(float(probs[i]), 6)
                if hasattr(siglip, "score_affective_dimensions"):
                    vad = siglip.score_affective_dimensions(pil)
                    row["SigLIP2_Valence"] = vad["valence"]
                    row["SigLIP2_Arousal"] = vad["arousal"]
                    row["SigLIP2_Dominance"] = vad["dominance"]
            except Exception as e:
                row["SigLIP_Error"] = str(e)

    if "caption_florence2" in metrics or "caption_blip" in metrics:
        if blip is None:
            row["Florence2_Caption_Error"] = "Model not loaded"
        else:
            try:
                cap = blip.caption(pil)
                row["Florence2_Caption"] = cap
            except Exception as e:
                row["Florence2_Caption_Error"] = str(e)

    if "ocr_florence2" in metrics:
        if blip is None or not hasattr(blip, "detect_ocr"):
            row["OCR_Error"] = "Model not loaded"
        else:
            try:
                ocr = blip.detect_ocr(pil)
                row["OCR_Has_Text"] = bool(ocr.get("has_text", False))
                row["OCR_Text_Count"] = int(ocr.get("count", 0))
                row["OCR_Text_Summary"] = " | ".join(
                    str(t) for t in (ocr.get("texts") or [])[:15]
                )
            except Exception as e:
                row["OCR_Error"] = str(e)

    if "spatial_florence2" in metrics:
        if blip is None or not hasattr(blip, "detect_spatial"):
            row["Spatial_Florence2_Error"] = "Model not loaded"
        else:
            try:
                raw_dets = blip.detect_spatial(pil, mode=florence_spatial_mode)
                enriched = enrich_detections_with_spatial_metrics(raw_dets, w, h)
                row.update(
                    summarize_spatial_detections(
                        enriched,
                        prefix="Spatial_Florence2",
                        image_w=w,
                        image_h=h,
                    )
                )
                spatial_outputs["florence2"] = enriched
            except Exception as e:
                row["Spatial_Florence2_Error"] = str(e)

    if "spatial_grounding_dino" in metrics:
        if grounding_dino is None:
            row["Spatial_GroundingDINO_Error"] = "Model not loaded"
        else:
            try:
                raw_dets = grounding_dino.detect(
                    pil,
                    queries=grounding_queries,
                    box_threshold=grounding_threshold,
                )
                enriched = enrich_detections_with_spatial_metrics(raw_dets, w, h)
                row.update(
                    summarize_spatial_detections(
                        enriched,
                        prefix="Spatial_GroundingDINO",
                        image_w=w,
                        image_h=h,
                    )
                )
                spatial_outputs["grounding_dino"] = enriched
            except Exception as e:
                row["Spatial_GroundingDINO_Error"] = str(e)

    if "depth_anything_v2" in metrics:
        if depth_estimator is None:
            row["Depth_Error"] = "Model not loaded"
        else:
            try:
                from domain.use_cases.vision_semantic.depth_anything_estimator import (
                    compute_depth_metrics,
                )

                depth_map = depth_estimator.predict_depth_map(pil)
                row.update(compute_depth_metrics(depth_map))
                if aux_out is not None:
                    aux_out["depth_map"] = depth_map
            except Exception as e:
                row["Depth_Error"] = str(e)

    if "saliency_deepgaze" in metrics:
        if deepgaze_predictor is None:
            row["DeepGaze_Error"] = "Model not loaded"
        else:
            try:
                from domain.use_cases.vision_semantic.deepgaze_saliency import (
                    compute_fixation_metrics,
                )

                dg_map = deepgaze_predictor.predict_saliency_map(pil)
                row.update(compute_fixation_metrics(dg_map, itti_map=itti_saliency_map))
                if aux_out is not None:
                    aux_out["deepgaze_map"] = dg_map
            except Exception as e:
                row["DeepGaze_Error"] = str(e)

    if "memorability_perceptclip" in metrics:
        if memorability_predictor is None:
            row["Memorability_Error"] = "Model not loaded"
        else:
            try:
                score, tier = memorability_predictor.predict(pil)
                row["Memorability_Score"] = score
                row["Memorability_Tier"] = tier
            except Exception as e:
                row["Memorability_Error"] = str(e)

    return spatial_outputs
