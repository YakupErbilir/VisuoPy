"""Scenario preset token compatibility helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from panels.home_panel import ScenarioUIBlock

class TestScenarioPresetToken(unittest.TestCase):
    def test_current_preset_token_compatibility(self) -> None:
        self.assertTrue(ScenarioUIBlock._is_current_preset(""))
        self.assertTrue(ScenarioUIBlock._is_current_preset("(Current UI Settings)"))
        self.assertTrue(ScenarioUIBlock._is_current_preset("(Mevcut Arayüz Ayarları)"))
        self.assertFalse(ScenarioUIBlock._is_current_preset("Preset A"))

if __name__ == "__main__":
    unittest.main()
