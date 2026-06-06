"""Sprint 4 / C8 — FirstRunWizard testleri.

Kapsam:
  - is_first_run_done: başlangıçta False döner.
  - mark_first_run_done: flag'i True yapar.
  - maybe_show_first_run_wizard: done ise dialog oluşturmaz.
  - FirstRunWizard: step navigasyonu (next/back).
  - FirstRunWizard: profil adı boşken ileri gidilmez.
  - FirstRunWizard: skip → reject + flag kaydeder.
  - FirstRunWizard: finish → accept + flag kaydeder.
  - FirstRunWizard: tema seçimi settings'e yazar.
  - FirstRunWizard: klasör seçimi _finish'te alınır.
  - Wizard adım sayısı = 3.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch, MagicMock

# ── Qt kontrolü ───────────────────────────────────────────────────────────────
try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

# ── Flag testleri (Qt gerektirmez) ────────────────────────────────────────────

class TestFirstRunFlags(unittest.TestCase):
    def _fresh_settings(self):
        """Her test için temiz settings döndür (first_run_done yok)."""
        return {}

    def test_is_done_false_when_key_missing(self):
        with patch("utils.first_run_wizard.get_settings", return_value={}):
            from utils.first_run_wizard import is_first_run_done
            self.assertFalse(is_first_run_done())

    def test_is_done_true_when_key_set(self):
        with patch("utils.first_run_wizard.get_settings",
                   return_value={"first_run_done": True}):
            from utils.first_run_wizard import is_first_run_done
            self.assertTrue(is_first_run_done())

    def test_mark_done_saves_flag(self):
        settings_store = {}
        with patch("utils.first_run_wizard.get_settings",
                   return_value=settings_store), \
             patch("utils.first_run_wizard.save_settings") as mock_save:
            from utils.first_run_wizard import mark_first_run_done
            mark_first_run_done()
            mock_save.assert_called_once()
            saved = mock_save.call_args[0][0]
            self.assertTrue(saved.get("first_run_done"))

    def test_maybe_show_skips_when_done(self):
        with patch("utils.first_run_wizard.is_first_run_done", return_value=True), \
             patch("utils.first_run_wizard.FirstRunWizard") as MockWizard:
            from utils.first_run_wizard import maybe_show_first_run_wizard
            maybe_show_first_run_wizard(parent=None)
            MockWizard.assert_not_called()

# ── Wizard widget testleri ─────────────────────────────────────────────────────

@_skip
class TestFirstRunWizardUI(unittest.TestCase):
    def _make_wizard(self):
        with patch("utils.first_run_wizard.get_settings", return_value={}), \
             patch("utils.first_run_wizard.apply_appearance_from_settings"):
            from utils.first_run_wizard import FirstRunWizard
            return FirstRunWizard(parent=None)

    def test_initial_step_is_zero(self):
        wiz = self._make_wizard()
        self.assertEqual(wiz._current_step, 0)
        wiz.deleteLater()

    def test_total_steps_is_three(self):
        from utils.first_run_wizard import FirstRunWizard
        self.assertEqual(FirstRunWizard._TOTAL_STEPS, 3)

    def test_next_advances_step(self):
        wiz = self._make_wizard()
        wiz._on_next()
        self.assertEqual(wiz._current_step, 1)
        wiz.deleteLater()

    def test_back_decrements_step(self):
        wiz = self._make_wizard()
        wiz._goto(1)
        wiz._on_back()
        self.assertEqual(wiz._current_step, 0)
        wiz.deleteLater()

    def test_back_invisible_on_step0(self):
        wiz = self._make_wizard()
        self.assertFalse(wiz._back_btn.isVisible())
        wiz.deleteLater()

    def test_back_visible_on_step1(self):
        wiz = self._make_wizard()
        wiz._goto(1)
        self.assertFalse(wiz._back_btn.isHidden())
        wiz.deleteLater()

    def test_next_blocked_on_empty_profile_name(self):
        wiz = self._make_wizard()
        wiz._goto(1)
        wiz._name_edit.setText("")
        wiz._on_next()
        self.assertEqual(wiz._current_step, 1)  # ilerlememeli
        wiz.deleteLater()

    def test_next_allowed_with_profile_name(self):
        wiz = self._make_wizard()
        wiz._goto(1)
        wiz._name_edit.setText("Araştırmacı")
        wiz._on_next()
        self.assertEqual(wiz._current_step, 2)
        wiz.deleteLater()

    def test_finish_btn_text_on_last_step(self):
        from utils.first_run_wizard import FirstRunWizard
        wiz = self._make_wizard()
        wiz._goto(FirstRunWizard._TOTAL_STEPS - 1)
        from utils.translations import tr
        self.assertEqual(wiz._next_btn.text(), tr("wizard_finish"))
        wiz.deleteLater()

    def test_skip_marks_done_and_rejects(self):
        wiz = self._make_wizard()
        with patch("utils.first_run_wizard.mark_first_run_done") as mock_done, \
             patch.object(wiz, "reject") as mock_reject:
            wiz._on_skip()
            mock_done.assert_called_once()
            mock_reject.assert_called_once()
        wiz.deleteLater()

    def test_theme_selection_updates_state(self):
        wiz = self._make_wizard()
        with patch("utils.first_run_wizard.get_settings", return_value={}), \
             patch("utils.first_run_wizard.save_settings"), \
             patch("utils.first_run_wizard.apply_appearance_from_settings"):
            wiz._select_theme("light")
            self.assertEqual(wiz._selected_theme, "light")
        wiz.deleteLater()

    def test_color_selection_updates_state(self):
        wiz = self._make_wizard()
        wiz._select_color("#4ADE80")
        self.assertEqual(wiz._profile_color, "#4ADE80")
        wiz.deleteLater()

    def test_folder_edit_text_captured_on_finish(self):
        wiz = self._make_wizard()
        wiz._goto(2)
        wiz._folder_edit.setText("/tmp/images")
        with patch("utils.first_run_wizard.mark_first_run_done"), \
             patch("utils.first_run_wizard.get_settings", return_value={}), \
             patch("utils.first_run_wizard.save_settings"), \
             patch("utils.first_run_wizard.apply_appearance_from_settings"), \
             patch("utils.first_run_wizard.get_users", return_value={}), \
             patch("utils.first_run_wizard.create_user"), \
             patch("utils.first_run_wizard.set_active_user"), \
             patch.object(wiz, "accept"):
            wiz._profile_name = "Test"
            wiz._finish()
        self.assertEqual(wiz._folder_path, "/tmp/images")
        wiz.deleteLater()

if __name__ == "__main__":
    unittest.main()
