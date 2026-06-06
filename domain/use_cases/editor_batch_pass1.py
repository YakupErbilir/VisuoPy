"""
Batch editor pass 1: accumulate global FFT amplitude (SF mode 0) and/or mean/std of L* across images.

Pass 2 consumes these via `apply_batch_pass2_spatial_lab` in `editor_batch_pass2`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import cv2
import numpy as np

from domain.use_cases.editor_sf_physical import SFBatchStats

@dataclass
class EditorBatchPass1Acc:
    sum_amp: np.ndarray | None = None
    valid_sf_count: int = 0
    lum_mean_sum: float = 0.0
    lum_std_sum: float = 0.0
    valid_lum_count: int = 0
    sf_phys_stats: SFBatchStats = field(default_factory=SFBatchStats)

def editor_batch_pass1_needs(params: dict) -> bool:
    """Whether pass 1 must run before pass 2 for the given UI params."""
    do_sf = params.get("do_sf", False)
    sf_mode = params.get("sf_batch_mode", 0)
    do_lum = params.get("do_lum", False)
    auto_lum = params.get("auto_lum", False)
    do_rms = params.get("do_rms", False)
    auto_rms = params.get("auto_rms", False)
    # New physical SF modes (1=control, 2=lowpass, 3=highpass, 4=bandpass)
    # always need pass1 to collect global luminance/RMS baseline
    sf_is_physical = do_sf and sf_mode in (1, 2, 3, 4)
    return (do_sf and sf_mode == 0) or sf_is_physical or (do_lum and auto_lum) or (do_rms and auto_rms)

def editor_batch_pass1_add_image(
    acc: EditorBatchPass1Acc,
    bgr: np.ndarray,
    params: dict,
) -> Literal["ok", "sf_size_mismatch"]:
    """
    Update accumulator from one decoded BGR image.

    Returns ``sf_size_mismatch`` when SF (mode 0) cannot merge FFT magnitude (shape differs).
    """
    do_sf = params.get("do_sf", False)
    sf_mode = params.get("sf_batch_mode", 0)
    do_lum = params.get("do_lum", False)
    auto_lum = params.get("auto_lum", False)
    do_rms = params.get("do_rms", False)
    auto_rms = params.get("auto_rms", False)

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[:, :, 0] * (100.0 / 255.0)

    if (do_lum and auto_lum) or (do_rms and auto_rms):
        acc.lum_mean_sum += float(np.mean(L))
        acc.lum_std_sum += float(np.std(L))
        acc.valid_lum_count += 1

    # Physical SF modes: accumulate BT.601 luminance stats for global baseline
    if do_sf and sf_mode in (1, 2, 3, 4):
        acc.sf_phys_stats.add(bgr)

    if do_sf and sf_mode == 0:
        f = np.fft.fftshift(np.fft.fft2(L))
        mag = np.abs(f)
        if acc.sum_amp is None:
            acc.sum_amp = mag
        elif acc.sum_amp.shape == mag.shape:
            acc.sum_amp += mag
        else:
            return "sf_size_mismatch"
        acc.valid_sf_count += 1

    return "ok"

def editor_batch_pass1_finalize(
    acc: EditorBatchPass1Acc,
    params: dict,
) -> tuple[np.ndarray | None, float, float] | Literal["no_spectrum"]:
    """
    Produce ``mean_amp`` (for SF mode 0) and global L* mean/std.

    Returns ``no_spectrum`` when SF mode 0 is active but no image contributed an FFT.
    """
    do_sf = params.get("do_sf", False)
    sf_mode = params.get("sf_batch_mode", 0)

    mean_amp: np.ndarray | None = None
    if do_sf and sf_mode == 0:
        if acc.valid_sf_count > 0 and acc.sum_amp is not None:
            mean_amp = acc.sum_amp / float(acc.valid_sf_count)
        else:
            return "no_spectrum"

    global_l_mean = 0.0
    global_l_std = 0.0
    if acc.valid_lum_count > 0:
        global_l_mean = acc.lum_mean_sum / acc.valid_lum_count
        global_l_std = acc.lum_std_sum / acc.valid_lum_count

    # Physical SF: override global stats with BT.601-based batch stats
    if do_sf and sf_mode in (1, 2, 3, 4) and acc.sf_phys_stats.count > 0:
        global_l_mean, global_l_std = acc.sf_phys_stats.finalize()

    return (mean_amp, global_l_mean, global_l_std)
