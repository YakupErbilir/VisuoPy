"""ResizerPanel get_params / set_params (preset yolları + resize_method)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from panels.resizer_panel import ResizerPanel

class TestResizerPanelParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def test_get_params_includes_paths_and_method(self) -> None:
        p = ResizerPanel()
        p._input_batch.setText(r"C:\in\batch")
        p._input_single.setText(r"C:\in\one.png")
        p._output_edit.setText(r"C:\out")
        p._method_combo.setCurrentIndex(1)
        d = p.get_params()
        self.assertEqual(d["folder_path"], r"C:\in\batch")
        self.assertEqual(d["single_path"], r"C:\in\one.png")
        self.assertEqual(d["output_dir"], r"C:\out")
        self.assertEqual(d["resize_method"], "crop")

    def test_set_params_restores_paths(self) -> None:
        p = ResizerPanel()
        p.set_params(
            {
                "mode": "single",
                "folder_path": r"C:\ignored",
                "single_path": r"D:\pic.jpg",
                "output_dir": r"D:\out",
                "width": 640,
                "height": 480,
            }
        )
        self.assertEqual(p.get_params()["mode"], "single")
        self.assertEqual(p._input_single.text(), r"D:\pic.jpg")
        self.assertEqual(p._output_edit.text(), r"D:\out")
        self.assertEqual(p.get_params()["width"], 640)

if __name__ == "__main__":
    unittest.main()
