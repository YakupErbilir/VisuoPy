"""
Unit tests for domain.use_cases.editor_sf_physical

Covers:
- PPD / CPI conversion
- Butterworth mask shapes and boundary values
- Single-image SF filter output constraints (uint8, shape, [0,255])
- Normalization invariants (mean & RMS after normalization)
- SFBatchStats accumulator
- SFPhysicalParams.from_params_dict round-trip
- apply_sf_physical_bgr dtype / shape contracts
"""

from __future__ import annotations

import numpy as np
import pytest

from domain.use_cases.editor_sf_physical import (
    SFBatchStats,
    SFPhysicalParams,
    _bgr_to_lum_f64,
    _butterworth_bp_mask,
    _butterworth_hp_mask,
    _butterworth_lp_mask,
    _distance_matrix_cpi,
    _normalize_lum,
    apply_sf_filter_gray,
    apply_sf_physical_bgr,
    compute_ppd,
    cpd_to_cpi,
)

# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def gray_image():
    """256×256 synthetic grayscale image (ramp + noise) as BGR uint8."""
    rng = np.random.default_rng(0)
    lum = (np.linspace(20, 220, 256 * 256) + rng.normal(0, 5, 256 * 256)).reshape(256, 256)
    lum = np.clip(lum, 0, 255).astype(np.uint8)
    return np.stack([lum, lum, lum], axis=-1)

@pytest.fixture
def color_image():
    """128×128 synthetic colour image as BGR uint8."""
    rng = np.random.default_rng(42)
    return rng.integers(30, 220, size=(128, 128, 3), dtype=np.uint8)

@pytest.fixture
def default_params():
    return SFPhysicalParams(
        screen_width_px=1920,
        screen_width_cm=52.7,
        viewing_distance_cm=57.0,
        sf_mode="lowpass",
        cutoff_cpd=6.0,
        butterworth_order=4,
    )

# ── PPD / CPI ───────────────────────────────────────────────────────────────

class TestPPDCPI:
    def test_ppd_positive(self):
        ppd = compute_ppd(1920, 52.7, 57.0)
        assert ppd > 0

    def test_ppd_typical_range(self):
        """Standard 24" monitor at 57 cm → ~36–40 PPD."""
        ppd = compute_ppd(1920, 52.7, 57.0)
        assert 30 < ppd < 60

    def test_ppd_zero_screen_width_safe(self):
        ppd = compute_ppd(1920, 0.0, 57.0)
        assert ppd >= 1.0

    def test_ppd_zero_distance_safe(self):
        ppd = compute_ppd(1920, 52.7, 0.0)
        assert ppd >= 1.0

    def test_cpi_scales_with_image_width(self):
        ppd = compute_ppd(1920, 52.7, 57.0)
        cpi_256 = cpd_to_cpi(6.0, 256, ppd)
        cpi_512 = cpd_to_cpi(6.0, 512, ppd)
        assert abs(cpi_512 - 2 * cpi_256) < 0.01

    def test_cpi_minimum(self):
        cpi = cpd_to_cpi(0.001, 256, 40.0)
        assert cpi >= 0.5

# ── Distance matrix ─────────────────────────────────────────────────────────

class TestDistanceMatrix:
    def test_shape(self):
        D = _distance_matrix_cpi(64, 128)
        assert D.shape == (64, 128)

    def test_dc_at_origin(self):
        D = _distance_matrix_cpi(64, 64)
        assert D[0, 0] == pytest.approx(0.0, abs=1e-9)

    def test_non_negative(self):
        D = _distance_matrix_cpi(128, 128)
        assert np.all(D >= 0)

# ── Butterworth masks ────────────────────────────────────────────────────────

class TestButterworthMasks:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.D = _distance_matrix_cpi(64, 64)

    def test_lp_dc_is_one(self):
        mask = _butterworth_lp_mask(self.D, 10.0, 4)
        assert mask[0, 0] == pytest.approx(1.0, abs=1e-6)

    def test_lp_range_zero_to_one(self):
        mask = _butterworth_lp_mask(self.D, 10.0, 4)
        assert np.all(mask >= 0) and np.all(mask <= 1)

    def test_hp_dc_near_zero(self):
        mask = _butterworth_hp_mask(self.D, 10.0, 4)
        assert mask[0, 0] == pytest.approx(0.0, abs=1e-6)

    def test_hp_complement(self):
        lp = _butterworth_lp_mask(self.D, 8.0, 4)
        hp = _butterworth_hp_mask(self.D, 8.0, 4)
        np.testing.assert_allclose(lp + hp, np.ones_like(lp), atol=1e-10)

    def test_bp_range_zero_to_one(self):
        mask = _butterworth_bp_mask(self.D, 5.0, 20.0, 4)
        assert np.all(mask >= 0) and np.all(mask <= 1)

    def test_lp_zero_cutoff_safe(self):
        mask = _butterworth_lp_mask(self.D, 0.0, 4)
        assert np.all(mask == 0)

