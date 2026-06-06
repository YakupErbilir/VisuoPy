"""Config path/model/log helpers should delegate via ``app_config()`` facade."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from application.services.config_paths_service import (
    check_onnx_classifier_hq,
    check_onnx_model,
    check_segmentation_onnx_path,
    check_yolo_onnx_path,
    ensure_user_files,
    get_config_dir,
    get_current_log_path,
    get_logs_dir,
    get_models_dir,
    get_profiles_dir,
    get_scenarios_dir,
)

class TestConfigPathsService(unittest.TestCase):
    def test_helpers_return_string_shapes(self) -> None:
        self.assertIsInstance(get_config_dir(), str)
        self.assertIsInstance(get_profiles_dir(), str)
        self.assertIsInstance(get_scenarios_dir(), str)
        self.assertIsInstance(get_models_dir(), str)
        self.assertIsInstance(get_logs_dir(), str)
        self.assertIsInstance(get_current_log_path(), str)
        presets_path, log_path = ensure_user_files()
        self.assertIsInstance(presets_path, str)
        self.assertIsInstance(log_path, str)
        model_path = check_onnx_model()
        self.assertTrue(model_path is None or isinstance(model_path, str))
        hq_path = check_onnx_classifier_hq()
        self.assertTrue(hq_path is None or isinstance(hq_path, str))
        yolo_path = check_yolo_onnx_path()
        self.assertTrue(yolo_path is None or isinstance(yolo_path, str))
        seg_path = check_segmentation_onnx_path()
        self.assertTrue(seg_path is None or isinstance(seg_path, str))

if __name__ == "__main__":
    unittest.main()
