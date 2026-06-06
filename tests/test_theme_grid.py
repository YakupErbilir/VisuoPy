"""Sprint 5 / B1+B2 — ThemeGrid ve THEMES_META testleri."""
from __future__ import annotations
import unittest

try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT = True
except Exception:
    _QT = False

_skip = unittest.skipUnless(_QT, "PySide6 not available")

@_skip
class TestThemesMeta(unittest.TestCase):
    def test_all_theme_ids_in_meta(self):
        from utils.ui_components import THEME_IDS, THEMES_META
        for tid in THEME_IDS:
            self.assertIn(tid, THEMES_META, f"{tid} THEMES_META'da yok")

    def test_meta_has_required_keys(self):
        from utils.ui_components import THEMES_META
        for tid, meta in THEMES_META.items():
            self.assertIn("label",    meta, f"{tid}: label eksik")
            self.assertIn("category", meta, f"{tid}: category eksik")
            self.assertIn("accent",   meta, f"{tid}: accent eksik")

    def test_categories_are_valid(self):
        from utils.ui_components import THEMES_META
        valid = {"standard", "experimental"}
        for tid, meta in THEMES_META.items():
            self.assertIn(meta["category"], valid, f"{tid}: geçersiz kategori")

    def test_accent_is_hex(self):
        from utils.ui_components import THEMES_META
        import re
        for tid, meta in THEMES_META.items():
            self.assertRegex(meta["accent"], r"^#[0-9A-Fa-f]{6}$", f"{tid}: accent hex değil")

    def test_standard_and_experimental_both_present(self):
        from utils.ui_components import THEMES_META
        cats = {m["category"] for m in THEMES_META.values()}
        self.assertIn("standard",     cats)
        self.assertIn("experimental", cats)

@_skip
class TestThemeGrid(unittest.TestCase):
    def _make(self, current="dark"):
        from utils.theme_grid import ThemeGrid
        return ThemeGrid(current_theme_id=current)

    def test_initial_current(self):
        g = self._make("dark")
        self.assertEqual(g.current_theme(), "dark")
        g.deleteLater()

    def test_set_current_changes(self):
        g = self._make("dark")
        g.set_current("ocean")
        self.assertEqual(g.current_theme(), "ocean")
        g.deleteLater()

    def test_set_current_invalid_ignored(self):
        g = self._make("dark")
        g.set_current("nonexistent_theme")
        self.assertEqual(g.current_theme(), "dark")
        g.deleteLater()

    def test_signal_emitted(self):
        g = self._make("dark")
        received = []
        g.theme_selected.connect(received.append)
        g._on_swatch_clicked("ocean")
        self.assertEqual(received, ["ocean"])
        g.deleteLater()

    def test_swatch_checked_on_set(self):
        g = self._make("dark")
        g.set_current("forest")
        self.assertTrue(g._swatches["forest"].isChecked())
        self.assertFalse(g._swatches["dark"].isChecked())
        g.deleteLater()

    def test_apply_theme_no_exception(self):
        g = self._make()
        try:
            g.apply_theme()
        except Exception as e:
            self.fail(f"apply_theme() hata: {e}")
        g.deleteLater()

    def test_all_theme_ids_have_swatches(self):
        from utils.ui_components import THEME_IDS
        g = self._make()
        for tid in THEME_IDS:
            self.assertIn(tid, g._swatches, f"{tid} swatch eksik")
        g.deleteLater()

@_skip
class TestPanelShellLog(unittest.TestCase):
    def test_show_log_false_default(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False)
        self.assertIsNone(p.panel_log)
        p.deleteLater()

    def test_show_log_true_creates_log(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False, show_log=True)
        self.assertIsNotNone(p.panel_log)
        p.deleteLater()

    def test_toggle_creates_log_lazily(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False)
        self.assertIsNone(p.panel_log)
        p.toggle_panel_log(True)
        self.assertIsNotNone(p.panel_log)
        self.assertFalse(p.panel_log.isHidden())
        p.deleteLater()

    def test_toggle_hides_log(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False, show_log=True)
        p.toggle_panel_log(False)
        self.assertFalse(p.panel_log.isVisible())
        p.deleteLater()

    def test_log_no_error_when_no_panel_log(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False)
        try:
            p.log("test message", "info")
        except Exception as e:
            self.fail(f"log() hata: {e}")
        p.deleteLater()

    def test_log_appends_when_panel_log_exists(self):
        from utils.ui_components import PanelShell
        p = PanelShell(title="Test", scroll=False, show_log=True)
        p.log("hello", "ok")
        self.assertIn("hello", p.panel_log.toPlainText())
        p.deleteLater()

if __name__ == "__main__":
    unittest.main()
