from __future__ import annotations

import math

import cv2
import numpy as np

from domain.use_cases.editor_color_tail import (
    apply_gamma_grayscale_padding,
    apply_rgb_offsets_if_enabled,
)

def apply_legacy_ui_flags(bgr: np.ndarray, params: dict) -> np.ndarray:
    """
    Legacy single-image pipeline: LAB luminance/contrast/saturation, RGB offsets,
    gamma, grayscale, padding. Does not include neuro-vision post-stack.
    """
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)

    L = lab[:, :, 0] * (100.0 / 255.0)
    a = lab[:, :, 1]
    b = lab[:, :, 2]

    do_sf = params.get("do_sf", False)
    sf_val = params.get("sf_val", 0.0)
    do_lum = params.get("do_lum", False)
    lum_val = params.get("lum_val", 0.0)
    do_rms = params.get("do_rms", False)
    rms_val = params.get("rms_val", 1.0)
    do_sat = params.get("do_sat", False)
    sat_val = params.get("sat_val", 1.0)

    if do_sf:
        if sf_val < 0:
            sigma = (-sf_val) / 10.0
            ksize = int(2 * math.ceil(2 * sigma) + 1)
            ksize = max(3, ksize | 1)
            L = cv2.GaussianBlur(L, (ksize, ksize), sigma)
        elif sf_val > 0:
            alpha = sf_val / 20.0
            lap = cv2.Laplacian(L, cv2.CV_32F)
            L = np.clip(L - alpha * lap, 0, 100)

    if do_lum:
        L = L + lum_val

    if do_rms:
        mean_L = np.mean(L)
        L = mean_L + (L - mean_L) * rms_val

    L = np.clip(L, 0, 100)
    lab[:, :, 0] = L * (255.0 / 100.0)

    if do_sat:
        a = 128 + (a - 128) * sat_val
        b = 128 + (b - 128) * sat_val

    lab[:, :, 1] = np.clip(a, 0, 255)
    lab[:, :, 2] = np.clip(b, 0, 255)

    res_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)
    res_bgr = apply_rgb_offsets_if_enabled(res_bgr, params)
    return apply_gamma_grayscale_padding(res_bgr, params)
