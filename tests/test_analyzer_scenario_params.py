"""Tests for ``domain/use_cases/analyzer_scenario_params.py``."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from domain.use_cases.analyzer_scenario_params import (
    DEFAULT_ANALYZER_SCENARIO_PARAMS,
    merge_analyzer_step_params,
    normalize_detection_mode_for_analysis,
)

class TestMergeAnalyzerStepParams(unittest.TestCase):
    def test_empty_uses_defaults(self) -> None:
        out = merge_analyzer_step_params({})
        self.assertEqual(out["mode"], "batch")
        self.assertEqual(out["detection_mode"], "quality")
        self.assertEqual(out["detection_threshold"], 0.35)
        self.assertIn("mean_luminance", out["metrics"])
        self.assertTrue(out["preprocess"]["apply_exif_orientation"])
        self.assertEqual(out["preprocess"]["max_long_edge_px"], 0)

    def test_none_uses_defaults(self) -> None:
        out = merge_analyzer_step_params(None)
        self.assertEqual(out["mode"], DEFAULT_ANALYZER_SCENARIO_PARAMS["mode"])

    def test_preprocess_partial_merge(self) -> None:
        out = merge_analyzer_step_params({"preprocess": {"max_long_edge_px": 2048}})
        self.assertEqual(out["preprocess"]["max_long_edge_px"], 2048)
        self.assertTrue(out["preprocess"]["apply_exif_orientation"])

    def test_user_overrides_detection(self) -> None:
        out = merge_analyzer_step_params(
            {"detection_mode": "quality", "detection_threshold": 0.5}
        )
        self.assertEqual(out["detection_mode"], "quality")
        self.assertEqual(out["detection_threshold"], 0.5)

    def test_detection_fast_normalized_to_quality(self) -> None:
        out = merge_analyzer_step_params({"detection_mode": "fast"})
        self.assertEqual(out["detection_mode"], "quality")

    def test_detection_off_preserved(self) -> None:
        out = merge_analyzer_step_params({"detection_mode": "off"})
        self.assertEqual(out["detection_mode"], "off")

    def test_siglip_defaults_and_list_coercion(self) -> None:
        out = merge_analyzer_step_params({})
        self.assertEqual(out["siglip_focus_profile"], "default")
        self.assertEqual(out["siglip_custom_prompts"], [])
        bad = merge_analyzer_step_params({"siglip_custom_prompts": "not-a-list"})
        self.assertEqual(bad["siglip_custom_prompts"], [])

    def test_metrics_passthrough_includes_emotion_perceptclip(self) -> None:
        """Scenario / preset ``metrics`` lists are not stripped by merge (Torch vision)."""
        out = merge_analyzer_step_params(
            {
                "metrics": ["mean_luminance", "emotion_perceptclip", "scene_siglip"],
                "detection_mode": "off",
            }
        )
        self.assertEqual(
            out["metrics"],
            ["mean_luminance", "emotion_perceptclip", "scene_siglip"],
        )
        self.assertEqual(out["detection_mode"], "off")

class TestNormalizeDetectionModeForAnalysis(unittest.TestCase):
    def test_off_preserved(self) -> None:
        self.assertEqual(normalize_detection_mode_for_analysis("off"), "off")
        self.assertEqual(normalize_detection_mode_for_analysis(" OFF "), "off")

    def test_fast_maps_to_quality(self) -> None:
        self.assertEqual(normalize_detection_mode_for_analysis("fast"), "quality")

    def test_unknown_maps_to_quality(self) -> None:
        self.assertEqual(normalize_detection_mode_for_analysis("yolo"), "quality")
        self.assertEqual(normalize_detection_mode_for_analysis(None), "quality")

if __name__ == "__main__":
    unittest.main()
