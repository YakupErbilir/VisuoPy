"""
AI zero-shot helpers for image classification panel.
"""

from __future__ import annotations

from typing import Any

from domain.use_cases.vision_semantic.siglip_scorer import MAX_SIGLIP_ZERO_SHOT_LABELS

def parse_ai_labels(raw: str) -> list[str]:
    seen: set[str] = set()
    labels: list[str] = []
    for part in (raw or "").split(","):
        s = part.strip()
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        labels.append(s)
    return labels[:MAX_SIGLIP_ZERO_SHOT_LABELS]

def build_siglip_prompts(labels: list[str]) -> list[str]:
    return [f"a photo of {label}" for label in labels]

def choose_best_label(
    pil_rgb: Any,
    *,
    scorer: Any,
    labels: list[str],
    min_confidence: float = 0.0,
) -> str:
    if not labels:
        return ""
    prompts = build_siglip_prompts(labels)
    if hasattr(scorer, "score_labels_closed_set"):
        probs = scorer.score_labels_closed_set(pil_rgb, prompts)
    else:
        probs = scorer.score_labels(pil_rgb, prompts)
    if len(probs) == 0:
        return ""
    best_idx = int(max(range(len(probs)), key=lambda i: float(probs[i])))
    max_p = float(probs[best_idx])
    mc = max(0.0, min(1.0, float(min_confidence or 0.0)))
    if mc > 0.0 and max_p < mc:
        return ""
    return labels[best_idx]

