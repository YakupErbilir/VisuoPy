"""``utils`` package barrel: ``ConfigManager`` is not re-exported (İterasyon 79)."""

import unittest

class TestUtilsInitExports(unittest.TestCase):
    def test_config_manager_not_on_utils_package(self) -> None:
        import utils

        self.assertFalse(
            hasattr(utils, "ConfigManager"),
            "Use utils.config_manager.ConfigManager or app_config(); not from utils import",
        )
        self.assertNotIn("ConfigManager", utils.__all__)

if __name__ == "__main__":
    unittest.main()
