"""
Single entry point for Editor pipeline filter steps (`ftype` + `params`).

`EditorWorker` iterates the pipeline list and delegates here; all math lives in
`editor_pipeline_lab`, `editor_color_tail`, and `editor_pipeline_neuro`.
"""

from __future__ import annotations

import numpy as np

from domain.use_cases.editor_color_tail import (
    apply_pipeline_gamma_step,
    apply_pipeline_grayscale_step,
    apply_pipeline_padding_step,
    apply_pipeline_rgb_step,
)
from domain.use_cases.editor_pipeline_lab import (
    apply_pipeline_lum,
    apply_pipeline_rms,
    apply_pipeline_sat,
    apply_pipeline_sf,
)
from domain.use_cases.editor_pipeline_neuro import (
    apply_pipeline_chromatic,
    apply_pipeline_csf,
    apply_pipeline_dog,
    apply_pipeline_gabor,
    apply_pipeline_lms,
    apply_pipeline_michelson,
    apply_pipeline_noise,
    apply_pipeline_simultaneous,
    apply_pipeline_weber,
)

def apply_editor_pipeline_step(bgr: np.ndarray, ftype: str, fparams: dict) -> np.ndarray:
    """
    Apply one pipeline step. Unknown `ftype` returns `bgr` unchanged (no-op).
    """
    if ftype == "sf":
        return apply_pipeline_sf(bgr, fparams)
    if ftype == "lum":
        return apply_pipeline_lum(bgr, fparams)
    if ftype == "rms":
        return apply_pipeline_rms(bgr, fparams)
    if ftype == "sat":
        return apply_pipeline_sat(bgr, fparams)
    if ftype == "rgb":
        return apply_pipeline_rgb_step(bgr, fparams)
    if ftype == "gamma":
        return apply_pipeline_gamma_step(bgr, fparams)
    if ftype == "grayscale":
        return apply_pipeline_grayscale_step(bgr)
    if ftype == "padding":
        return apply_pipeline_padding_step(bgr, fparams)
    if ftype == "noise":
        return apply_pipeline_noise(bgr, fparams)
    if ftype == "gabor":
        return apply_pipeline_gabor(bgr, fparams)
    if ftype == "dog":
        return apply_pipeline_dog(bgr, fparams)
    if ftype == "csf":
        return apply_pipeline_csf(bgr, fparams)
    if ftype == "lms":
        return apply_pipeline_lms(bgr, fparams)
    if ftype == "weber":
        return apply_pipeline_weber(bgr, fparams)
    if ftype == "michelson":
        return apply_pipeline_michelson(bgr, fparams)
    if ftype == "chromatic":
        return apply_pipeline_chromatic(bgr, fparams)
    if ftype == "simultaneous":
        return apply_pipeline_simultaneous(bgr, fparams)
    return bgr