# ── Normalization ────────────────────────────────────────────────────────────

class TestNormalizeLum:
    def test_output_mean(self):
        lum = np.random.default_rng(1).uniform(50, 150, (128, 128))
        out = _normalize_lum(lum, target_mean=100.0, target_rms=25.0)
        assert float(np.mean(out)) == pytest.approx(100.0, abs=1e-3)

    def test_output_rms(self):
        lum = np.random.default_rng(2).uniform(50, 150, (128, 128))
        out = _normalize_lum(lum, target_mean=100.0, target_rms=25.0)
        assert float(np.std(out)) == pytest.approx(25.0, abs=1e-3)

    def test_flat_image_returns_target_mean(self):
        lum = np.full((64, 64), 128.0)
        out = _normalize_lum(lum, target_mean=100.0, target_rms=30.0)
        assert np.all(out == pytest.approx(100.0, abs=1e-6))

# ── apply_sf_filter_gray ────────────────────────────────────────────────────

class TestApplySFFilterGray:
    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_dtype(self, mode, gray_image):
        lum = _bgr_to_lum_f64(gray_image)
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_filter_gray(lum, sp, target_mean=128.0, target_rms=30.0)
        assert out.dtype == np.uint8

    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_range(self, mode, gray_image):
        lum = _bgr_to_lum_f64(gray_image)
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_filter_gray(lum, sp, target_mean=128.0, target_rms=30.0)
        assert int(out.min()) >= 0
        assert int(out.max()) <= 255

    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_shape_preserved(self, mode, gray_image):
        lum = _bgr_to_lum_f64(gray_image)
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_filter_gray(lum, sp, target_mean=128.0, target_rms=30.0)
        assert out.shape == lum.shape

    def test_control_mean_close_to_target(self, gray_image):
        """Control mode: normalization brings mean close to target."""
        lum = _bgr_to_lum_f64(gray_image)
        sp = SFPhysicalParams(sf_mode="control")
        out = apply_sf_filter_gray(lum, sp, target_mean=100.0, target_rms=25.0)
        assert abs(float(np.mean(out)) - 100.0) < 3.0

# ── apply_sf_physical_bgr ───────────────────────────────────────────────────

class TestApplySFPhysicalBGR:
    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_dtype(self, mode, color_image):
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_physical_bgr(color_image, sp, target_mean=128.0, target_rms=30.0)
        assert out.dtype == np.uint8

    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_shape_preserved(self, mode, color_image):
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_physical_bgr(color_image, sp, target_mean=128.0, target_rms=30.0)
        assert out.shape == color_image.shape

    @pytest.mark.parametrize("mode", ["control", "lowpass", "highpass", "bandpass"])
    def test_output_in_valid_range(self, mode, color_image):
        sp = SFPhysicalParams(sf_mode=mode)
        out = apply_sf_physical_bgr(color_image, sp, target_mean=128.0, target_rms=30.0)
        assert int(out.min()) >= 0
        assert int(out.max()) <= 255

# ── SFBatchStats ─────────────────────────────────────────────────────────────

class TestSFBatchStats:
    def test_empty_returns_defaults(self):
        s = SFBatchStats()
        mean, rms = s.finalize()
        assert mean == 128.0
        assert rms == 30.0

    def test_count(self, gray_image):
        s = SFBatchStats()
        s.add(gray_image)
        s.add(gray_image)
        assert s.count == 2

    def test_mean_reasonable(self, gray_image):
        s = SFBatchStats()
        s.add(gray_image)
        mean, rms = s.finalize()
        # Synthetic ramp image: mean should be around 120
        assert 80 < mean < 180

    def test_rms_positive(self, gray_image):
        s = SFBatchStats()
        s.add(gray_image)
        _, rms = s.finalize()
        assert rms > 0

# ── SFPhysicalParams.from_params_dict ────────────────────────────────────────

class TestSFPhysicalParamsFromDict:
    def test_round_trip(self):
        p = {
            "sf_screen_w_px": 2560,
            "sf_screen_w_cm": 60.0,
            "sf_view_dist_cm": 70.0,
            "sf_filter_mode": "bandpass",
            "sf_cutoff_cpd": 3.0,
            "sf_cutoff_high_cpd": 15.0,
            "sf_order": 6,
        }
        sp = SFPhysicalParams.from_params_dict(p)
        assert sp.screen_width_px == 2560
        assert sp.screen_width_cm == pytest.approx(60.0)
        assert sp.viewing_distance_cm == pytest.approx(70.0)
        assert sp.sf_mode == "bandpass"
        assert sp.cutoff_cpd == pytest.approx(3.0)
        assert sp.cutoff_high_cpd == pytest.approx(15.0)
        assert sp.butterworth_order == 6

    def test_defaults_on_missing_keys(self):
        sp = SFPhysicalParams.from_params_dict({})
        assert sp.screen_width_px == 1920
        assert sp.sf_mode == "control"
        assert sp.butterworth_order == 4
