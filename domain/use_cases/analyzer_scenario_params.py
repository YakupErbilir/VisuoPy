"""
Default and merged parameters for Analyzer scenario steps.

Ensures saved steps and in-memory ``params`` include ``mode``, ``metrics``,
``detection_mode`` (``quality`` = RT-DETR when cached, ``off`` = skip),
``detection_threshold``, and ``preprocess`` so headless / preset-less runs behave
like the Analyzer panel defaults. Legacy ``fast`` (YOLO) is normalized to ``quality``.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

_DEFAULT_PREPROCESS: dict[str, Any] = {
    "apply_exif_orientation": True,
    "max_long_edge_px": 0,
}

DEFAULT_ANALYZER_SCENARIO_PARAMS: dict[str, Any] = {
    "mode": "batch",
    "metrics": ["mean_luminance", "rms_contrast", "entropy"],
    "detection_mode": "quality",
    "detection_threshold": 0.35,
    "siglip_focus_profile": "default",
    "siglip_custom_prompts": [],
    "preprocess": deepcopy(_DEFAULT_PREPROCESS),
}

def normalize_detection_mode_for_analysis(raw: Any) -> str:
    """
    Single normalization for ``AnalysisWorker`` callers (UI, scenarios, presets).

    Legacy ``fast`` (YOLO) maps to ``quality`` (RT-DETR). ``off`` is preserved.
    Any other value falls back to ``quality``.
    """
    dm = str(raw or "quality").strip().lower()
    if dm == "fast":
        dm = "quality"
    if dm not in ("quality", "off"):
        dm = "quality"
    return dm

def merge_analyzer_step_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """
    Fill missing Analyzer keys from ``DEFAULT_ANALYZER_SCENARIO_PARAMS``.

    Top-level keys from ``params`` win; ``preprocess`` is shallow-merged so
    partial user dicts (e.g. only ``max_long_edge_px``) keep defaults for other keys.
    """
    p = dict(params) if isinstance(params, dict) else {}
    base = deepcopy(DEFAULT_ANALYZER_SCENARIO_PARAMS)
    out: dict[str, Any] = {**base, **p}
    pp = deepcopy(_DEFAULT_PREPROCESS)
    if isinstance(p.get("preprocess"), dict):
        pp.update(p["preprocess"])
    out["preprocess"] = pp
    if not isinstance(out.get("siglip_custom_prompts"), list):
        out["siglip_custom_prompts"] = []
    out["detection_mode"] = normalize_detection_mode_for_analysis(
        out.get("detection_mode")
    )
    return out
