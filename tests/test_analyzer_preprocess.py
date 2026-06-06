"""Tests for ``domain/use_cases/analyzer_preprocess.py``."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

from domain.use_cases import analyzer_preprocess as ap

class TestNormalizePreprocess(unittest.TestCase):
    def test_defaults(self) -> None:
        c = ap.normalize_preprocess_config(None)
        self.assertTrue(c.apply_exif_orientation)
        self.assertIsNone(c.max_long_edge_px)

    def test_dict_exif_off(self) -> None:
        c = ap.normalize_preprocess_config(
            {"apply_exif_orientation": False, "max_long_edge_px": 0}
        )
        self.assertFalse(c.apply_exif_orientation)
        self.assertIsNone(c.max_long_edge_px)

    def test_dict_max_edge(self) -> None:
        c = ap.normalize_preprocess_config({"max_long_edge_px": 2048})
        self.assertEqual(c.max_long_edge_px, 2048)

class TestLongEdgeLimit(unittest.TestCase):
    def test_noop_when_small(self) -> None:
        bgr = np.zeros((100, 80, 3), dtype=np.uint8)
        out = ap.apply_long_edge_limit(bgr, 2000)
        self.assertEqual(out.shape, bgr.shape)

    def test_scales_down(self) -> None:
        bgr = np.zeros((2000, 4000, 3), dtype=np.uint8)
        out = ap.apply_long_edge_limit(bgr, 1000)
        self.assertEqual(out.shape[1], 1000)
        self.assertEqual(out.shape[0], 500)

if __name__ == "__main__":
    unittest.main()
