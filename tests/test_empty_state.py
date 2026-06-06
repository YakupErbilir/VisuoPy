"""Sprint 3 / C7 — EmptyState widget testleri.

Kapsam:
  - __init__: title/body/action_text doğru yerleştirilir.
  - set_visible: görünürlük değişir.
  - set_texts: başlık + açıklama güncellenir.
  - set_action_text: buton metni + görünürlük.
  - action_clicked sinyali bağlanır ve tetiklenir.
  - _apply_theme: exception yok.
  - action_text="" → buton gizli başlar.
  - action_text dolu → buton görünür başlar.
  - Signal bağlantısı çalışır.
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
class TestEmptyStateBasic(unittest.TestCase):
    def _make(self, **kw):
        from utils.empty_state import EmptyState
        return EmptyState(**kw)

    def test_title_set(self):
        w = self._make(title="Sonuç yok", body="")
        self.assertEqual(w._title_lbl.text(), "Sonuç yok")

    def test_body_set(self):
        w = self._make(title="", body="Klasör seçin.")
        self.assertEqual(w._body_lbl.text(), "Klasör seçin.")

    def test_action_btn_hidden_when_empty(self):
        w = self._make(title="T", action_text="")
        self.assertFalse(w._action_btn.isVisible())

    def test_action_btn_visible_when_set(self):
        w = self._make(title="T", action_text="Başlat")
        self.assertFalse(w._action_btn.isHidden())

    def test_action_btn_text(self):
        w = self._make(title="T", action_text="Klasör Seç")
        self.assertEqual(w._action_btn.text(), "Klasör Seç")

@_skip
class TestEmptyStateAPI(unittest.TestCase):
    def _make(self, **kw):
        from utils.empty_state import EmptyState
        return EmptyState(**kw)

    def test_set_visible_false(self):
        w = self._make(title="T")
        w.set_visible(False)
        self.assertFalse(w.isVisible())

    def test_set_visible_true(self):
        w = self._make(title="T")
        w.set_visible(False)
        w.set_visible(True)
        self.assertTrue(w.isVisible())

    def test_set_texts_updates_title(self):
        w = self._make(title="Eski")
        w.set_texts(title="Yeni")
        self.assertEqual(w._title_lbl.text(), "Yeni")
        self.assertEqual(w._title_text, "Yeni")

    def test_set_texts_updates_body(self):
        w = self._make(title="T", body="Eski")
        w.set_texts(body="Yeni açıklama")
        self.assertEqual(w._body_lbl.text(), "Yeni açıklama")

    def test_set_action_text_shows_btn(self):
        w = self._make(title="T", action_text="")
        w.set_action_text("Başlat")
        self.assertFalse(w._action_btn.isHidden())
        self.assertEqual(w._action_btn.text(), "Başlat")

    def test_set_action_text_hides_btn(self):
        w = self._make(title="T", action_text="X")
        w.set_action_text("")
        self.assertFalse(w._action_btn.isVisible())

    def test_set_icon_no_crash(self):
        w = self._make(title="T")
        w.set_icon("trash")

    def test_apply_theme_no_crash(self):
        w = self._make(title="T", body="B", action_text="A")
        w._apply_theme()

@_skip
class TestEmptyStateSignal(unittest.TestCase):
    def test_action_clicked_signal(self):
        from utils.empty_state import EmptyState
        w = EmptyState(title="T", action_text="Tıkla")
        received = []
        w.action_clicked.connect(lambda: received.append(True))
        w._action_btn.click()
        self.assertEqual(received, [True])

    def test_action_clicked_not_fired_without_click(self):
        from utils.empty_state import EmptyState
        w = EmptyState(title="T", action_text="X")
        received = []
        w.action_clicked.connect(lambda: received.append(True))
        self.assertEqual(received, [])

if __name__ == "__main__":
    unittest.main()
