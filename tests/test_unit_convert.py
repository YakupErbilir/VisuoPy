"""
Tests for domain/use_cases/unit_convert.py

Pure unit tests for unit conversion functions.
"""
from __future__ import annotations

import math
import unittest

from domain.use_cases.unit_convert import (
    cm_to_inches,
    inches_to_cm,
    mm_to_cm,
    cm_to_mm,
    lux_to_nits,
    nits_to_lux,
    nits_to_cdm2,
    cdm2_to_nits,
    degrees_to_pixels,
    pixels_to_degrees,
    ms_to_frames,
    frames_to_ms,
    dpi_to_dpcm,
    dpcm_to_dpi,
    normalize_to_float,
    float_to_normalized,
)

class TestLengthConversions(unittest.TestCase):
    """Tests for length/distance conversions."""
    
    def test_cm_to_inches(self):
        """2.54 cm = 1 inch."""
        self.assertAlmostEqual(cm_to_inches(2.54), 1.0, places=5)
        self.assertAlmostEqual(cm_to_inches(10.0), 3.937, places=2)
    
    def test_inches_to_cm(self):
        """1 inch = 2.54 cm."""
        self.assertAlmostEqual(inches_to_cm(1.0), 2.54, places=5)
        self.assertAlmostEqual(inches_to_cm(24.0), 60.96, places=2)
    
    def test_round_trip_inches_cm(self):
        """cm → inches → cm should be identity."""
        original = 15.0
        converted = inches_to_cm(cm_to_inches(original))
        self.assertAlmostEqual(converted, original, places=5)
    
    def test_mm_to_cm(self):
        """10 mm = 1 cm."""
        self.assertEqual(mm_to_cm(10.0), 1.0)
        self.assertEqual(mm_to_cm(100.0), 10.0)
    
    def test_cm_to_mm(self):
        """1 cm = 10 mm."""
        self.assertEqual(cm_to_mm(1.0), 10.0)
        self.assertEqual(cm_to_mm(0.5), 5.0)
    
    def test_mm_cm_round_trip(self):
        """mm → cm → mm should be identity."""
        original = 25.4  # 1 inch in mm
        converted = cm_to_mm(mm_to_cm(original))
        self.assertAlmostEqual(converted, original, places=5)

class TestLuminanceConversions(unittest.TestCase):
    """Tests for luminance/illuminance conversions."""
    
    def test_lux_to_nits_perfect_reflector(self):
        """100 lux on perfect white surface."""
        # L = E / π for perfect reflector
        result = lux_to_nits(100, reflectance=1.0)
        expected = 100 / math.pi
        self.assertAlmostEqual(result, expected, places=2)
    
    def test_lux_to_nits_gray_surface(self):
        """100 lux on 18% gray surface."""
        result = lux_to_nits(100, reflectance=0.18)
        expected = 100 * 0.18 / math.pi
        self.assertAlmostEqual(result, expected, places=2)
    
    def test_nits_to_lux(self):
        """Convert nits back to lux."""
        nits = 31.83  # ~100 lux / π
        result = nits_to_lux(nits, reflectance=1.0)
        expected = nits * math.pi
        self.assertAlmostEqual(result, expected, places=1)
    
    def test_nits_lux_round_trip(self):
        """lux → nits → lux should be identity."""
        original = 100.0
        converted = nits_to_lux(lux_to_nits(original, 1.0), 1.0)
        self.assertAlmostEqual(converted, original, places=5)
    
    def test_zero_reflectance_raises(self):
        """Zero reflectance should raise ValueError."""
        with self.assertRaises(ValueError):
            nits_to_lux(100, reflectance=0)
        with self.assertRaises(ValueError):
            nits_to_lux(100, reflectance=-0.1)
    
    def test_nits_to_cdm2_identity(self):
        """Nits and cd/m² are synonymous."""
        self.assertEqual(nits_to_cdm2(100), 100)
        self.assertEqual(nits_to_cdm2(0), 0)
    
    def test_cdm2_to_nits_identity(self):
        """cd/m² to nits is identity."""
        self.assertEqual(cdm2_to_nits(100), 100)
        self.assertEqual(cdm2_to_nits(0), 0)

