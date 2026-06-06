"""Preset application service delegates to ``app_config()`` facade."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from application.services.app_config_service import AppConfigService, set_app_config_instance
from application.services.preset_service import delete_preset, get_presets, save_preset

class TestPresetService(unittest.TestCase):
    def tearDown(self) -> None:
        set_app_config_instance(None)

    def test_get_presets_delegates_to_facade(self) -> None:
        impl = MagicMock()
        impl.get_presets.return_value = {"A": {"x": 1}}
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertEqual(get_presets("hash"), {"A": {"x": 1}})
        impl.get_presets.assert_called_once_with("hash")

    def test_save_and_delete_delegate_to_facade(self) -> None:
        impl = MagicMock()
        impl.save_preset.return_value = True
        impl.delete_preset.return_value = True
        set_app_config_instance(AppConfigService(impl=impl))

        params = {"threshold": 4}
        self.assertTrue(save_preset("hash", "Quick", params))
        self.assertTrue(delete_preset("hash", "Quick"))
        impl.save_preset.assert_called_once_with("hash", "Quick", params)
        impl.delete_preset.assert_called_once_with("hash", "Quick")

if __name__ == "__main__":
    unittest.main()
