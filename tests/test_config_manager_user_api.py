"""ConfigManager profile/user API — was referenced but missing from class body."""

import unittest

class TestConfigManagerUserApi(unittest.TestCase):
    def test_user_helpers_exist_and_types(self):
        from utils.config_manager import ConfigManager

        cm = ConfigManager()
        self.assertIsInstance(cm.get_users(), dict)
        self.assertIsInstance(cm.get_active_user(), str)
        cm.save()

    def test_set_active_user_persists_key(self):
        from utils.config_manager import ConfigManager

        cm = ConfigManager()
        prev = cm.get_active_user()
        try:
            cm.set_active_user(prev)
            self.assertEqual(cm.get_active_user(), prev)
        finally:
            cm.set_active_user(prev)

if __name__ == "__main__":
    unittest.main()
