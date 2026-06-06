"""Tests for Analyzer-related defaults in ``utils.config_manager``."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import config_manager as cm

class TestDefaultDetectionMode(unittest.TestCase):
    def test_missing_env_is_quality(self) -> None:
        old = os.environ.pop("YERB_DETECTION_MODE", None)
        try:
            self.assertEqual(cm.default_detection_mode(), "quality")
        finally:
            if old is not None:
                os.environ["YERB_DETECTION_MODE"] = old

    def test_off_preserved(self) -> None:
        with patch.dict(os.environ, {"YERB_DETECTION_MODE": "off"}, clear=False):
            self.assertEqual(cm.default_detection_mode(), "off")

    def test_fast_maps_to_quality(self) -> None:
        with patch.dict(os.environ, {"YERB_DETECTION_MODE": "fast"}, clear=False):
            self.assertEqual(cm.default_detection_mode(), "quality")

    def test_unknown_maps_to_quality(self) -> None:
        with patch.dict(os.environ, {"YERB_DETECTION_MODE": "banana"}, clear=False):
            self.assertEqual(cm.default_detection_mode(), "quality")

    def test_uppercase_off(self) -> None:
        with patch.dict(os.environ, {"YERB_DETECTION_MODE": " OFF "}, clear=False):
            self.assertEqual(cm.default_detection_mode(), "off")

class TestResolveHfCacheDir(unittest.TestCase):
    def test_hf_hub_cache_wins(self) -> None:
        with patch.dict(
            os.environ,
            {"HF_HUB_CACHE": r"C:\hf_hub", "HF_HOME": r"D:\ignored"},
            clear=False,
        ):
            self.assertEqual(cm.resolve_hf_cache_dir(), Path(r"C:\hf_hub"))

    def test_hf_home_hub(self) -> None:
        with patch.dict(
            os.environ,
            {"HF_HUB_CACHE": "", "HF_HOME": r"E:\hfhome"},
            clear=False,
        ):
            self.assertEqual(cm.resolve_hf_cache_dir(), Path(r"E:\hfhome") / "hub")

    def test_default_under_home(self) -> None:
        fake_home = Path(r"C:\Users\TestUser")
        with patch("utils.config_manager.Path.home", return_value=fake_home):
            with patch.dict(
                os.environ,
                {"HF_HUB_CACHE": "", "HF_HOME": ""},
                clear=False,
            ):
                self.assertEqual(
                    cm.resolve_hf_cache_dir(),
                    fake_home / ".cache" / "huggingface" / "hub",
                )

class TestModelCacheReexportsResolve(unittest.TestCase):
    def test_same_object_as_config_manager(self) -> None:
        from application.services import model_cache_service as mcs

        self.assertIs(mcs.resolve_hf_cache_dir, cm.resolve_hf_cache_dir)

if __name__ == "__main__":
    unittest.main()
