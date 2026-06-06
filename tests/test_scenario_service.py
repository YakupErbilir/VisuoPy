"""Scenario application service delegates to ``app_config()`` facade."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from application.services.app_config_service import AppConfigService, set_app_config_instance
from application.services.scenario_service import (
    delete_scenario,
    export_scenario,
    import_scenario,
    list_scenarios,
    load_scenario,
    save_scenario,
)

class TestScenarioService(unittest.TestCase):
    def tearDown(self) -> None:
        set_app_config_instance(None)

    def test_list_and_load_delegate_to_facade(self) -> None:
        impl = MagicMock()
        impl.get_scenarios.return_value = [{"name": "A", "step_count": 1}]
        impl.load_scenario.return_value = {"name": "A", "steps": []}
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertEqual(list_scenarios(), [{"name": "A", "step_count": 1}])
        self.assertEqual(load_scenario("A"), {"name": "A", "steps": []})
        impl.get_scenarios.assert_called_once_with(for_user=None)
        impl.load_scenario.assert_called_once_with(
            "A", for_user=None, scenario_id=None
        )

    def test_save_and_delete_delegate_to_facade(self) -> None:
        impl = MagicMock()
        impl.save_scenario.return_value = True
        impl.delete_scenario.return_value = True
        set_app_config_instance(AppConfigService(impl=impl))

        steps = [{"tool": "hash", "preset": "current", "params": {}}]
        self.assertTrue(save_scenario("Flow", steps, "in", "out"))
        self.assertTrue(delete_scenario("Flow"))
        impl.save_scenario.assert_called_once_with("Flow", steps, "in", "out")
        impl.delete_scenario.assert_called_once_with(
            "Flow", requester=None, scenario_id=None
        )

    def test_import_export_delegate_to_facade(self) -> None:
        impl = MagicMock()
        impl.export_scenario.return_value = True
        impl.import_scenario.return_value = "Flow 2"
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertTrue(export_scenario("Flow", "out.json"))
        self.assertEqual(import_scenario("in.json"), "Flow 2")
        impl.export_scenario.assert_called_once_with("Flow", "out.json")
        impl.import_scenario.assert_called_once_with("in.json")

if __name__ == "__main__":
    unittest.main()
