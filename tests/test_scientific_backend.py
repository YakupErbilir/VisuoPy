"""Scientific accuracy & mathematical invariant tests for YERB Suite backend."""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from domain.use_cases.analyzer_metrics import (
    _compute_blur_metric_normalized,
    compute_numpy_metrics,
    compute_sf_slope,
    itti_koch_saliency_numpy,
)
from domain.use_cases.editor_batch_pass1 import (
    EditorBatchPass1Acc,
    editor_batch_pass1_add_image,
    editor_batch_pass1_finalize,
)
from domain.use_cases.editor_batch_pass2 import apply_batch_pass2_spatial_lab
from domain.use_cases.editor_color_tail import apply_gamma_grayscale_padding
from domain.use_cases.editor_pipeline_lab import apply_pipeline_sf
from domain.use_cases.editor_pipeline_neuro import (
    apply_pipeline_chromatic,
    apply_pipeline_csf,
    apply_pipeline_gabor,
    apply_pipeline_lms,
    apply_pipeline_noise,
    apply_pipeline_weber_local,
)
from domain.use_cases.editor_postprocess import apply_lms_opponent_if_enabled
from domain.use_cases.editor_sf_physical import (
    SFPhysicalParams,
    apply_sf_filter_gray,
    compute_ppd,
)
from domain.use_cases.vision_math import (
    achievable_contrast_with_ambient,
    linear_to_srgb,
    michelson_contrast,
    pixels_per_degree,
    srgb_to_linear,
)


# ── vision_math ──────────────────────────────────────────────────────────────


def test_srgb_linear_round_trip():
    vals = np.linspace(0.0, 1.0, 256)
    lin = srgb_to_linear(vals)
    back = linear_to_srgb(lin)
    assert np.max(np.abs(back - vals)) < 1e-6
    assert abs(float(srgb_to_linear(0.5)) - 0.214041) < 1e-4


def test_achievable_contrast_with_ambient_stays_physical():
    c_zero = achievable_contrast_with_ambient(300.0, 0.0)
    assert abs(c_zero - 1.0) < 1e-9

    # Very high ambient light must push contrast toward 0, never negative
    c_bright = achievable_contrast_with_ambient(10.0, 100000.0)
    assert 0.0 < c_bright < 0.05

    with pytest.raises(ValueError):
        achievable_contrast_with_ambient(-10.0, 100.0)
    with pytest.raises(ValueError):
        achievable_contrast_with_ambient(100.0, -5.0)


def test_michelson_contrast_rejects_single_negative():
    with pytest.raises(ValueError):
        michelson_contrast(10.0, -1.0)
    with pytest.raises(ValueError):
        michelson_contrast(-1.0, 10.0)


# ── editor_sf_physical & batch scale isolation ───────────────────────────────


def test_compute_ppd_matches_exact_pixels_per_degree():
    assert math.isclose(
        compute_ppd(1920, 52.7, 57.0),
        pixels_per_degree(1920, 52.7, 57.0),
        rel_tol=1e-9,
    )


def test_butterworth_sf_is_isotropic_on_rectangular_image():
    # 128 x 256 rectangular image, 30 px/deg
    rows, cols = 128, 256
    ppd = 30.0
    screen_w_px = 1920
    screen_w_cm = 52.7
    view_dist_cm = 57.0
    actual_ppd = compute_ppd(screen_w_px, screen_w_cm, view_dist_cm)
    # High-frequency sinusoid at 10 cpd horizontally and vertically
    x = np.arange(cols, dtype=np.float64)
    y = np.arange(rows, dtype=np.float64)
    freq_px = 10.0 / actual_ppd
    horiz = 128.0 + 60.0 * np.sin(2.0 * np.pi * freq_px * x)[None, :].repeat(rows, axis=0)
    vert = 128.0 + 60.0 * np.sin(2.0 * np.pi * freq_px * y)[:, None].repeat(cols, axis=1)

    sp = SFPhysicalParams(
        screen_width_px=screen_w_px,
        screen_width_cm=screen_w_cm,
        viewing_distance_cm=view_dist_cm,
        sf_mode="lowpass",
        cutoff_cpd=4.0,
        butterworth_order=4,
    )
    # Compare raw attenuation ratio before re-normalization by checking ratio with target_rms=1 -> check via direct FFT filter helper
    from domain.use_cases.editor_sf_physical import _butterworth_lp_mask, _distance_matrix_cpd

    D = _distance_matrix_cpd(rows, cols, ppd)
    mask = _butterworth_lp_mask(D, 4.0, 4)
    # At equal physical frequency (10 cpd) on both axes, mask gain must match closely
    fh = float(np.abs(np.fft.fft2(horiz - horiz.mean()) * mask).max()) / float(
        np.abs(np.fft.fft2(horiz - horiz.mean())).max()
    )
    fv = float(np.abs(np.fft.fft2(vert - vert.mean()) * mask).max()) / float(
        np.abs(np.fft.fft2(vert - vert.mean())).max()
    )
    assert abs(fh - fv) < 0.02

    # Ensure apply_sf_filter_gray runs cleanly on rectangular input
    out = apply_sf_filter_gray(horiz, sp, target_mean=128.0, target_rms=20.0)
    assert out.shape == (rows, cols)
    assert out.dtype == np.uint8


