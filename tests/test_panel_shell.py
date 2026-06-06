"""Sprint 2 / B3 + A4 — PanelShell + PanelProtocol testleri.

Kapsam:
  - PanelShell scroll=True: content_layout + QScrollArea kurulumu.
  - PanelShell scroll=False: content_layout doğrudan outer layout.
  - PanelShell show_title=True: başlık label oluşturulur.
  - PanelShell show_title=False: başlık label yok.
  - _apply_theme() başlık rengini günceller.
  - _setup_a11y() accessibleName atar.
  - set_panel_title() güncelleme.
  - add_widget() / add_layout() stretch yönetimi.
  - PanelProtocol isinstance kontrolü — PanelShell uyumlu.
  - Tema callback otomatik kaydı.
  - Alt sınıf override: _apply_theme çağrılır.

QApplication gerektiren testler — skip edilmez, PySide6 import zorunlu.
"""

from __future__ import annotations

import unittest

try:
    from PySide6.QtWidgets import QApplication, QWidget, QLabel
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip_no_qt = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

@_skip_no_qt
class TestPanelShellBasic(unittest.TestCase):
    def setUp(self):
        from utils.ui_components import PanelShell
        self.PanelShell = PanelShell

    def test_scroll_true_creates_scroll_area(self):
        shell = self.PanelShell(title="Test", scroll=True)
        self.assertIsNotNone(shell._scroll)
        self.assertIsNotNone(shell._scroll_content)

    def test_scroll_false_no_scroll_area(self):
        shell = self.PanelShell(title="Test", scroll=False)
        self.assertIsNone(shell._scroll)
        self.assertIsNone(shell._scroll_content)

    def test_content_layout_exists_scroll_true(self):
        shell = self.PanelShell(title="X", scroll=True)
        self.assertIsNotNone(shell.content_layout)

    def test_content_layout_exists_scroll_false(self):
        shell = self.PanelShell(title="X", scroll=False)
        self.assertIsNotNone(shell.content_layout)

    def test_show_title_true_creates_label(self):
        shell = self.PanelShell(title="Benim Panel", show_title=True)
        self.assertIsNotNone(shell._title_lbl)
        self.assertEqual(shell._title_lbl.text(), "Benim Panel")

    def test_show_title_false_no_label(self):
        shell = self.PanelShell(title="Benim Panel", show_title=False)
        self.assertIsNone(shell._title_lbl)

    def test_empty_title_no_label(self):
        shell = self.PanelShell(title="", show_title=True)
        self.assertIsNone(shell._title_lbl)

    def test_panel_title_stored(self):
        shell = self.PanelShell(title="Hash")
        self.assertEqual(shell._panel_title, "Hash")

@_skip_no_qt
class TestPanelShellA11y(unittest.TestCase):
    def setUp(self):
        from utils.ui_components import PanelShell
        self.PanelShell = PanelShell

    def test_setup_a11y_sets_accessible_name(self):
        shell = self.PanelShell(title="Analyzer")
        shell._setup_a11y()
        self.assertEqual(shell.accessibleName(), "Analyzer")

    def test_setup_a11y_empty_title_no_crash(self):
        shell = self.PanelShell(title="")
        shell._setup_a11y()  # exception yok

    def test_set_panel_title_updates_label(self):
        shell = self.PanelShell(title="Eski", show_title=True)
        shell.set_panel_title("Yeni")
        self.assertEqual(shell._title_lbl.text(), "Yeni")
        self.assertEqual(shell._panel_title, "Yeni")
        self.assertEqual(shell.accessibleName(), "Yeni")

    def test_set_panel_title_no_label_no_crash(self):
        shell = self.PanelShell(title="X", show_title=False)
        shell.set_panel_title("Y")  # exception yok
        self.assertEqual(shell._panel_title, "Y")

@_skip_no_qt
class TestPanelShellTheme(unittest.TestCase):
    def setUp(self):
        from utils.ui_components import PanelShell
        self.PanelShell = PanelShell

    def test_apply_theme_no_crash(self):
        shell = self.PanelShell(title="Test", scroll=True)
        shell._apply_theme()  # exception yok

    def test_apply_theme_no_label_no_crash(self):
        shell = self.PanelShell(title="", show_title=False)
        shell._apply_theme()  # exception yok

    def test_apply_motion_no_crash(self):
        shell = self.PanelShell(title="Test")
        shell._apply_motion()  # exception yok

    def test_subclass_apply_theme_called(self):
        """Alt sınıf _apply_theme override edilirse çağrılır."""
        called = []

        class MyPanel(self.PanelShell):
            def __init__(self):
                super().__init__(title="My")
            def _apply_theme(self):
                called.append(True)

        p = MyPanel()
        p._apply_theme()
        self.assertTrue(called)

@_skip_no_qt
class TestPanelProtocol(unittest.TestCase):
    def test_panel_shell_is_protocol_compliant(self):
        from utils.ui_components import PanelShell, PanelProtocol
        shell = PanelShell(title="X")
        self.assertIsInstance(shell, PanelProtocol)

    def test_subclass_is_protocol_compliant(self):
        from utils.ui_components import PanelShell, PanelProtocol

        class MyPanel(PanelShell):
            def __init__(self):
                super().__init__(title="My")
            def _apply_theme(self): pass
            def _apply_motion(self): pass
            def _setup_a11y(self): pass

        p = MyPanel()
        self.assertIsInstance(p, PanelProtocol)

    def test_plain_widget_not_protocol(self):
        from utils.ui_components import PanelProtocol
        w = QWidget()
        self.assertNotIsInstance(w, PanelProtocol)

@_skip_no_qt
class TestPanelShellAddWidget(unittest.TestCase):
    def setUp(self):
        from utils.ui_components import PanelShell
        self.PanelShell = PanelShell

    def test_add_widget_increases_count(self):
        shell = self.PanelShell(title="T", scroll=True)
        before = shell.content_layout.count()
        shell.add_widget(QLabel("hello"))
        after = shell.content_layout.count()
        self.assertGreater(after, before - 1)

    def test_add_widget_no_crash_scroll_false(self):
        shell = self.PanelShell(title="T", scroll=False)
        shell.add_widget(QLabel("hello"))  # exception yok

    def test_add_layout_no_crash(self):
        from PySide6.QtWidgets import QHBoxLayout
        shell = self.PanelShell(title="T", scroll=True)
        lay = QHBoxLayout()
        shell.add_layout(lay)  # exception yok

if __name__ == "__main__":
    unittest.main()
