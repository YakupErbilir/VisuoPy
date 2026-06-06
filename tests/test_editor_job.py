"""Tests for application/services/editor_job.py (requires PySide6)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

from application.services.editor_job import EditorImageBridge, bgr_to_preview_qimage

class TestPreviewQImage(unittest.TestCase):
    def test_bgr_to_preview_dimensions(self) -> None:
        bgr = np.zeros((12, 24, 3), dtype=np.uint8)
        bgr[:, :] = (10, 100, 200)
        q = bgr_to_preview_qimage(bgr)
        self.assertEqual(q.width(), 24)
        self.assertEqual(q.height(), 12)

    def test_bridge_alias_matches(self) -> None:
        bgr = np.zeros((4, 6, 3), dtype=np.uint8)
        a = bgr_to_preview_qimage(bgr)
        b = EditorImageBridge.to_preview_qimage(bgr)
        self.assertEqual(a.width(), b.width())
        self.assertEqual(a.height(), b.height())
        self.assertEqual(a.format(), b.format())

if __name__ == "__main__":
    unittest.main()
