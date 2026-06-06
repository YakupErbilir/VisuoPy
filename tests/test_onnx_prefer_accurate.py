"""ONNX model path priority: GPU→accurate-first vs CPU→light-first."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import config_manager as cm

class TestResolvePreferAccurate(unittest.TestCase):
    def test_explicit_overrides_env(self) -> None:
        with patch.dict(os.environ, {"YERB_ONNX_PREFER_ACCURATE": "light"}):
            self.assertTrue(cm.resolve_prefer_accurate(True))
            self.assertFalse(cm.resolve_prefer_accurate(False))

    def test_env_light(self) -> None:
        with patch.dict(os.environ, {"YERB_ONNX_PREFER_ACCURATE": "cpu"}):
            self.assertFalse(cm.resolve_prefer_accurate(None))

    def test_env_accurate(self) -> None:
        with patch.dict(os.environ, {"YERB_ONNX_PREFER_ACCURATE": "1"}):
            self.assertTrue(cm.resolve_prefer_accurate(None))

    def test_yolo_tier_lists_differ(self) -> None:
        self.assertNotEqual(cm._YOLO_ACCURATE_FIRST[0], cm._YOLO_LIGHT_FIRST[0])

    def test_seg_tier_lists_differ(self) -> None:
        self.assertNotEqual(cm._SEG_ACCURATE_FIRST[0], cm._SEG_LIGHT_FIRST[0])

if __name__ == "__main__":
    unittest.main()
