"""Sprint 3 / C5 (NotificationCenter) + C6 (fuzzy/frecency) testleri.

C5 kapsam:
  - push: bildirim eklenir.
  - push: MAX_NOTIFS aşılmaz.
  - unread_count: push'tan sonra artar.
  - unread_count: show_popover'dan sonra sıfırlanır.
  - clear: tümü silinir.
  - unread_changed sinyali push'ta tetiklenir.
  - level normalizasyonu: bilinmeyen → "info".
  - _NotifItem: ts string, read=False.

C6 kapsam:
  - fuzzy_score: tam eşleşme > 0.
  - fuzzy_score: eşleşmeme → -1.
  - fuzzy_score: ardışık eşleşme bonus (yüksek puan).
  - fuzzy_score: başlangıç bonusu.
  - fuzzy_score: boş sorgu → 0.
  - record_frecency: sayacı artırır.
  - frecency_score: kayıt yokken 0.
  - frecency_score: kayıt var iken > 0.
  - CommandPaletteDialog._apply_filter: sorgu boşken tüm öğeler görünür.
  - CommandPaletteDialog._apply_filter: eşleşmeyenler gizlenir.
"""

from __future__ import annotations

import unittest

# ── C6: fuzzy / frecency (Qt gerektirmez) ────────────────────────────────────

class TestFuzzyScore(unittest.TestCase):
    def _fn(self, q, t):
        from utils.command_palette import fuzzy_score
        return fuzzy_score(q, t)

    def test_exact_match_positive(self):
        self.assertGreater(self._fn("hash", "Hash"), 0)

    def test_no_match_minus_one(self):
        self.assertEqual(self._fn("xyz", "Hash"), -1)

    def test_empty_query_zero(self):
        self.assertEqual(self._fn("", "Hash"), 0)

    def test_consecutive_bonus(self):
        # "has" → ardışık; "h_a_s" dağınık olandan fazla puan
        score_consec = self._fn("has", "Hash Aracı")
        score_sparse = self._fn("haa", "Hash Aracı")
        self.assertGreater(score_consec, score_sparse)

    def test_start_bonus(self):
        # baştan eşleşme ortadan eşleşmeden fazla puan alır
        start = self._fn("ha", "Hash")
        mid   = self._fn("as", "Hash")
        self.assertGreater(start, mid)

    def test_subsequence_match(self):
        # "hs" → h..s eşleşmeli
        self.assertGreater(self._fn("hs", "Hash"), 0)

    def test_case_insensitive(self):
        self.assertGreater(self._fn("HASH", "hash aracı"), 0)

class TestFrecency(unittest.TestCase):
    def setUp(self):
        from utils.command_palette import _frecency_counts, _frecency_last
        _frecency_counts.clear()
        _frecency_last.clear()

    def test_score_zero_before_record(self):
        from utils.command_palette import frecency_score
        self.assertEqual(frecency_score("nav:0"), 0.0)

    def test_score_positive_after_record(self):
        from utils.command_palette import frecency_score, record_frecency
        record_frecency("nav:0")
        self.assertGreater(frecency_score("nav:0"), 0.0)

    def test_multiple_records_higher(self):
        from utils.command_palette import frecency_score, record_frecency
        record_frecency("nav:0")
        s1 = frecency_score("nav:0")
        record_frecency("nav:0")
        s2 = frecency_score("nav:0")
        self.assertGreater(s2, s1)

# ── C5: NotificationCenter (Qt gerektirir) ────────────────────────────────────

try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

@_skip
class TestNotificationCenter(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self._parent = QWidget()
        self._parent.resize(800, 600)

    def tearDown(self):
        self._parent.deleteLater()

    def _make(self):
        from utils.notification_center import NotificationCenter
        return NotificationCenter(parent=self._parent)

    def test_push_adds_item(self):
        nc = self._make()
        nc.push("Test mesajı")
        self.assertEqual(len(nc._notifs), 1)

    def test_push_unread_count(self):
        nc = self._make()
        nc.push("a")
        nc.push("b")
        self.assertEqual(nc.unread_count, 2)

    def test_clear_removes_all(self):
        nc = self._make()
        nc.push("a")
        nc.push("b")
        nc.clear()
        self.assertEqual(len(nc._notifs), 0)
        self.assertEqual(nc.unread_count, 0)

    def test_max_notifs_cap(self):
        from utils.notification_center import MAX_NOTIFS
        nc = self._make()
        for i in range(MAX_NOTIFS + 10):
            nc.push(f"msg {i}")
        self.assertEqual(len(nc._notifs), MAX_NOTIFS)

    def test_unread_changed_signal(self):
        nc = self._make()
        received = []
        nc.unread_changed.connect(received.append)
        nc.push("x")
        self.assertTrue(any(v > 0 for v in received))

    def test_level_normalization(self):
        nc = self._make()
        nc.push("msg", level="INVALID")
        self.assertEqual(nc._notifs[0].level, "info")

    def test_valid_levels_kept(self):
        nc = self._make()
        for lvl in ("ok", "warn", "err", "info"):
            nc.push("msg", level=lvl)
        levels = [n.level for n in nc._notifs]
        self.assertIn("ok",   levels)
        self.assertIn("warn", levels)
        self.assertIn("err",  levels)
        self.assertIn("info", levels)

    def test_notif_item_defaults(self):
        nc = self._make()
        nc.push("hello", level="ok")
        item = nc._notifs[0]
        self.assertFalse(item.read)
        self.assertIsInstance(item.ts, str)
        self.assertGreater(len(item.ts), 0)

    def test_newest_first(self):
        nc = self._make()
        nc.push("first")
        nc.push("second")
        self.assertEqual(nc._notifs[0].message, "second")

    def test_button_widget(self):
        from PySide6.QtWidgets import QPushButton
        nc = self._make()
        self.assertIsInstance(nc.button(), QPushButton)

    def test_apply_theme_no_crash(self):
        nc = self._make()
        nc.apply_theme()

@_skip
class TestCommandPaletteFilter(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QWidget
        from utils.command_palette import _frecency_counts, _frecency_last
        _frecency_counts.clear()
        _frecency_last.clear()
        self._parent = QWidget()
        self._parent.resize(800, 600)

    def tearDown(self):
        self._parent.deleteLater()

    def _make_dlg(self):
        from utils.command_palette import CommandPaletteDialog
        return CommandPaletteDialog(
            parent=self._parent,
            on_navigate=lambda i: None,
            on_open_folder=lambda p: None,
            get_recent_folders=lambda: [],
        )

    def test_empty_query_all_visible(self):
        dlg = self._make_dlg()
        dlg._filter.setText("")
        dlg._apply_filter()
        visible = sum(
            0 if dlg._list.item(i).isHidden() else 1
            for i in range(dlg._list.count())
        )
        self.assertGreater(visible, 0)

    def test_no_match_hides_items(self):
        dlg = self._make_dlg()
        dlg._filter.setText("XYZXYZXYZ")
        dlg._apply_filter()
        data_visible = sum(
            1 for i in range(dlg._list.count())
            if not dlg._list.item(i).isHidden()
            and dlg._list.item(i).data(0x0100) is not None
        )
        self.assertEqual(data_visible, 0)

    def test_matching_query_shows_items(self):
        dlg = self._make_dlg()
        dlg._filter.setText("h")   # "Hash" vb. eşleşmeli
        dlg._apply_filter()
        visible = sum(
            1 for i in range(dlg._list.count())
            if not dlg._list.item(i).isHidden()
        )
        self.assertGreater(visible, 0)

if __name__ == "__main__":
    unittest.main()