def test_batch_sf_and_auto_lum_scales_do_not_collide():
    rng = np.random.default_rng(42)
    bgr = np.clip(rng.normal(128.0, 25.0, (96, 96, 3)), 0, 255).astype(np.uint8)
    params = {
        "do_sf": True,
        "sf_batch_mode": 2,  # lowpass
        "sf_cutoff_cpd": 5.0,
        "do_lum": True,
        "auto_lum": True,
        "do_rms": True,
        "auto_rms": True,
    }
    acc = EditorBatchPass1Acc()
    assert editor_batch_pass1_add_image(acc, bgr, params) == "ok"
    fin = editor_batch_pass1_finalize(acc, params)
    assert fin != "no_spectrum"
    mean_amp, global_l_mean, global_l_std = fin
    sf_mean, sf_rms = acc.sf_phys_stats.finalize()
    # CIE L* must stay in [0..100], BT.601 must stay in [0..255]
    assert 40.0 < global_l_mean < 65.0
    assert 100.0 < sf_mean < 160.0

    out = apply_batch_pass2_spatial_lab(
        bgr,
        params,
        mean_amp=mean_amp,
        global_l_mean=global_l_mean,
        global_l_std=global_l_std,
        sf_target_mean=sf_mean,
        sf_target_rms=sf_rms,
    )
    # Output mean brightness must stay near original (NOT blown out to ~255)
    assert 90.0 < float(out.mean()) < 165.0


def test_editor_pipeline_sf_accepts_int_mode_and_unprefixed_keys():
    rng = np.random.default_rng(1)
    bgr = rng.integers(40, 220, (64, 64, 3), dtype=np.uint8)
    out = apply_pipeline_sf(bgr, {"mode": 1, "cutoff_cpd": 4.0, "order": 4})
    assert out.shape == bgr.shape
    assert out.dtype == np.uint8


def test_editor_gamma_zero_does_not_crash():
    bgr = np.full((16, 16, 3), 100, dtype=np.uint8)
    out = apply_gamma_grayscale_padding(bgr, {"do_gamma": True, "gamma_val": 0.0})
    assert out.shape == bgr.shape


# ── editor_pipeline_neuro & postprocess ──────────────────────────────────────


def test_pipeline_csf_peak_sensitivity_and_dc_preservation():
    rng = np.random.default_rng(7)
    bgr = rng.integers(30, 225, (128, 128, 3), dtype=np.uint8)
    out_low = apply_pipeline_csf(bgr, {"peak": 2.0, "image_ppd": 30.0})
    out_high = apply_pipeline_csf(bgr, {"peak": 12.0, "image_ppd": 30.0})
    # Different peaks must produce measurably different filtered outputs
    assert float(np.mean(np.abs(out_low.astype(float) - out_high.astype(float)))) > 2.0
    # DC / mean luminance preserved roughly near input gray mean
    gray_mean = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean())
    assert abs(float(out_low.mean()) - gray_mean) < 10.0


def test_pipeline_chromatic_bradford_identity_and_direction():
    rng = np.random.default_rng(12)
    bgr = rng.integers(40, 210, (48, 48, 3), dtype=np.uint8)
    out_d65 = apply_pipeline_chromatic(bgr, {"temp": 6500})
    assert float(np.mean(np.abs(out_d65.astype(float) - bgr.astype(float)))) < 1.5

    gray = np.full((16, 16, 3), 150, dtype=np.uint8)
    warm = apply_pipeline_chromatic(gray, {"temp": 2700})
    cool = apply_pipeline_chromatic(gray, {"temp": 15000})
    # OpenCV BGR order: ch2=R, ch0=B
    assert float(warm[:, :, 2].mean()) > float(warm[:, :, 0].mean())
    assert float(cool[:, :, 0].mean()) > float(cool[:, :, 2].mean())


def test_pipeline_gabor_flat_image_no_dc_leak():
    flat = np.full((64, 64, 3), 120, dtype=np.uint8)
    out = apply_pipeline_gabor(flat, {"theta": 45, "freq": 0.15})
    assert float(out.std()) < 1.0


def test_pipeline_noise_turkish_and_seeded():
    base = np.full((64, 64, 3), 128, dtype=np.uint8)
    a = apply_pipeline_noise(base, {"type": "Gauss Gürültüsü", "intensity": 20, "seed": 99})
    b = apply_pipeline_noise(base, {"type": "gaussian", "intensity": 20, "seed": 99})
    assert np.array_equal(a, b)
    sp = apply_pipeline_noise(base, {"type": "Tuz ve Biber", "intensity": 50, "seed": 5})
    assert np.any(sp == 0) and np.any(sp == 255)


