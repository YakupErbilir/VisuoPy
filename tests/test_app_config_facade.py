"""``AppConfigService`` facade: injection + ``__getattr__`` delegation (mock ConfigManager)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import utils.config_manager as cm
from application.services.app_config_service import (
    AppConfigService,
    app_config,
    set_app_config_instance,
)

class TestAppConfigFacade(unittest.TestCase):
    def tearDown(self) -> None:
        set_app_config_instance(None)

    def test_getattr_delegates_to_impl(self) -> None:
        impl = MagicMock()
        impl.get_users.return_value = {"x": 1}
        svc = AppConfigService(impl=impl)
        self.assertEqual(svc.get_users(), {"x": 1})
        impl.get_users.assert_called_once_with()

    def test_explicit_path_methods_ignore_impl_for_paths(self) -> None:
        """Explicit ``get_*_dir`` methods call module helpers, not ``_impl.get_*``."""
        impl = MagicMock()
        impl.get_config_dir.return_value = "/bogus/config"
        svc = AppConfigService(impl=impl)
        self.assertEqual(svc.get_config_dir(), cm.get_config_dir())
        self.assertNotEqual(svc.get_config_dir(), "/bogus/config")
        impl.get_config_dir.assert_not_called()

    def test_singleton_replace_and_clear(self) -> None:
        set_app_config_instance(None)
        first = app_config()
        self.assertIs(app_config(), first)
        impl = MagicMock()
        injected = AppConfigService(impl=impl)
        set_app_config_instance(injected)
        self.assertIs(app_config(), injected)
        set_app_config_instance(None)
        after = app_config()
        self.assertIsNot(after, injected)

if __name__ == "__main__":
    unittest.main()
