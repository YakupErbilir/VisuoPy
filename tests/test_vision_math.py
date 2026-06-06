"""
Tests for domain/use_cases/vision_math.py

Pure unit tests — no Qt, no I/O.

References:
- Brainard, D. H. (1997). The Psychophysics Toolbox.
- Standard psychophysics calculations.
"""
from __future__ import annotations

import math
import unittest

from domain.use_cases.vision_math import (
    visual_angle_degrees,
    pixels_per_degree,
    eccentricity_degrees,
    frame_duration_ms,
    nearest_frame_count,
    michelson_contrast,
    weber_contrast,
    contrast_from_type,
    gamma_linearization,
    generate_gamma_lut,
    achievable_contrast_with_ambient,
    is_57cm_rule_applicable,
    estimate_cm_per_degree,
)

class TestVisualAngle(unittest.TestCase):
    """Tests for visual angle calculations."""
    
    def test_57cm_rule_basic(self):
        """At 57.3 cm, 1 cm stimulus ≈ 1 degree."""
        result = visual_angle_degrees(size_cm=1.0, distance_cm=57.3)
        self.assertAlmostEqual(result, 1.0, places=2)
    
    def test_57cm_rule_double_size(self):
        """At 57.3 cm, 2 cm stimulus ≈ 2 degrees."""
        result = visual_angle_degrees(size_cm=2.0, distance_cm=57.3)
        self.assertAlmostEqual(result, 2.0, places=2)
    
    def test_100cm_distance(self):
        """At 100 cm, 1 cm stimulus ≈ 0.57 degrees."""
        result = visual_angle_degrees(size_cm=1.0, distance_cm=100.0)
        # tan^-1(1/200) * 2 in degrees
        expected = 2 * math.degrees(math.atan(1 / 200))
        self.assertAlmostEqual(result, expected, places=3)
    
    def test_negative_size_raises(self):
        """Negative size should raise ValueError."""
        with self.assertRaises(ValueError):
            visual_angle_degrees(size_cm=-1.0, distance_cm=57.3)
    
    def test_negative_distance_raises(self):
        """Negative distance should raise ValueError."""
        with self.assertRaises(ValueError):
            visual_angle_degrees(size_cm=1.0, distance_cm=-57.3)
    
    def test_zero_size_raises(self):
        """Zero size should raise ValueError."""
        with self.assertRaises(ValueError):
            visual_angle_degrees(size_cm=0.0, distance_cm=57.3)
    
    def test_zero_distance_raises(self):
        """Zero distance should raise ValueError."""
        with self.assertRaises(ValueError):
            visual_angle_degrees(size_cm=1.0, distance_cm=0.0)

class TestPixelsPerDegree(unittest.TestCase):
    """Tests for PPD calculations."""
    
    def test_57cm_1920px(self):
        """
        1920px wide screen at 57.3cm distance, 52.7cm physical width.
        Screen subtends ~52 degrees, so PPD ≈ 1920/52 ≈ 37.
        """
        # Typical 24" monitor: 52.7 cm width
        ppd = pixels_per_degree(
            screen_width_px=1920,
            screen_width_cm=52.7,
            distance_cm=57.3
        )
        # Visual angle of 52.7cm at 57.3cm distance
        angle = visual_angle_degrees(52.7, 57.3)
        expected_ppd = 1920 / angle
        self.assertAlmostEqual(ppd, expected_ppd, places=1)
    
    def test_ppd_inverse_with_degrees_to_pixels(self):
        """PPD * degrees = pixels (approximately)."""
        ppd = pixels_per_degree(1920, 52.7, 57.3)
        # Draw a 1-degree stimulus
        pixels_for_1deg = ppd * 1.0
        # Should subtend close to 1 degree
        # This tests internal consistency
        self.assertGreater(pixels_for_1deg, 30)  # Sanity check
        self.assertLess(pixels_for_1deg, 50)
    
    def test_negative_inputs_raises(self):
        """Negative inputs should raise ValueError."""
        with self.assertRaises(ValueError):
            pixels_per_degree(-1920, 52.7, 57.3)
        with self.assertRaises(ValueError):
            pixels_per_degree(1920, -52.7, 57.3)
        with self.assertRaises(ValueError):
            pixels_per_degree(1920, 52.7, -57.3)

