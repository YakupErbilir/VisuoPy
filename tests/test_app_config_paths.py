"""Ensure app_config path helpers match utils.config_manager (single source of truth)."""

import unittest

class TestAppConfigPaths(unittest.TestCase):
    def test_delegates_to_config_manager_helpers(self):
        import utils.config_manager as cm
        from application.services.app_config_service import app_config

        impl = cm.ConfigManager()
        self.assertEqual(impl.get_config_dir(), cm.get_config_dir())
        self.assertEqual(impl.get_profiles_dir(), cm.get_profiles_dir())
        self.assertEqual(impl.get_scenarios_dir(), cm.get_scenarios_dir())
        self.assertEqual(impl.get_logs_dir(), cm.get_logs_dir())
        log_path = impl.get_current_log_path()
        self.assertTrue(log_path.startswith(impl.get_logs_dir()))
        self.assertTrue(log_path.endswith(".log"))
        self.assertEqual(impl.get_current_log_path(), log_path)

        cfg = app_config()
        self.assertEqual(cfg.get_config_dir(), cm.get_config_dir())
        self.assertEqual(cfg.get_profiles_dir(), cm.get_profiles_dir())
        self.assertEqual(cfg.get_scenarios_dir(), cm.get_scenarios_dir())
        self.assertEqual(cfg.get_models_dir(), cm.get_models_dir())
        self.assertEqual(cfg.get_logs_dir(), cm.get_logs_dir())
        self.assertEqual(cfg.check_onnx_model(), cm.check_onnx_model())
        self.assertEqual(cfg.ensure_user_files(), cm.ensure_user_files())

if __name__ == "__main__":
    unittest.main()
