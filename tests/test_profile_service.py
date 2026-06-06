"""Profile service delegates to ``app_config()`` facade."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from application.services.app_config_service import AppConfigService, set_app_config_instance
from application.services.profile_service import (
    add_note,
    create_user,
    delete_note,
    delete_user,
    export_profile,
    get_active_user,
    get_notes,
    get_users,
    import_profile,
    set_active_user,
    update_user,
)

class TestProfileService(unittest.TestCase):
    def tearDown(self) -> None:
        set_app_config_instance(None)

    def test_profile_core_delegates(self) -> None:
        impl = MagicMock()
        impl.get_users.return_value = {"default": {"display_name": "Default"}}
        impl.get_active_user.return_value = "default"
        impl.set_active_user.return_value = True
        impl.create_user.return_value = True
        impl.update_user.return_value = True
        impl.delete_user.return_value = True
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertEqual(get_users(), {"default": {"display_name": "Default"}})
        self.assertEqual(get_active_user(), "default")
        self.assertTrue(set_active_user("default"))
        self.assertTrue(create_user("u1", "User 1", "desc", "#fff"))
        self.assertTrue(update_user("u1", display_name="User 2"))
        self.assertTrue(delete_user("u1"))

    def test_profile_import_export_and_notes_delegate(self) -> None:
        impl = MagicMock()
        impl.export_profile.return_value = True
        impl.import_profile.return_value = "Imported"
        impl.add_note.return_value = True
        impl.get_notes.return_value = [{"text": "n", "date": "d"}]
        impl.delete_note.return_value = True
        set_app_config_instance(AppConfigService(impl=impl))

        self.assertTrue(export_profile("default", "out.json"))
        self.assertEqual(import_profile("in.json"), "Imported")
        self.assertTrue(add_note("note"))
        self.assertEqual(get_notes(), [{"text": "n", "date": "d"}])
        self.assertTrue(delete_note(0))

        impl.export_profile.assert_called_once_with("default", "out.json")
        impl.import_profile.assert_called_once_with("in.json")
        impl.add_note.assert_called_once_with("note")
        impl.get_notes.assert_called_once_with()
        impl.delete_note.assert_called_once_with(0)

if __name__ == "__main__":
    unittest.main()
