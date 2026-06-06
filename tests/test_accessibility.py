"""Sprint 1 / C4 — utils.accessibility modülü testleri.

Kapsam:
  - apply_a11y: name/description/role ataması doğru çalışır.
  - apply_a11y_label_for: setBuddy çağrısı yapılır.
  - set_tab_order: widget çiftleri doğru sırayla bağlanır.
  - bulk_apply_a11y: dict formatları (str ve tuple) desteklenir.
  - audit_accessible_names: YERB_A11Y_AUDIT=0'da boş liste döner.
  - A11yRole: beklenen Qt int değerleri sabit kalır (regresyon).

Qt'siz (Qt mock) çalışan testler ile QApplication gerektiren testler
ayrıdır; QApplication yoksa widget testleri skip edilir.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch, call

# ─────────────────────────────────────────────────────────────────────────────
# Qt-bağımsız testler
# ─────────────────────────────────────────────────────────────────────────────

class TestA11yRoleConstants(unittest.TestCase):
    def test_button_value(self):
        from utils.accessibility import A11yRole
        self.assertEqual(A11yRole.BUTTON, 0x2B)

    def test_edit_box_value(self):
        from utils.accessibility import A11yRole
        self.assertEqual(A11yRole.EDIT_BOX, 0x2F)

    def test_combo_box_value(self):
        from utils.accessibility import A11yRole
        self.assertEqual(A11yRole.COMBO_BOX, 0x2E)

    def test_all_roles_are_positive_ints(self):
        from utils.accessibility import A11yRole
        for attr in vars(A11yRole):
            if attr.startswith("_"):
                continue
            val = getattr(A11yRole, attr)
            self.assertIsInstance(val, int)
            self.assertGreater(val, 0, f"A11yRole.{attr} should be > 0")

class TestApplyA11yMocked(unittest.TestCase):
    """apply_a11y, mock widget ile Qt kurulumu gerektirmeden test edilir."""

    def _make_widget(self):
        w = MagicMock()
        w.accessibleName.return_value = ""
        w.objectName.return_value = "test_widget"
        return w

    def test_name_is_set(self):
        from utils.accessibility import apply_a11y
        w = self._make_widget()
        apply_a11y(w, name="Başlat")
        w.setAccessibleName.assert_called_once_with("Başlat")

    def test_description_is_set(self):
        from utils.accessibility import apply_a11y
        w = self._make_widget()
        apply_a11y(w, name="Başlat", description="Analizi çalıştırır.")
        w.setAccessibleDescription.assert_called_once_with("Analizi çalıştırır.")

    def test_empty_description_not_called(self):
        from utils.accessibility import apply_a11y
        w = self._make_widget()
        apply_a11y(w, name="İptal")
        w.setAccessibleDescription.assert_not_called()

    def test_role_sets_property(self):
        from utils.accessibility import apply_a11y, A11yRole
        w = self._make_widget()
        apply_a11y(w, name="İptal", role=A11yRole.BUTTON)
        w.setProperty.assert_called_with("accessibleRole", A11yRole.BUTTON)

    def test_role_none_no_property(self):
        from utils.accessibility import apply_a11y
        w = self._make_widget()
        apply_a11y(w, name="İptal", role=None)
        w.setProperty.assert_not_called()

    def test_empty_name_not_called(self):
        from utils.accessibility import apply_a11y
        w = self._make_widget()
        apply_a11y(w, name="")
        w.setAccessibleName.assert_not_called()

class TestApplyA11yLabelFor(unittest.TestCase):
    def test_set_buddy_called(self):
        from utils.accessibility import apply_a11y_label_for
        label = MagicMock()
        target = MagicMock()
        apply_a11y_label_for(label, target)
        label.setBuddy.assert_called_once_with(target)

    def test_no_buddy_method_safe(self):
        from utils.accessibility import apply_a11y_label_for
        label = MagicMock(spec=[])  # setBuddy yok
        target = MagicMock()
        apply_a11y_label_for(label, target)  # exception yok

class TestBulkApplyA11y(unittest.TestCase):
    def _make_widget(self):
        w = MagicMock()
        w.objectName.return_value = ""
        return w

    def test_string_value(self):
        from utils.accessibility import bulk_apply_a11y
        w = self._make_widget()
        bulk_apply_a11y({w: "Başlat"})
        w.setAccessibleName.assert_called_once_with("Başlat")

    def test_tuple_name_desc(self):
        from utils.accessibility import bulk_apply_a11y
        w = self._make_widget()
        bulk_apply_a11y({w: ("Başlat", "Açıklama.")})
        w.setAccessibleName.assert_called_once_with("Başlat")
        w.setAccessibleDescription.assert_called_once_with("Açıklama.")

    def test_tuple_name_only(self):
        from utils.accessibility import bulk_apply_a11y
        w = self._make_widget()
        bulk_apply_a11y({w: ("Başlat",)})
        w.setAccessibleName.assert_called_once_with("Başlat")
        w.setAccessibleDescription.assert_not_called()

    def test_none_widget_skipped(self):
        from utils.accessibility import bulk_apply_a11y
        bulk_apply_a11y({None: "İsim"})  # exception yok

    def test_multiple_widgets(self):
        from utils.accessibility import bulk_apply_a11y
        w1 = self._make_widget()
        w2 = self._make_widget()
        bulk_apply_a11y({w1: "W1", w2: ("W2", "Açıklama")})
        w1.setAccessibleName.assert_called_once_with("W1")
        w2.setAccessibleName.assert_called_once_with("W2")

class TestAuditAccessibleNames(unittest.TestCase):
    def test_audit_disabled_returns_empty(self):
        """YERB_A11Y_AUDIT ortam değişkeni yoksa boş liste döner."""
        from utils.accessibility import audit_accessible_names
        env = os.environ.copy()
        env.pop("YERB_A11Y_AUDIT", None)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("YERB_A11Y_AUDIT", None)
            root = MagicMock()
            result = audit_accessible_names(root, panel_name="Test")
        self.assertEqual(result, [])

    def test_audit_enabled_scans_children(self):
        """YERB_A11Y_AUDIT=1 ile boş accessible name tespit edilir."""
        from utils.accessibility import audit_accessible_names

        child = MagicMock()
        child.__class__.__name__ = "QPushButton"
        child.accessibleName.return_value = ""
        child.objectName.return_value = "btn_start"

        root = MagicMock()
        root.findChildren.return_value = [child]

        with patch.dict(os.environ, {"YERB_A11Y_AUDIT": "1"}):
            result = audit_accessible_names(root, panel_name="TestPanel")

        self.assertTrue(
            any("btn_start" in r or "QPushButton" in r for r in result),
            f"Expected missing widget in result, got: {result}",
        )

    def test_audit_enabled_no_missing(self):
        """accessibleName dolu widget'lar listeye eklenmez."""
        from utils.accessibility import audit_accessible_names

        child = MagicMock()
        child.__class__.__name__ = "QPushButton"
        child.accessibleName.return_value = "Başlat"
        child.objectName.return_value = "btn_start"

        root = MagicMock()
        root.findChildren.return_value = [child]

        with patch.dict(os.environ, {"YERB_A11Y_AUDIT": "1"}):
            result = audit_accessible_names(root, panel_name="TestPanel")

        self.assertEqual(result, [])