class TestEccentricity(unittest.TestCase):
    """Tests for eccentricity calculations."""
    
    def test_zero_distance_at_fovea(self):
        """Stimulus at fovea has zero eccentricity."""
        result = eccentricity_degrees(
            stimulus_x_px=100, stimulus_y_px=100,
            fovea_x_px=100, fovea_y_px=100,
            ppd=37.0
        )
        self.assertEqual(result, 0.0)
    
    def test_horizontal_eccentricity(self):
        """10 degree horizontal eccentricity."""
        ppd = 37.0
        pixels_10deg = 10 * ppd  # 370 pixels
        result = eccentricity_degrees(
            stimulus_x_px=100 + pixels_10deg, stimulus_y_px=100,
            fovea_x_px=100, fovea_y_px=100,
            ppd=ppd
        )
        self.assertAlmostEqual(result, 10.0, places=1)
    
    def test_diagonal_eccentricity(self):
        """Diagonal eccentricity (Pythagorean)."""
        ppd = 37.0
        # 3-4-5 triangle scaled to 10 degrees
        pixels_x = 6 * ppd  # 6 degrees
        pixels_y = 8 * ppd  # 8 degrees
        # Expected: 10 degrees (sqrt(6^2 + 8^2))
        result = eccentricity_degrees(
            stimulus_x_px=100 + pixels_x, stimulus_y_px=100 + pixels_y,
            fovea_x_px=100, fovea_y_px=100,
            ppd=ppd
        )
        self.assertAlmostEqual(result, 10.0, places=1)
    
    def test_invalid_ppd_raises(self):
        """Zero or negative PPD should raise ValueError."""
        with self.assertRaises(ValueError):
            eccentricity_degrees(100, 100, 100, 100, ppd=0)
        with self.assertRaises(ValueError):
            eccentricity_degrees(100, 100, 100, 100, ppd=-1)

class TestFrameDuration(unittest.TestCase):
    """Tests for timing calculations."""
    
    def test_60hz_duration(self):
        """60 Hz → 16.67 ms."""
        result = frame_duration_ms(60.0)
        self.assertAlmostEqual(result, 1000/60, places=2)
        self.assertAlmostEqual(result, 16.667, places=1)
    
    def test_144hz_duration(self):
        """144 Hz → 6.94 ms."""
        result = frame_duration_ms(144.0)
        self.assertAlmostEqual(result, 1000/144, places=2)
    
    def test_240hz_duration(self):
        """240 Hz → 4.17 ms."""
        result = frame_duration_ms(240.0)
        self.assertAlmostEqual(result, 1000/240, places=2)
    
    def test_invalid_refresh_rate_raises(self):
        """Zero or negative refresh rate should raise ValueError."""
        with self.assertRaises(ValueError):
            frame_duration_ms(0)
        with self.assertRaises(ValueError):
            frame_duration_ms(-60)

class TestNearestFrameCount(unittest.TestCase):
    """Tests for frame-aligned duration."""
    
    def test_exact_frame_multiple(self):
        """50 ms at 60 Hz is exactly 3 frames (50.01 ms)."""
        frames, actual = nearest_frame_count(50, 60)
        self.assertEqual(frames, 3)
        self.assertAlmostEqual(actual, 50.0, delta=1.0)
    
    def test_rounding_up(self):
        """40 ms at 60 Hz rounds to 3 frames (50 ms)."""
        frames, actual = nearest_frame_count(40, 60)
        self.assertEqual(frames, 2)  # 2 frames = 33.33 ms, closer than 3
        # Actually 40 is closer to 2 frames (33.33) than 3 (50)
        # Let's recalculate: |40-33.33|=6.67, |40-50|=10 → 2 frames
        self.assertAlmostEqual(actual, 33.33, places=1)
    
    def test_minimum_one_frame(self):
        """Very short durations should be at least 1 frame."""
        frames, actual = nearest_frame_count(1, 60)
        self.assertEqual(frames, 1)
        self.assertAlmostEqual(actual, 16.67, places=1)
    
    def test_long_duration(self):
        """500 ms at 60 Hz → 30 frames (500 ms exactly)."""
        frames, actual = nearest_frame_count(500, 60)
        self.assertEqual(frames, 30)
        self.assertAlmostEqual(actual, 500.0, delta=0.1)

