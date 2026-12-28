from __future__ import annotations

import cv2
import numpy as np

def apply_rgb_offsets_if_enabled(bgr: np.ndarray, params: dict) -> np.ndarray:
    """
    Optional per-channel offsets in BGR order after Lab2BGR.

    Keys: do_rgb, r_val, g_val, b_val (offsets applied to R, G, B channels respectively).
    """
    if not params.get("do_rgb"):
        return bgr
    r_val = params.get("r_val", 0)
    g_val = params.get("g_val", 0)
    b_val = params.get("b_val", 0)
    res = bgr.astype(np.int32)
    res[:, :, 0] += b_val
    res[:, :, 1] += g_val
    res[:, :, 2] += r_val
    return np.clip(res, 0, 255).astype(np.uint8)

def apply_gamma_grayscale_padding(bgr: np.ndarray, params: dict) -> np.ndarray:
    """
    Shared tail after LAB→BGR and optional RGB offsets: gamma, grayscale, padding.

    Keys: do_gamma, gamma_val, do_grayscale, do_padding, pad_width, pad_height, pad_color.
    """
    res_bgr = bgr

    if params.get("do_gamma"):
        gamma = float(params.get("gamma_val", 1.0) or 1.0)
        if gamma > 0:
            img_float = np.clip(res_bgr.astype(np.float32) / 255.0, 0.0, 1.0)
            corrected = np.power(img_float, 1.0 / gamma)
            res_bgr = np.clip(corrected * 255.0, 0.0, 255.0).astype(np.uint8)

    if params.get("do_grayscale"):
        gray = cv2.cvtColor(res_bgr, cv2.COLOR_BGR2GRAY)
        res_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    if params.get("do_padding"):
        target_w = params.get("pad_width", 1920)
        target_h = params.get("pad_height", 1080)
        h, w = res_bgr.shape[:2]
        pad_top = (target_h - h) // 2
        pad_bottom = target_h - h - pad_top
        pad_left = (target_w - w) // 2
        pad_right = target_w - w - pad_left
        if pad_top >= 0 and pad_left >= 0:
            color = params.get("pad_color", [128, 128, 128])
            res_bgr = cv2.copyMakeBorder(
                res_bgr,
                pad_top,
                pad_bottom,
                pad_left,
                pad_right,
                cv2.BORDER_CONSTANT,
                value=color,
            )

    return res_bgr

def apply_pipeline_rgb_step(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Pipeline filter type `rgb`: per-channel offsets; fparams keys `r`, `g`, `b`
    (same semantics as EditorWorker._apply_rgb).
    """
    return apply_rgb_offsets_if_enabled(
        bgr,
        {
            "do_rgb": True,
            "r_val": fparams.get("r", 0),
            "g_val": fparams.get("g", 0),
            "b_val": fparams.get("b", 0),
        },
    )

def apply_pipeline_gamma_step(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """Pipeline `gamma`: fparams `val` (gamma exponent)."""
    return apply_gamma_grayscale_padding(
        bgr,
        {"do_gamma": True, "gamma_val": fparams.get("val", 1.0)},
    )

def apply_pipeline_grayscale_step(bgr: np.ndarray) -> np.ndarray:
    """Pipeline `grayscale` step only."""
    return apply_gamma_grayscale_padding(bgr, {"do_grayscale": True})

def apply_pipeline_padding_step(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """Pipeline `padding`: fparams `width`, `height` (optional pad_color; default gray border)."""
    return apply_gamma_grayscale_padding(
        bgr,
        {
            "do_padding": True,
            "pad_width": fparams.get("width", 1920),
            "pad_height": fparams.get("height", 1080),
            "pad_color": fparams.get("pad_color", [128, 128, 128]),
        },
    )
