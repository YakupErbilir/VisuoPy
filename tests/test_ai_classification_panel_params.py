"""AiDrivenClassificationPanel get_params / set_params (preset + senaryo köprüsü)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from panels.ai_driven_classification_panel import AiDrivenClassificationPanel
from workers.file_mode import FileMode

class TestAiClassificationPanelParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def test_get_params_includes_mode(self) -> None:
        p = AiDrivenClassificationPanel()
        p.set_mode(FileMode.SINGLE)
        d = p.get_params()
        self.assertEqual(d["mode"], "single")
        self.assertIn("method", d)
        self.assertIn("rule_lines", d)

    def test_set_params_roundtrip_method_excel_and_mode(self) -> None:
        p = AiDrivenClassificationPanel()
        p.set_params(
            {
                "mode": "single",
                "method": "excel",
                "operation_mode": "move",
                "dry_run": False,
                "excel_path": r"C:\fake\labels.xlsx",
                "excel_sheet": "S1",
                "excel_key_col": "fn",
                "excel_label_col": "lab",
                "rule_lines": "a => A",
                "fallback_label": "misc",
                "ai_labels": "x,y",
                "ai_decision_threshold": 0.42,
            }
        )
        self.assertEqual(p.get_params()["mode"], "single")
        self.assertEqual(p.get_params()["method"], "excel")
        self.assertEqual(p.get_params()["operation_mode"], "move")
        self.assertFalse(p.get_params()["dry_run"])
        self.assertEqual(p.get_params()["excel_path"], r"C:\fake\labels.xlsx")
        self.assertEqual(p.get_params()["excel_sheet"], "S1")
        self.assertEqual(p.get_params()["excel_key_col"], "fn")
        self.assertEqual(p.get_params()["excel_label_col"], "lab")
        self.assertIn("a => A", p.get_params()["rule_lines"])
        self.assertEqual(p.get_params()["fallback_label"], "misc")
        self.assertEqual(p.get_params()["ai_labels"], "x,y")
        self.assertAlmostEqual(p.get_params()["ai_decision_threshold"], 0.42, places=2)

    def test_simulate_radio_keeps_operation_mode_for_worker(self) -> None:
        p = AiDrivenClassificationPanel()
        p.radio_move.setChecked(True)
        p.radio_sim.setChecked(True)
        d = p.get_params()
        self.assertTrue(d["dry_run"])
        self.assertEqual(d["operation_mode"], "move")
        p.set_params({"operation_mode": "copy", "dry_run": True})
        self.assertTrue(p.get_params()["dry_run"])
        self.assertEqual(p.get_params()["operation_mode"], "copy")

if __name__ == "__main__":
    unittest.main()
