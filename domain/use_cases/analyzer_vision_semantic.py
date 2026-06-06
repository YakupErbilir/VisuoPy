"""Merge EMOTIC-style, PerceptCLIP Emotions, SigLIP, and BLIP outputs into analyzer rows."""

from __future__ import annotations

import re
from typing import Any, Set

import numpy as np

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
) -> None:
    """Mutates ``row`` in place."""
    need = {
        "emotion_emotic",
        "emotion_perceptclip",
        "scene_siglip",
        "caption_blip",
    }.intersection(metrics)
    if not need:
        return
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
            use_builtin_keys = (not raw_custom) or (
                raw_custom == default_labels
            )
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
            except Exception as e:
                row["SigLIP_Error"] = str(e)

    if "caption_blip" in metrics:
        if blip is None:
            row["BLIP_Error"] = "Model not loaded"
        else:
            try:
                row["BLIP_Caption"] = blip.caption(pil)
            except Exception as e:
                row["BLIP_Error"] = str(e)
