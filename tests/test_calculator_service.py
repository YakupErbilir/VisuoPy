"""
Tests for application/services/calculator_service.py

Mocked infrastructure + real domain functions.
"""
from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from application.services.calculator_service import CalculatorService, CalculationResult
from infrastructure.hardware.display_probe import DisplayInfo

class TestCalculatorService(unittest.TestCase):
    """Integration tests for CalculatorService with mocked infrastructure."""
    
    def test_calculate_visual_angle_basic(self):
        """Visual angle calculation delegates to domain correctly."""
        service = CalculatorService()
        result = service.calculate_visual_angle(
            size_cm=1.0,
            distance_cm=57.3,
            use_57cm_rule=True
        )
        
        self.assertEqual(result.category, "spatial")
        self.assertEqual(result.operation, "visual_angle")
        self.assertAlmostEqual(result.outputs["angle_degrees"], 1.0, places=1)
        self.assertAlmostEqual(result.outputs["angle_minutes"], 60.0, delta=0.1)
    
    def test_calculate_ppd(self):
        """PPD calculation works correctly."""
        service = CalculatorService()
        result = service.calculate_ppd(
            screen_width_px=1920,
            screen_width_cm=52.7,
            distance_cm=57.3
        )
        
        self.assertEqual(result.category, "spatial")
        self.assertEqual(result.operation, "pixels_per_degree")
        self.assertIn("ppd", result.outputs)
        self.assertIn("recommended", result.outputs)
    
    def test_detect_and_calculate_ppd_fallback(self):
        """When display_probe returns no physical size, warn user."""
        mock_probe = MagicMock()
        mock_probe.get_primary_display.return_value = DisplayInfo(
            width_px=1920,
            height_px=1080,
            width_cm=None,
            height_cm=None,
            refresh_rate_hz=60.0,
            gamma=2.2,
            bit_depth=8,
            name="Unknown"
        )
        
        service = CalculatorService(display_probe=mock_probe)
        result = service.detect_display_and_calculate_ppd(distance_cm=57.3)
        
        self.assertEqual(result.category, "spatial")
        self.assertEqual(result.operation, "ppd_auto")
        self.assertTrue(len(result.warnings) > 0)
        self.assertIn("unavailable", result.warnings[0].lower())
    
    def test_calculate_eccentricity(self):
        """Eccentricity calculation with visual acuity warnings."""
        service = CalculatorService()
        
        # Small eccentricity - no warning
        result_small = service.calculate_eccentricity(
            stimulus_x_px=100, stimulus_y_px=100,
            fovea_x_px=100, fovea_y_px=100,
            ppd=37.0
        )
        self.assertEqual(result_small.outputs["eccentricity_deg"], 0.0)
        
        # Large eccentricity - warning
        result_large = service.calculate_eccentricity(
            stimulus_x_px=500, stimulus_y_px=100,
            fovea_x_px=100, fovea_y_px=100,
            ppd=37.0
        )
        self.assertTrue(len(result_large.warnings) > 0)
    
    def test_calculate_frame_info(self):
        """Frame duration calculation."""
        service = CalculatorService()
        result = service.calculate_frame_info(
            refresh_rate_hz=60.0,
            desired_duration_ms=50.0
        )
        
        self.assertEqual(result.category, "timing")
        self.assertEqual(result.operation, "frame_info")
        self.assertIn("frame_duration_ms", result.outputs)
        self.assertIn("nearest_frames", result.outputs)
        self.assertEqual(result.outputs["nearest_frames"], 3)
    
    def test_calculate_contrast_michelson(self):
        """Michelson contrast calculation."""
        service = CalculatorService()
        result = service.calculate_contrast(
            lum_max=100,
            lum_min=0,
            contrast_type="michelson"
        )
        
        self.assertEqual(result.category, "lighting")
        self.assertEqual(result.operation, "michelson_contrast")
        self.assertEqual(result.outputs["contrast"], 1.0)
    
    def test_calculate_contrast_weber(self):
        """Weber contrast calculation."""
        service = CalculatorService()
        result = service.calculate_contrast(
            lum_max=110,
            lum_min=100,
            contrast_type="weber",
            lum_background=100
        )
        
        self.assertEqual(result.operation, "weber_contrast")
        self.assertAlmostEqual(result.outputs["contrast"], 0.10, places=2)
    
    def test_assess_ambient_suitability(self):
        """Ambient light assessment."""
        service = CalculatorService()
        result = service.assess_ambient_suitability(
            ambient_lux=10.0,
            screen_max_nits=100.0,
            desired_contrast=0.90
        )
        
        self.assertEqual(result.category, "lighting")
        self.assertEqual(result.operation, "ambient_assessment")
        self.assertIn("achievable_contrast", result.outputs)
        self.assertIn("suitable", result.outputs)
    
    def test_generate_gamma_lut(self):
        """Gamma LUT generation."""
        service = CalculatorService()
        result = service.calculate_gamma_lut(
            target_luminance=[0.0, 0.5, 1.0],
            display_gamma=2.2,
            bit_depth=8
        )
        
        self.assertEqual(result.category, "lighting")
        self.assertEqual(result.operation, "gamma_lut")
        self.assertEqual(len(result.outputs["lut_values"]), 3)
        self.assertEqual(result.outputs["min"], 0)
        self.assertEqual(result.outputs["max"], 255)
    
    def test_result_is_serializable(self):
        """CalculationResult can be converted to dict for storage."""
        service = CalculatorService()
        result = service.calculate_visual_angle(1.0, 57.3)
        
        # Should be convertible to dict (for settings persistence)
        result_dict = {
            "category": result.category,
            "operation": result.operation,
            "inputs": result.inputs,
            "outputs": result.outputs,
            "warnings": result.warnings,
            "timestamp": result.timestamp
        }
        
        self.assertIsInstance(result_dict, dict)
        self.assertIn("timestamp", result_dict)

if __name__ == "__main__":
    unittest.main()