def test_pipeline_weber_reads_i0_param():
    img = np.zeros((64, 64, 3), dtype=np.uint8)
    img[24:40, 24:40] = 200
    a = apply_pipeline_weber_local(img, {"i0": 2.0})
    b = apply_pipeline_weber_local(img, {"i0": 25.0})
    assert float(np.mean(np.abs(a.astype(float) - b.astype(float)))) > 2.0


def test_pipeline_lms_and_opponent():
    bgr = np.zeros((32, 32, 3), dtype=np.uint8)
    bgr[:, :16, 2] = 220  # red
    bgr[:, 16:, 1] = 220  # green
    l_ch = apply_pipeline_lms(bgr, {"channel": 0})
    opp = apply_lms_opponent_if_enabled(bgr, {"enabled": True, "channel": 0})
    assert l_ch.shape == bgr.shape
    assert opp.shape == bgr.shape
    assert float(opp.std()) > 5.0


# ── analyzer_metrics ─────────────────────────────────────────────────────────


def test_hue_distribution_entropy_8_equal_stripes():
    # 8 evenly spaced hues across OpenCV [0, 180)
    hsv = np.zeros((64, 80, 3), dtype=np.uint8)
    for idx in range(8):
        hsv[:, idx * 10 : (idx + 1) * 10, 0] = int(idx * (180 / 8) + 5)
        hsv[:, idx * 10 : (idx + 1) * 10, 1] = 220
        hsv[:, idx * 10 : (idx + 1) * 10, 2] = 220
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    row = compute_numpy_metrics({"chroma_dist"}, Path("stripes.png"), bgr)
    assert row["Hue_Distribution_Entropy"] > 2.8
    assert row["Hue_Distribution_Entropy"] <= 3.01


def test_hue_mean_and_harmony_red_wrap_around():
    # Mix H=1 and H=179 -> circular mean must sit near 0/180, NOT 90
    hsv = np.zeros((64, 64, 3), dtype=np.uint8)
    hsv[:, :32, 0] = 1
    hsv[:, 32:, 0] = 179
    hsv[:, :, 1] = 255
    hsv[:, :, 2] = 220
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    row = compute_numpy_metrics({"hue_sat", "color_harmony"}, Path("red.png"), bgr)
    assert row["Hue_Mean"] < 10.0 or row["Hue_Mean"] > 170.0
    assert row["Harmony_Analogous_Score"] > 0.9


def test_sf_slope_synthetic_pink_noise_square_and_rect():
    rng = np.random.default_rng(123)
    for (h, w) in ((256, 256), (192, 384)):
        white = rng.normal(0.0, 1.0, (h, w))
        fy = np.fft.fftfreq(h)
        fx = np.fft.fftfreq(w)
        FX, FY = np.meshgrid(fx, fy)
        f = np.sqrt(FX**2 + FY**2)
        f[0, 0] = 1.0
        pink_f = np.fft.fft2(white) / f
        pink_f[0, 0] = 0.0
        pink = np.real(np.fft.ifft2(pink_f))
        pink = (pink - pink.min()) / (pink.max() - pink.min() + 1e-12)
        slope = compute_sf_slope(pink)
        assert -1.4 < slope < -0.6, f"Unexpected slope {slope} for shape {(h, w)}"

    flat = np.full((64, 64), 0.5, dtype=np.float64)
    assert math.isnan(compute_sf_slope(flat))


def test_fft_spectrum_small_image_finite():
    rng = np.random.default_rng(3)
    bgr = rng.integers(0, 255, (24, 24, 3), dtype=np.uint8)
    row = compute_numpy_metrics({"fft_spectrum"}, Path("tiny.png"), bgr)
    assert math.isfinite(row["FFT_Low_Freq_Energy"])
    assert math.isfinite(row["FFT_High_Freq_Energy"])
    assert math.isfinite(row["FFT_Low_Freq_Ratio"])


def test_blur_metric_dark_uint8_does_not_rescale_to_255():
    dark = np.zeros((64, 64), dtype=np.uint8)
    dark[20:40, 20:40] = 1
    res = _compute_blur_metric_normalized(dark)
    assert math.isfinite(res["Blur_Score_Normalized"])
    # Should reflect near-flat low contrast, not extreme binary 0/255 edges
    assert res["Blur_Score_Normalized"] < 2.0


def test_itti_koch_saliency_finite_range():
    rng = np.random.default_rng(9)
    bgr = rng.integers(0, 255, (96, 96, 3), dtype=np.uint8)
    smap = itti_koch_saliency_numpy(bgr, image_ppd=10.0)
    assert smap.shape == (96, 96)
    assert float(smap.min()) >= 0.0
    assert float(smap.max()) <= 1.0001