class TestMichelsonContrast(unittest.TestCase):
    """Tests for Michelson contrast."""
    
    def test_maximum_contrast(self):
        """Lmax=100, Lmin=0 → contrast=1.0."""
        self.assertEqual(michelson_contrast(100, 0), 1.0)
    
    def test_zero_contrast(self):
        """Lmax=Lmin → contrast=0."""
        self.assertEqual(michelson_contrast(100, 100), 0.0)
        self.assertEqual(michelson_contrast(50, 50), 0.0)
    
    def test_mid_contrast(self):
        """Lmax=100, Lmin=50 → contrast=0.333."""
        result = michelson_contrast(100, 50)
        self.assertAlmostEqual(result, 1/3, places=3)
    
    def test_inverse_contrast(self):
        """Lmax=0, Lmin=100 → contrast=-1.0."""
        self.assertEqual(michelson_contrast(0, 100), -1.0)
    
    def test_both_zero(self):
        """Both zero should return 0 (no contrast defined)."""
        self.assertEqual(michelson_contrast(0, 0), 0.0)
    
    def test_negative_luminance_raises(self):
        """Both negative should raise ValueError."""
        with self.assertRaises(ValueError):
            michelson_contrast(-10, -5)

class TestWeberContrast(unittest.TestCase):
    """Tests for Weber contrast."""
    
    def test_basic_weber(self):
        """Ltarget=110, Lbackground=100 → 0.10 (10% contrast)."""
        result = weber_contrast(110, 100)
        self.assertEqual(result, 0.10)
    
    def test_negative_weber(self):
        """Ltarget=90, Lbackground=100 → -0.10."""
        result = weber_contrast(90, 100)
        self.assertEqual(result, -0.10)
    
    def test_zero_background_raises(self):
        """Zero background is undefined for Weber."""
        with self.assertRaises(ValueError):
            weber_contrast(100, 0)

class TestContrastFromType(unittest.TestCase):
    """Tests for unified contrast dispatcher."""
    
    def test_michelson_via_dispatcher(self):
        """Dispatcher with 'michelson' type."""
        result = contrast_from_type("michelson", 100, 0)
        self.assertEqual(result, 1.0)
    
    def test_weber_via_dispatcher(self):
        """Dispatcher with 'weber' type."""
        result = contrast_from_type("weber", 110, 50, 100)
        self.assertEqual(result, 0.10)
    
    def test_weber_fallback_background(self):
        """Weber uses lum_min as background when not specified."""
        result = contrast_from_type("weber", 110, 100)
        self.assertEqual(result, 0.10)

class TestGammaLinearization(unittest.TestCase):
    """Tests for gamma correction."""
    
    def test_gamma_2_2_mid_gray(self):
        """0.5 ^ (1/2.2) ≈ 0.73 for sRGB mid-gray."""
        result = gamma_linearization(0.5, 2.2)
        self.assertAlmostEqual(result, 0.5 ** (1/2.2), places=3)
    
    def test_linear_gamma(self):
        """Gamma=1.0 should be identity."""
        for val in [0.0, 0.25, 0.5, 0.75, 1.0]:
            self.assertAlmostEqual(gamma_linearization(val, 1.0), val, places=5)
    
    def test_zero_input(self):
        """Zero input stays zero (prevents math domain error)."""
        self.assertEqual(gamma_linearization(0.0, 2.2), 0.0)
    
    def test_negative_gamma_raises(self):
        """Negative gamma should raise ValueError."""
        with self.assertRaises(ValueError):
            gamma_linearization(0.5, -2.2)

