"""Sprint 3 / C10 — SkeletonRow + SkeletonContainer testleri.

Kapsam:
  - SkeletonRow: blok sayısı, opacity effect var.
  - SkeletonRow: set_opacity [0,1] sıkıştırma.
  - SkeletonRow: apply_theme crash yok.
  - SkeletonRow: esnek (width=0) blok Expanding.
  - SkeletonContainer: row sayısı doğru.
  - SkeletonContainer: start() → anim listesi dolu.
  - SkeletonContainer: stop() → anim listesi boş, opacity 1.0.
  - SkeletonContainer: apply_theme crash yok.
  - SkeletonBlock: apply_theme crash yok.
  - SkeletonContainer: start+stop idempotent.
"""

from __future__ import annotations

import unittest

try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

@_skip
class TestSkeletonRow(unittest.TestCase):
    def test_single_flexible_block(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow(widths=[0])
        self.assertEqual(len(r._blocks), 1)

    def test_multiple_blocks(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow(widths=[120, 80, 0])
        self.assertEqual(len(r._blocks), 3)

    def test_has_opacity_effect(self):
        from utils.skeleton_row import SkeletonRow
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        r = SkeletonRow()
        self.assertIsInstance(r._opacity_effect, QGraphicsOpacityEffect)

    def test_set_opacity_clamps_high(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow()
        r.set_opacity(2.5)
        self.assertAlmostEqual(r._opacity_effect.opacity(), 1.0)

    def test_set_opacity_clamps_low(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow()
        r.set_opacity(-1.0)
        self.assertAlmostEqual(r._opacity_effect.opacity(), 0.0)

    def test_set_opacity_mid(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow()
        r.set_opacity(0.5)
        self.assertAlmostEqual(r._opacity_effect.opacity(), 0.5)

    def test_apply_theme_no_crash(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow(widths=[100, 0])
        r.apply_theme()

    def test_default_widths_one_flexible(self):
        from utils.skeleton_row import SkeletonRow
        r = SkeletonRow()
        self.assertEqual(len(r._blocks), 1)

@_skip
class TestSkeletonBlock(unittest.TestCase):
    def test_fixed_width_set(self):
        from utils.skeleton_row import SkeletonBlock
        b = SkeletonBlock(width=150, height=16)
        self.assertEqual(b.width(), 150)

    def test_fixed_height_set(self):
        from utils.skeleton_row import SkeletonBlock
        b = SkeletonBlock(width=100, height=20)
        self.assertEqual(b.height(), 20)

    def test_apply_theme_no_crash(self):
        from utils.skeleton_row import SkeletonBlock
        b = SkeletonBlock(width=80, height=14)
        b.apply_theme()

@_skip
class TestSkeletonContainer(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self._parent = QWidget()

    def tearDown(self):
        self._parent.deleteLater()

    def _make(self, rows=4, **kw):
        from utils.skeleton_row import SkeletonContainer
        return SkeletonContainer(rows=rows, parent=self._parent, **kw)

    def test_row_count(self):
        c = self._make(rows=5)
        self.assertEqual(len(c._rows), 5)

    def test_default_row_count(self):
        c = self._make(rows=4)
        self.assertEqual(len(c._rows), 4)

    def test_start_fills_anims(self):
        c = self._make(rows=3)
        c.start()
        self.assertEqual(len(c._anims), 3)
        c.stop()

    def test_stop_clears_anims(self):
        c = self._make(rows=3)
        c.start()
        c.stop()
        self.assertEqual(len(c._anims), 0)

    def test_stop_restores_opacity(self):
        c = self._make(rows=2)
        c.start()
        c.stop()
        for row in c._rows:
            self.assertAlmostEqual(row._opacity_effect.opacity(), 1.0)

    def test_apply_theme_no_crash(self):
        c = self._make(rows=2)
        c.apply_theme()

    def test_start_stop_idempotent(self):
        c = self._make(rows=2)
        c.start()
        c.stop()
        c.start()
        c.stop()
        self.assertEqual(len(c._anims), 0)

    def test_min_rows_1(self):
        c = self._make(rows=0)
        self.assertGreaterEqual(len(c._rows), 1)

if __name__ == "__main__":
    unittest.main()
