"""Settings service delegates config payload read/write via ``app_config()`` facade."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import application.services.settings_service as settings_service
from application.services.app_config_service import AppConfigService, set_app_config_instance
from application.services.settings_service import (
    create_backup_archive,
    export_all_config,
    get_settings,
    import_all_config,
    restore_backup_archive,
    save_settings,
    save_window_state,
)

class TestSettingsService(unittest.TestCase):
    def tearDown(self) -> None:
        set_app_config_instance(None)

    def test_get_and_save_settings_delegate_to_data_payload(self) -> None:
        impl = MagicMock()
        impl._data = {"settings": {"language": "tr", "autosave": True}}
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertEqual(get_settings(), {"language": "tr", "autosave": True})
        save_settings({"language": "en", "autosave": False})
        self.assertEqual(impl._data["settings"], {"language": "en", "autosave": False})
        impl.save.assert_called_once_with()

    def test_export_and_import_full_config_payload(self) -> None:
        impl = MagicMock()
        impl._data = {"settings": {"theme": "dark"}, "users": {"default": {"display_name": "Default"}}}
        set_app_config_instance(AppConfigService(impl=impl))

        with tempfile.TemporaryDirectory() as tmp:
            export_path = Path(tmp) / "out.json"
            import_path = Path(tmp) / "in.json"
            import_path.write_text(
                json.dumps({"settings": {"theme": "light"}, "x": 1}, ensure_ascii=False),
                encoding="utf-8",
            )

            export_all_config(str(export_path))
            exported = json.loads(export_path.read_text(encoding="utf-8"))
            self.assertEqual(exported["settings"]["theme"], "dark")

            import_all_config(str(import_path))
            self.assertEqual(impl._data["settings"]["theme"], "light")
            self.assertEqual(impl._data["x"], 1)
            self.assertEqual(impl.save.call_count, 1)

    def test_save_window_state_updates_settings_payload(self) -> None:
        impl = MagicMock()
        impl._data = {"settings": {"theme": "dark"}}
        set_app_config_instance(AppConfigService(impl=impl))

        save_window_state(window_maximized=False, window_width=1600, window_height=900)
        self.assertEqual(impl._data["settings"]["window_maximized"], False)
        self.assertEqual(impl._data["settings"]["window_width"], 1600)
        self.assertEqual(impl._data["settings"]["window_height"], 900)
        impl.save.assert_called_once_with()

    def test_backup_and_restore_archive_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config_dir = base / "config"
            profiles_dir = base / "profiles"
            scenarios_dir = base / "scenarios"
            config_dir.mkdir()
            profiles_dir.mkdir()
            scenarios_dir.mkdir()
            (config_dir / "a.json").write_text('{"a":1}', encoding="utf-8")
            (profiles_dir / "b.json").write_text('{"b":1}', encoding="utf-8")
            (scenarios_dir / "c.json").write_text('{"c":1}', encoding="utf-8")

            with (
                patch.object(settings_service, "get_config_dir", return_value=str(config_dir)),
                patch.object(settings_service, "get_profiles_dir", return_value=str(profiles_dir)),
                patch.object(settings_service, "get_scenarios_dir", return_value=str(scenarios_dir)),
            ):
                archive = base / "backup.zip"
                create_backup_archive(str(archive))
                self.assertTrue(archive.exists())

                # Change config file, then restore and confirm zip content is extracted.
                (config_dir / "a.json").write_text('{"a":2}', encoding="utf-8")
                restore_backup_archive(str(archive))
                self.assertEqual((config_dir / "a.json").read_text(encoding="utf-8"), '{"a":1}')
                self.assertTrue((base / "config_backup_before_restore").exists())

if __name__ == "__main__":
    unittest.main()
