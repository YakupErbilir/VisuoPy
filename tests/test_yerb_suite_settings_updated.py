"""Targeted tests for MainWindow settings.updated handling."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from infrastructure.events import AppEvent
from yerb_suite import MainWindow

class TestMainWindowSettingsUpdatedEvent(unittest.TestCase):
    def _window_stub(self) -> MainWindow:
        win = MainWindow.__new__(MainWindow)
        win._master_log = MagicMock()
        win._animations_enabled = True
        return win

    def test_updates_animations_enabled_from_payload_values(self) -> None:
        win = self._window_stub()
        evt = AppEvent(
            topic="settings.updated",
            payload={
                "source": "settings_panel",
                "keys": ["animations"],
                "values": {"animations": False},
            },
        )

        MainWindow._on_app_event(win, evt)

        self.assertFalse(win._animations_enabled)

    @patch("yerb_suite.get_settings", return_value={"log_level": "debug"})
    def test_logs_live_settings_message_for_settings_panel_source_in_debug(self, _mock_get_settings) -> None:
        win = self._window_stub()
        evt = AppEvent(
            topic="settings.updated",
            payload={"source": "settings_panel", "keys": ["animations"], "values": {}},
        )

        MainWindow._on_app_event(win, evt)

        win._master_log.append_log.assert_called_with(
            "[settings:settings_panel] Canli ayar guncellendi: animations",
            "info",
        )

    @patch("yerb_suite.get_settings", return_value={"log_level": "info"})
    def test_skips_live_settings_message_when_not_debug(self, _mock_get_settings) -> None:
        win = self._window_stub()
        evt = AppEvent(
            topic="settings.updated",
            payload={"source": "settings_panel", "keys": [], "values": {}},
        )

        MainWindow._on_app_event(win, evt)

        win._master_log.append_log.assert_not_called()

    @patch("yerb_suite.get_settings", return_value={"log_level": "debug"})
    def test_truncates_long_key_list_in_debug_log(self, _mock_get_settings) -> None:
        win = self._window_stub()
        evt = AppEvent(
            topic="settings.updated",
            payload={
                "source": "settings_panel",
                "keys": ["k1", "k2", "k3", "k4", "k5"],
                "values": {},
            },
        )

        MainWindow._on_app_event(win, evt)

        win._master_log.append_log.assert_called_with(
            "[settings:settings_panel] Canli ayar guncellendi: k1, k2, k3, ...",
            "info",
        )

    @patch("yerb_suite.get_settings", return_value={"animations": False})
    def test_animations_fallback_reads_settings_when_values_missing(self, _mock_get_settings) -> None:
        win = self._window_stub()
        evt = AppEvent(
            topic="settings.updated",
            payload={"source": "unknown", "keys": ["animations"], "values": {}},
        )

        MainWindow._on_app_event(win, evt)

        self.assertFalse(win._animations_enabled)

if __name__ == "__main__":
    unittest.main()
