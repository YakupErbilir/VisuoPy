"""ImageQualityEnhancerPanel get_params / set_params roundtrip tests."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from panels.image_quality_enhancer_panel import ImageQualityEnhancerPanel

class TestImageQualityEnhancerPanelParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def test_get_params_contains_mode_task_and_model(self) -> None:
        p = ImageQualityEnhancerPanel()
        d = p.get_params()
        self.assertIn("mode", d)
        self.assertIn("task", d)
        self.assertIn("model_key", d)
        self.assertIn("upscale_factor", d)
        self.assertIn("preclean_enabled", d)
        self.assertIn("tile_enabled", d)

    def test_set_params_roundtrip(self) -> None:
        p = ImageQualityEnhancerPanel()
        p.set_params(
            {
                "mode": "single",
                "task": "deblur",
                "model_key": "aura_sr",
                "operation_mode": "move",
                "upscale_factor": 4,
                "denoise_strength": 0.2,
                "deblur_strength": 0.7,
                "preclean_enabled": True,
                "preclean_strength": 0.3,
                "tile_enabled": True,
                "tile_size": 896,
                "tile_overlap": 96,
                "dry_run": True,
            }
        )
        d = p.get_params()
        self.assertEqual(d["mode"], "single")
        self.assertEqual(d["task"], "deblur")
        self.assertEqual(d["model_key"], "fftformer")
        self.assertEqual(d["operation_mode"], "move")
        self.assertEqual(d["upscale_factor"], 4)
        self.assertAlmostEqual(d["denoise_strength"], 0.2, places=2)
        self.assertAlmostEqual(d["deblur_strength"], 0.7, places=2)
        self.assertTrue(d["preclean_enabled"])
        self.assertAlmostEqual(d["preclean_strength"], 0.3, places=2)
        self.assertTrue(d["tile_enabled"])
        self.assertEqual(d["tile_size"], 896)
        self.assertEqual(d["tile_overlap"], 96)
        self.assertTrue(d["dry_run"])

    def test_task_model_mapping(self) -> None:
        p = ImageQualityEnhancerPanel()
        p.set_params({"task": "super_resolution"})
        self.assertIn(
            str(p.get_params()["model_key"]),
            {"aura_sr", "pft_sr"},
        )
        p.set_params({"task": "denoise"})
        self.assertEqual(str(p.get_params()["model_key"]), "restormer")
        p.set_params({"task": "deblur"})
        self.assertEqual(str(p.get_params()["model_key"]), "fftformer")

if __name__ == "__main__":
    unittest.main()
