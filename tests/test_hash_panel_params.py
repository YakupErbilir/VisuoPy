"""HashPanel get_params / set_params (preset yolları, mod, eşik, işlem)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from panels.hash_panel import HashPanel

class TestHashPanelParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def test_get_params_includes_paths_mode_action(self) -> None:
        p = HashPanel()
        p._input_batch.setText(r"C:\in\batch")
        p._input_single.setText(r"C:\in\one.png")
        p._phash_check.setChecked(True)
        p._thresh_spin.setValue(42)
        p._action_combo.setCurrentIndex(1)
        d = p.get_params()
        self.assertEqual(d["folder_path"], r"C:\in\batch")
        self.assertEqual(d["single_path"], r"C:\in\one.png")
        self.assertEqual(d["mode"], "batch")
        self.assertTrue(d["use_phash"])
        self.assertEqual(d["threshold"], 42)
        self.assertEqual(d["action"], "move")

    def test_set_params_restores_paths_and_mode(self) -> None:
        p = HashPanel()
        p.set_params(
            {
                "mode": "single",
                "folder_path": r"C:\ignored",
                "single_path": r"D:\pic.jpg",
                "use_phash": False,
                "threshold": 25,
                "action": "delete",
            }
        )
        self.assertEqual(p.get_params()["mode"], "single")
        self.assertEqual(p._input_single.text(), r"D:\pic.jpg")
        self.assertFalse(p._phash_check.isChecked())
        self.assertEqual(p._thresh_spin.value(), 25)
        self.assertEqual(p._action_combo.currentIndex(), 2)

    def test_set_params_ignores_non_dict(self) -> None:
        p = HashPanel()
        p._thresh_spin.setValue(7)
        p.set_params(None)  # type: ignore[arg-type]
        self.assertEqual(p._thresh_spin.value(), 7)

if __name__ == "__main__":
    unittest.main()
