"""Tests for application.services.graceful_degradation. Run from src: python -m unittest tests.test_graceful_degradation -v"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from application.services.graceful_degradation import (
    GRACEFUL_LOG_ERROR_MAX_LEN,
    format_graceful_master_log_line,
    notify_graceful_degradation,
    reset_graceful_notification_state,
)

class TestNotifyGraceful(unittest.TestCase):
    def setUp(self) -> None:
        reset_graceful_notification_state()

    @patch("application.services.graceful_degradation.event_bus.publish")
    def test_publishes_expected_topic_and_payload(self, mock_publish: MagicMock) -> None:
        self.assertTrue(
            notify_graceful_degradation("analyzer", "onnx_missing", skipped_metrics=["a", "b"])
        )
        mock_publish.assert_called_once()
        topic, payload = mock_publish.call_args[0]
        self.assertEqual(topic, "graceful_degradation.applied")
        self.assertEqual(payload["panel"], "analyzer")
        self.assertEqual(payload["reason"], "onnx_missing")
        self.assertEqual(payload["skipped_metrics"], ["a", "b"])

    @patch("application.services.graceful_degradation.event_bus.publish")
    def test_extra_error_and_source(self, mock_publish: MagicMock) -> None:
        notify_graceful_degradation(
            "analyzer",
            "onnx_load_error",
            error="bad onnx",
            source="analysis_worker",
        )
        payload = mock_publish.call_args[0][1]
        self.assertEqual(payload["error"], "bad onnx")
        self.assertEqual(payload["source"], "analysis_worker")

    @patch("application.services.graceful_degradation.event_bus.publish")
    def test_dedupe_same_panel_reason_skips_second_publish(self, mock_publish: MagicMock) -> None:
        self.assertTrue(notify_graceful_degradation("hash", "imagehash_missing"))
        self.assertFalse(notify_graceful_degradation("hash", "imagehash_missing"))
        mock_publish.assert_called_once()

    @patch("application.services.graceful_degradation.event_bus.publish")
    def test_different_reason_publishes_again(self, mock_publish: MagicMock) -> None:
        notify_graceful_degradation("analyzer", "yolo_model_missing")
        notify_graceful_degradation("analyzer", "segmentation_model_missing")
        self.assertEqual(mock_publish.call_count, 2)

class TestFormatMasterLogLine(unittest.TestCase):
    def test_no_error_reason_only(self) -> None:
        line = format_graceful_master_log_line(
            "settings",
            {"panel": "settings", "reason": "onnx_model_missing", "models_dir": "/x"},
        )
        self.assertEqual(line, "[settings] graceful degradation: onnx_model_missing")

    def test_truncates_long_error(self) -> None:
        long_err = "E" * (GRACEFUL_LOG_ERROR_MAX_LEN + 50)
        line = format_graceful_master_log_line(
            "analyzer",
            {"panel": "analyzer", "reason": "onnx_load_error", "error": long_err},
        )
        self.assertIn("onnx_load_error", line)
        self.assertIn("...", line)
        # Parantez içi hata parçası üst sınırda biter
        self.assertTrue(line.endswith(")"))
        inner = line[line.index("(") + 1 : -1]
        self.assertLessEqual(len(inner), GRACEFUL_LOG_ERROR_MAX_LEN)

    def test_newlines_in_error_flattened(self) -> None:
        line = format_graceful_master_log_line(
            "analyzer",
            {"reason": "x", "error": "a\nb\nc"},
        )
        self.assertNotIn("\n", line)
        self.assertIn("a b c", line)

if __name__ == "__main__":
    unittest.main()
