"""Sprint 3 / A6 — ToastOverlay FIFO kuyruk testleri.

Kapsam:
  - enqueue: mesaj kuyruğa eklenir, _showing=False iken hemen _show_next çağrılır.
  - queue_size: bekleyen sayısı doğru döner.
  - clear_queue: bekleyenleri temizler.
  - QUEUE_CAP=3 aşılırsa en eski mesaj düşer.
  - show_message: enqueue'ya delegate eder (geriye dönük uyumluluk).
  - level normalizasyonu: bilinmeyen level → "info".
  - _on_fade_finished: _showing=False; kuyruk doluysa _show_next tetiklenir.
  - _ToastItem dataclass alanları doğru.
  - QUEUE_CAP sabiti 3.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch, call

class TestToastItemDataclass(unittest.TestCase):
    def test_defaults(self):
        from utils.toast_overlay import _ToastItem
        item = _ToastItem(message="hello")
        self.assertEqual(item.message, "hello")
        self.assertEqual(item.level, "info")
        self.assertEqual(item.duration_ms, 3800)
        self.assertEqual(item.motion_profile, "normal")
        self.assertTrue(item.animations_enabled)

    def test_custom_values(self):
        from utils.toast_overlay import _ToastItem
        item = _ToastItem(message="x", level="ok", duration_ms=2000,
                          motion_profile="slow", animations_enabled=False)
        self.assertEqual(item.level, "ok")
        self.assertEqual(item.duration_ms, 2000)
        self.assertFalse(item.animations_enabled)

class TestQueueCap(unittest.TestCase):
    def test_queue_cap_is_3(self):
        from utils.toast_overlay import QUEUE_CAP
        self.assertEqual(QUEUE_CAP, 3)

try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

@_skip
class TestToastOverlayQueue(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self._parent = QWidget()
        self._parent.resize(800, 600)

    def tearDown(self):
        self._parent.deleteLater()

    def _make(self):
        from utils.toast_overlay import ToastOverlay
        return ToastOverlay(self._parent)

    def test_initial_state(self):
        t = self._make()
        self.assertFalse(t._showing)
        self.assertEqual(len(t._queue), 0)

    def test_enqueue_starts_show_when_idle(self):
        t = self._make()
        t._show_next = MagicMock()
        t.enqueue("msg1")
        t._show_next.assert_called_once()

    def test_enqueue_does_not_call_show_when_busy(self):
        t = self._make()
        t._showing = True
        t._show_next = MagicMock()
        t.enqueue("msg")
        t._show_next.assert_not_called()
        self.assertEqual(len(t._queue), 1)

    def test_queue_size_returns_pending(self):
        t = self._make()
        t._showing = True
        t.enqueue("a")
        t.enqueue("b")
        self.assertEqual(t.queue_size(), 2)

    def test_clear_queue(self):
        t = self._make()
        t._showing = True
        t.enqueue("a")
        t.enqueue("b")
        t.clear_queue()
        self.assertEqual(t.queue_size(), 0)

    def test_cap_drops_oldest(self):
        t = self._make()
        t._showing = True
        t.enqueue("a")
        t.enqueue("b")
        t.enqueue("c")
        self.assertEqual(t.queue_size(), 3)
        t.enqueue("d")  # "a" düşmeli
        self.assertEqual(t.queue_size(), 3)
        messages = [item.message for item in list(t._queue)]
        self.assertNotIn("a", messages)
        self.assertIn("d", messages)

    def test_level_normalization_unknown(self):
        t = self._make()
        t._showing = True
        t.enqueue("msg", level="invalid_level")
        self.assertEqual(t._queue[-1].level, "info")

    def test_level_valid_kept(self):
        for lvl in ("ok", "warn", "err", "info"):
            t = self._make()
            t._showing = True
            t.enqueue("msg", level=lvl)
            self.assertEqual(t._queue[-1].level, lvl)

    def test_duration_minimum_1200(self):
        t = self._make()
        t._showing = True
        t.enqueue("msg", duration_ms=100)
        self.assertGreaterEqual(t._queue[-1].duration_ms, 1200)

    def test_show_message_delegates_to_enqueue(self):
        t = self._make()
        t.enqueue = MagicMock()
        t.show_message("hello", "ok", 2000, motion_profile="fast", animations_enabled=False)
        t.enqueue.assert_called_once_with(
            "hello", "ok", 2000,
            motion_profile="fast",
            animations_enabled=False,
        )

    def test_on_fade_finished_sets_showing_false(self):
        t = self._make()
        t._showing = True
        t._fade_anim = None
        t._on_fade_finished()
        self.assertFalse(t._showing)

    def test_on_fade_finished_triggers_next(self):
        t = self._make()
        t._showing = True
        t._fade_anim = None
        t._show_next = MagicMock()
        t._queue.append(MagicMock())  # bir mesaj ekle
        t._on_fade_finished()
        t._show_next.assert_called_once()

    def test_on_fade_finished_no_next_when_empty(self):
        t = self._make()
        t._showing = True
        t._fade_anim = None
        t._show_next = MagicMock()
        t._on_fade_finished()
        t._show_next.assert_not_called()

    def test_show_next_sets_showing_true(self):
        from utils.toast_overlay import _ToastItem
        t = self._make()
        t._queue.append(_ToastItem(message="hi"))
        t._show_next()
        self.assertTrue(t._showing)

    def test_show_next_empty_queue_sets_showing_false(self):
        t = self._make()
        t._showing = True
        t._show_next()
        self.assertFalse(t._showing)

if __name__ == "__main__":
    unittest.main()