class TestSetTabOrderMocked(unittest.TestCase):
    def test_calls_setTabOrder_for_pairs(self):
        from utils.accessibility import set_tab_order

        w1, w2, w3 = MagicMock(), MagicMock(), MagicMock()

        with patch("utils.accessibility.QWidget" if False else "PySide6.QtWidgets.QWidget") as _:
            pass

        import PySide6.QtWidgets as _qw
        with patch.object(_qw.QWidget, "setTabOrder") as mock_sto:
            set_tab_order(None, [w1, w2, w3])
            self.assertEqual(mock_sto.call_count, 2)
            mock_sto.assert_any_call(w1, w2)
            mock_sto.assert_any_call(w2, w3)

    def test_none_widgets_filtered(self):
        """None içeren liste güvenle işlenir."""
        from utils.accessibility import set_tab_order
        import PySide6.QtWidgets as _qw
        w1, w3 = MagicMock(), MagicMock()
        with patch.object(_qw.QWidget, "setTabOrder") as mock_sto:
            set_tab_order(None, [w1, None, w3])
            mock_sto.assert_called_once_with(w1, w3)

    def test_single_widget_no_call(self):
        """Tek widget için setTabOrder çağrılmaz."""
        from utils.accessibility import set_tab_order
        import PySide6.QtWidgets as _qw
        w1 = MagicMock()
        with patch.object(_qw.QWidget, "setTabOrder") as mock_sto:
            set_tab_order(None, [w1])
            mock_sto.assert_not_called()

    def test_empty_list_safe(self):
        from utils.accessibility import set_tab_order
        set_tab_order(None, [])  # exception yok

if __name__ == "__main__":
    unittest.main()