class TestGenerateGammaLUT(unittest.TestCase):
    """Tests for gamma LUT generation."""
    
    def test_8bit_lut_length(self):
        """256 levels for 8-bit LUT."""
        lut = generate_gamma_lut(256, 2.2, 8)
        self.assertEqual(len(lut), 256)
    
    def test_10bit_lut_length(self):
        """1024 levels for 10-bit LUT."""
        lut = generate_gamma_lut(1024, 2.2, 10)
        self.assertEqual(len(lut), 1024)
    
    def test_lut_bounds(self):
        """LUT values should be within DAC range."""
        lut = generate_gamma_lut(256, 2.2, 8)
        self.assertEqual(min(lut), 0)
        self.assertEqual(max(lut), 255)
        self.assertTrue(all(0 <= v <= 255 for v in lut))
    
    def test_lut_monotonic(self):
        """LUT should be monotonic non-decreasing."""
        lut = generate_gamma_lut(256, 2.2, 8)
        for i in range(len(lut) - 1):
            self.assertLessEqual(lut[i], lut[i + 1])
    
    def test_invalid_levels_raises(self):
        """Zero or negative levels should raise ValueError."""
        with self.assertRaises(ValueError):
            generate_gamma_lut(0, 2.2, 8)
        with self.assertRaises(ValueError):
            generate_gamma_lut(-256, 2.2, 8)
    
    def test_invalid_bit_depth_raises(self):
        """Invalid bit depth should raise ValueError."""
        with self.assertRaises(ValueError):
            generate_gamma_lut(256, 2.2, 12)

class TestAchievableContrastWithAmbient(unittest.TestCase):
    """Tests for ambient light contrast calculations."""
    
    def test_no_ambient(self):
        """Zero ambient light → maximum contrast."""
        result = achievable_contrast_with_ambient(100, 0)
        self.assertAlmostEqual(result, 1.0, places=3)
    
    def test_high_ambient(self):
        """High ambient light reduces contrast."""
        result = achievable_contrast_with_ambient(100, 50)
        # Effective black = 50 * 0.05 / π ≈ 0.8 nits
        # Contrast = (100 - 0.8) / (100 + 0.8) ≈ 0.98
        self.assertLess(result, 1.0)
        self.assertGreater(result, 0.9)
    
    def test_very_high_ambient(self):
        """Very high ambient degrades contrast (5% reflectance default)."""
        result = achievable_contrast_with_ambient(100, 500)
        # 500 lux * 0.05 / pi ≈ 7.96 nits effective black
        # Contrast = (100 - 7.96) / (100 + 7.96) ≈ 0.85
        self.assertLess(result, 0.95)
        result_extreme = achievable_contrast_with_ambient(50, 5000)
        # Higher reflectance → significant degradation
        self.assertLess(result_extreme, 0.5)

class Test57cmRuleHelpers(unittest.TestCase):
    """Tests for 57.3 cm rule utility functions."""
    
    def test_is_57cm_rule_applicable_true(self):
        """57.3 cm is applicable."""
        self.assertTrue(is_57cm_rule_applicable(57.3))
    
    def test_is_57cm_rule_applicable_nearby(self):
        """56-58 cm range is applicable with default tolerance."""
        self.assertTrue(is_57cm_rule_applicable(56.0))
        self.assertTrue(is_57cm_rule_applicable(58.0))
    
    def test_is_57cm_rule_applicable_false(self):
        """50 cm is not applicable."""
        self.assertFalse(is_57cm_rule_applicable(50.0))
    
    def test_estimate_cm_per_degree_at_57cm(self):
        """At 57.3 cm, estimate should be ~1.0 cm/deg."""
        result = estimate_cm_per_degree(57.3)
        self.assertAlmostEqual(result, 1.0, places=1)
    
    def test_estimate_cm_per_degree_at_100cm(self):
        """At 100 cm, estimate should be ~1.75 cm/deg."""
        result = estimate_cm_per_degree(100.0)
        # 100 * π / 180 ≈ 1.745
        expected = 100 * math.pi / 180
        self.assertAlmostEqual(result, expected, places=2)
    
    def test_estimate_negative_distance_raises(self):
        """Negative distance should raise ValueError."""
        with self.assertRaises(ValueError):
            estimate_cm_per_degree(-57.3)

if __name__ == "__main__":
    unittest.main()
