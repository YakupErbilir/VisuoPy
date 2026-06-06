"""
Standard preprocessing before Analyzer numpy + ONNX metrics.

Runs after decode: optional EXIF orientation (see ``editor_io``) and optional
long-edge downscale for stability and more consistent behavior on huge images.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from domain.use_cases.editor_io import decode_bgr_from_path

@dataclass(frozen=True)
class AnalyzerPreprocessConfig:
    apply_exif_orientation: bool = True
    max_long_edge_px: int | None = None

def normalize_preprocess_config(raw: Any) -> AnalyzerPreprocessConfig:
    """Build config from worker/preset dict or use defaults."""
    if isinstance(raw, AnalyzerPreprocessConfig):
        return raw
    if not isinstance(raw, dict):
        return AnalyzerPreprocessConfig()
    exif = raw.get("apply_exif_orientation", True)
    mle = raw.get("max_long_edge_px")
    if mle is None or mle == 0:
        mle_norm: int | None = None
    else:
        mle_norm = max(1, int(mle))
    return AnalyzerPreprocessConfig(
        apply_exif_orientation=bool(exif),
        max_long_edge_px=mle_norm,
    )

def preprocess_config_to_dict(cfg: AnalyzerPreprocessConfig) -> dict[str, Any]:
    return {
        "apply_exif_orientation": cfg.apply_exif_orientation,
        "max_long_edge_px": cfg.max_long_edge_px or 0,
    }

def apply_long_edge_limit(bgr: np.ndarray, max_long_edge_px: int) -> np.ndarray:
    if max_long_edge_px <= 0:
        return bgr
    h, w = bgr.shape[:2]
    m = max(h, w)
    if m <= max_long_edge_px:
        return bgr
    scale = max_long_edge_px / float(m)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)

def load_bgr_for_analysis(
    path: Path,
    cfg: AnalyzerPreprocessConfig | None = None,
) -> np.ndarray | None:
    """Decode image and apply configured preprocessing."""
    cfg = cfg or AnalyzerPreprocessConfig()
    bgr = decode_bgr_from_path(
        path, apply_exif_orientation=cfg.apply_exif_orientation
    )
    if bgr is None:
        return None
    if cfg.max_long_edge_px and cfg.max_long_edge_px > 0:
        bgr = apply_long_edge_limit(bgr, cfg.max_long_edge_px)
    return bgr
