from __future__ import annotations

import math

import cv2
import numpy as np

from domain.use_cases.editor_color_tail import (
    apply_gamma_grayscale_padding,
    apply_rgb_offsets_if_enabled,
)
from domain.use_cases.editor_sf_physical import (
    SFPhysicalParams,
    apply_sf_physical_bgr,
)

def apply_batch_pass2_spatial_lab(
    bgr: np.ndarray,
    params: dict,
    *,
    mean_amp: np.ndarray | None,
    global_l_mean: float,
    global_l_std: float,
    sf_target_mean: float | None = None,
    sf_target_rms: float | None = None,
) -> np.ndarray:
    """
    Batch editor pass 2: LAB / spatial-frequency adjustments, luminance/RMS mapping,
    saturation, then RGB offsets, gamma, grayscale, padding.

    Global FFT / L* stats for batch mode come from `editor_batch_pass1` (pass 1).
    Does not include neuro-vision post-stack or LMS opponent (handled by worker).
    """
    do_sf = params.get("do_sf", False)
    sf_mode = params.get("sf_batch_mode", 0)
    sf_val = params.get("sf_batch_val", 0.0)

    do_lum = params.get("do_lum", False)
    auto_lum = params.get("auto_lum", False)
    lum_target = params.get("lum_val", 50.0)

    do_rms = params.get("do_rms", False)
    auto_rms = params.get("auto_rms", False)
    rms_target = params.get("rms_val", 15.0)

    do_sat = params.get("do_sat", False)
    sat_val = params.get("sat_val", 1.0)

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[:, :, 0] * (100.0 / 255.0)
    a = lab[:, :, 1]
    b_ch = lab[:, :, 2]

    if do_sf:
        if sf_mode == 0 and mean_amp is not None:
            if L.shape == mean_amp.shape:
                f = np.fft.fftshift(np.fft.fft2(L))
                phase = np.angle(f)
                new_f = mean_amp * np.exp(1j * phase)
                L = np.real(np.fft.ifft2(np.fft.ifftshift(new_f)))
        elif sf_mode in (1, 2, 3, 4):
            # Physical Butterworth SF filtering — keep BT.601 [0..255] stats
            # isolated from CIE L* [0..100] global stats.
            _sf_mode_map = {1: "control", 2: "lowpass", 3: "highpass", 4: "bandpass"}
            if sf_target_mean is None or sf_target_rms is None:
                _lum_f64 = bgr.astype(np.float64) @ np.array(
                    [0.114, 0.587, 0.299], dtype=np.float64
                )
                t_mean = float(np.mean(_lum_f64)) if sf_target_mean is None else sf_target_mean
                t_rms = float(np.std(_lum_f64)) if sf_target_rms is None else sf_target_rms
            else:
                t_mean = sf_target_mean
                t_rms = sf_target_rms
            sp = SFPhysicalParams.from_params_dict(
                dict(
                    params,
                    sf_filter_mode=_sf_mode_map[sf_mode],
                    sf_target_mean=t_mean,
                    sf_target_rms=t_rms,
                )
            )
            # Apply physical SF to full BGR (preserves colour), then re-extract L for remaining pipeline
            bgr_sf = apply_sf_physical_bgr(
                bgr, sp,
                target_mean=t_mean,
                target_rms=t_rms,
            )
            lab_sf = cv2.cvtColor(bgr_sf, cv2.COLOR_BGR2Lab).astype(np.float32)
            L = lab_sf[:, :, 0] * (100.0 / 255.0)

    if do_lum or do_rms:
        c_mean = np.mean(L)
        c_std = np.std(L)

        target_m = global_l_mean if (do_lum and auto_lum) else lum_target
        if not do_lum:
            target_m = c_mean

        target_s = global_l_std if (do_rms and auto_rms) else rms_target
        if not do_rms:
            target_s = c_std

        if c_std > 0:
            L = ((L - c_mean) / c_std) * target_s + target_m

    L = np.clip(L, 0, 100)
    lab[:, :, 0] = L * (255.0 / 100.0)

    if do_sat:
        a = 128 + (a - 128) * sat_val
        b_ch = 128 + (b_ch - 128) * sat_val

    lab[:, :, 1] = np.clip(a, 0, 255)
    lab[:, :, 2] = np.clip(b_ch, 0, 255)

    res_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_Lab2BGR)
    res_bgr = apply_rgb_offsets_if_enabled(res_bgr, params)
    return apply_gamma_grayscale_padding(res_bgr, params)
