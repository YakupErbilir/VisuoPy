"""RenamerPanel get_params / set_params (preset yolları)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from panels.renamer_panel import RenamerPanel

class TestRenamerPanelParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def test_get_params_includes_paths(self) -> None:
        p = RenamerPanel()
        p._input_batch.setText(r"C:\in\batch")
        p._input_single.setText(r"C:\in\one.png")
        d = p.get_params()
        self.assertEqual(d["folder_path"], r"C:\in\batch")
        self.assertEqual(d["single_path"], r"C:\in\one.png")

    def test_set_params_restores_paths_and_keeps_rule(self) -> None:
        p = RenamerPanel()
        p.set_params(
            {
                "mode": "single",
                "folder_path": r"C:\ignored",
                "single_path": r"D:\pic.jpg",
                "rename_mode": 0,
                "sep": "-",
            }
        )
        self.assertEqual(p.get_params()["mode"], "single")
        self.assertEqual(p._input_single.text(), r"D:\pic.jpg")
        self.assertTrue(len(p._rules) >= 1)

if __name__ == "__main__":
    unittest.main()
