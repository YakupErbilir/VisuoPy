"""
LAB-space pipeline steps for single-image filter chain (`apply_editor_pipeline_step` / EditorWorker pipeline).

fparams use key `val` for numeric strength (matches UI / editor_panel pipeline JSON).
"""

from __future__ import annotations

import math

import cv2
import numpy as np

def apply_pipeline_sf(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Spatial frequency pipeline step.

    fparams keys (new physical mode)
    ---------------------------------
    mode : str   "control" | "lowpass" | "highpass" | "bandpass"
                 When present, physical Butterworth filtering is applied.
    All other SFPhysicalParams keys forwarded from editor params dict.

    Legacy fallback (slider-based, val != 0)
    -----------------------------------------
    val : float  negative → Gaussian blur, positive → Laplacian sharpen.
    """
    from domain.use_cases.editor_sf_physical import SFPhysicalParams, apply_sf_physical_bgr

    raw_mode = fparams.get("mode", "")
    _int_mode_map = {0: "control", 1: "lowpass", 2: "highpass", 3: "bandpass"}
    if isinstance(raw_mode, int) and not isinstance(raw_mode, bool):
        mode = _int_mode_map.get(raw_mode, "")
    else:
        mode = str(raw_mode or "").lower().strip()
    if mode in ("control", "lowpass", "highpass", "bandpass"):
        # Physical mode: need batch stats → use image-level stats as fallback for preview
        lum_f64 = bgr.astype(np.float64) @ np.array([0.114, 0.587, 0.299], dtype=np.float64)
        target_mean = float(np.mean(lum_f64))
        target_rms = float(np.std(lum_f64))
        mapped = dict(fparams, sf_filter_mode=mode)
        for src_key, dst_key in (
            ("screen_w_px", "sf_screen_w_px"),
            ("screen_w_cm", "sf_screen_w_cm"),
            ("view_dist_cm", "sf_view_dist_cm"),
            ("cutoff_cpd", "sf_cutoff_cpd"),
            ("cutoff_high_cpd", "sf_cutoff_high_cpd"),
            ("order", "sf_order"),
        ):
            if src_key in fparams and dst_key not in mapped:
                mapped[dst_key] = fparams[src_key]
        sp = SFPhysicalParams.from_params_dict(mapped)
        return apply_sf_physical_bgr(bgr, sp, target_mean=target_mean, target_rms=target_rms)

    # Legacy slider path
    sf_val = fparams.get("val", 0.0)
    if sf_val == 0:
        return bgr

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[:, :, 0] * (100.0 / 255.0)

    if sf_val < 0:
        sigma = (-sf_val) / 10.0
        ksize = int(2 * math.ceil(2 * sigma) + 1)
        ksize = max(3, ksize | 1)
        L = cv2.GaussianBlur(L, (ksize, ksize), sigma)
    elif sf_val > 0:
        alpha = sf_val / 20.0
        lap = cv2.Laplacian(L, cv2.CV_32F)
        L = np.clip(L - alpha * lap, 0, 100)

    lab[:, :, 0] = L * (255.0 / 100.0)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)

def apply_pipeline_lum(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    lum_val = fparams.get("val", 0.0)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[:, :, 0] * (100.0 / 255.0)
    L = np.clip(L + lum_val, 0, 100)
    lab[:, :, 0] = L * (255.0 / 100.0)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)

def apply_pipeline_rms(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    rms_val = fparams.get("val", 1.0)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[:, :, 0] * (100.0 / 255.0)
    mean_L = np.mean(L)
    L = mean_L + (L - mean_L) * rms_val
    L = np.clip(L, 0, 100)
    lab[:, :, 0] = L * (255.0 / 100.0)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)

def apply_pipeline_sat(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    sat_val = fparams.get("val", 1.0)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    a = lab[:, :, 1]
    b_ch = lab[:, :, 2]
    a = 128 + (a - 128) * sat_val
    b_ch = 128 + (b_ch - 128) * sat_val
    lab[:, :, 1] = np.clip(a, 0, 255)
    lab[:, :, 2] = np.clip(b_ch, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)