class TestVisualAnglePixelConversions(unittest.TestCase):
    """Tests for degrees ↔ pixels conversions."""
    
    def test_degrees_to_pixels(self):
        """1 degree at 37 PPD = 37 pixels."""
        self.assertEqual(degrees_to_pixels(1.0, 37.0), 37.0)
        self.assertEqual(degrees_to_pixels(2.0, 37.0), 74.0)
    
    def test_pixels_to_degrees(self):
        """37 pixels at 37 PPD = 1 degree."""
        self.assertEqual(pixels_to_degrees(37.0, 37.0), 1.0)
        self.assertEqual(pixels_to_degrees(74.0, 37.0), 2.0)
    
    def test_round_trip_degrees_pixels(self):
        """degrees → pixels → degrees should be identity."""
        original = 5.0
        ppd = 37.0
        converted = pixels_to_degrees(degrees_to_pixels(original, ppd), ppd)
        self.assertAlmostEqual(converted, original, places=5)
    
    def test_zero_ppd_raises(self):
        """Zero PPD should raise ValueError."""
        with self.assertRaises(ValueError):
            pixels_to_degrees(37, 0)

class TestTimeConversions(unittest.TestCase):
    """Tests for time/frame conversions."""
    
    def test_ms_to_frames_60hz(self):
        """50 ms at 60 Hz = 3 frames (approximately)."""
        result = ms_to_frames(50, 60)
        expected = 50 / (1000/60)  # 3 frames
        self.assertAlmostEqual(result, expected, places=1)
    
    def test_frames_to_ms_60hz(self):
        """3 frames at 60 Hz = 50 ms."""
        result = frames_to_ms(3, 60)
        expected = 3 * (1000/60)
        self.assertAlmostEqual(result, expected, places=1)
    
    def test_ms_frames_round_trip(self):
        """ms → frames → ms should be identity."""
        original = 100.0
        refresh = 60.0
        converted = frames_to_ms(ms_to_frames(original, refresh), refresh)
        self.assertAlmostEqual(converted, original, places=5)

class TestResolutionConversions(unittest.TestCase):
    """Tests for DPI/DPCM conversions."""
    
    def test_dpi_to_dpcm(self):
        """1 DPI = 0.3937 DPCM (dots per cm)."""
        self.assertAlmostEqual(dpi_to_dpcm(1.0), 1/2.54, places=4)
        self.assertAlmostEqual(dpi_to_dpcm(96), 96/2.54, places=1)
    
    def test_dpcm_to_dpi(self):
        """1 DPCM = 2.54 DPI."""
        self.assertAlmostEqual(dpcm_to_dpi(1.0), 2.54, places=2)
    
    def test_dpi_dpcm_round_trip(self):
        """dpi → dpcm → dpi should be identity."""
        original = 96.0
        converted = dpcm_to_dpi(dpi_to_dpcm(original))
        self.assertAlmostEqual(converted, original, places=5)

class TestBitDepthConversions(unittest.TestCase):
    """Tests for bit depth normalization."""
    
    def test_normalize_8bit_min(self):
        """0 in 8-bit = 0.0 float."""
        self.assertEqual(normalize_to_float(0, 8), 0.0)
    
    def test_normalize_8bit_max(self):
        """255 in 8-bit = 1.0 float."""
        self.assertEqual(normalize_to_float(255, 8), 1.0)
    
    def test_normalize_8bit_mid(self):
        """127 in 8-bit ≈ 0.498 float."""
        self.assertAlmostEqual(normalize_to_float(127, 8), 127/255, places=3)
    
    def test_normalize_10bit(self):
        """1023 in 10-bit = 1.0."""
        self.assertEqual(normalize_to_float(1023, 10), 1.0)
    
    def test_float_to_normalized_8bit_min(self):
        """0.0 → 0 in 8-bit."""
        self.assertEqual(float_to_normalized(0.0, 8), 0)
    
    def test_float_to_normalized_8bit_max(self):
        """1.0 → 255 in 8-bit."""
        self.assertEqual(float_to_normalized(1.0, 8), 255)
    
    def test_float_to_normalized_8bit_mid(self):
        """0.5 → 128 (rounded) in 8-bit."""
        self.assertEqual(float_to_normalized(0.5, 8), 128)
    
    def test_float_clamping(self):
        """Values outside [0, 1] should be clamped."""
        self.assertEqual(float_to_normalized(-0.5, 8), 0)
        self.assertEqual(float_to_normalized(1.5, 8), 255)
    
    def test_round_trip_normalization(self):
        """float → normalized → float should be approximate identity."""
        original = 0.5
        bit_depth = 8
        normalized = float_to_normalized(original, bit_depth)
        recovered = normalize_to_float(normalized, bit_depth)
        # Due to quantization, won't be exact
        self.assertAlmostEqual(recovered, original, delta=0.01)

if __name__ == "__main__":
    unittest.main()
