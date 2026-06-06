"""Sprint 4 / D3 — SegmentedControl testleri.

Kapsam:
  - Başlangıçta verilen current index aktif olur.
  - set_current: signal emit, btn checked durumu.
  - set_current ile aynı index'e tekrar gelinince signal emit etmez.
  - Geçersiz index'te sessiz kalır.
  - set_labels metni günceller.
  - apply_theme çağrısı hata vermez.
  - _TOTAL buton sayısı = label sayısı.
  - current_index() doğru değeri döner.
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
class TestSegmentedControl(unittest.TestCase):
    def _make(self, labels=None, current=0):
        from utils.segmented_control import SegmentedControl
        return SegmentedControl(labels or ["A", "B", "C"], current=current)

    def test_initial_current(self):
        seg = self._make(current=1)
        self.assertEqual(seg.current_index(), 1)
        seg.deleteLater()

    def test_initial_default_is_zero(self):
        seg = self._make()
        self.assertEqual(seg.current_index(), 0)
        seg.deleteLater()

    def test_btn_count_matches_labels(self):
        labels = ["X", "Y", "Z"]
        seg = self._make(labels)
        self.assertEqual(len(seg._btns), 3)
        seg.deleteLater()

    def test_set_current_changes_index(self):
        seg = self._make()
        seg.set_current(2)
        self.assertEqual(seg.current_index(), 2)
        seg.deleteLater()

    def test_set_current_checks_btn(self):
        seg = self._make()
        seg.set_current(1)
        self.assertTrue(seg._btns[1].isChecked())
        self.assertFalse(seg._btns[0].isChecked())
        seg.deleteLater()

    def test_set_current_emits_signal(self):
        seg = self._make()
        received = []
        seg.current_changed.connect(received.append)
        seg.set_current(2)
        self.assertEqual(received, [2])
        seg.deleteLater()

    def test_set_same_index_no_signal(self):
        seg = self._make(current=0)
        received = []
        seg.current_changed.connect(received.append)
        seg.set_current(0)
        self.assertEqual(received, [])
        seg.deleteLater()

    def test_invalid_index_ignored(self):
        seg = self._make()
        seg.set_current(99)
        self.assertEqual(seg.current_index(), 0)
        seg.deleteLater()

    def test_set_labels_updates_text(self):
        seg = self._make(["Alpha", "Beta"])
        seg.set_labels(["Uno", "Dos"])
        self.assertEqual(seg._btns[0].text(), "Uno")
        self.assertEqual(seg._btns[1].text(), "Dos")
        seg.deleteLater()

    def test_apply_theme_no_exception(self):
        seg = self._make()
        try:
            seg.apply_theme()
        except Exception as e:
            self.fail(f"apply_theme() hata verdi: {e}")
        seg.deleteLater()

    def test_single_segment(self):
        seg = self._make(["Solo"])
        self.assertEqual(seg.current_index(), 0)
        seg.set_current(0)
        self.assertTrue(seg._btns[0].isChecked())
        seg.deleteLater()

if __name__ == "__main__":
    unittest.main()
