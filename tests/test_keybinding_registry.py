"""Sprint 3 / A7 — KeybindingRegistry + DropZone testleri.

KeybindingRegistry kapsam:
  - register: kayıt oluşturur.
  - sequence_for: atanmış kısayol döner.
  - default_for: varsayılan döner.
  - label_for: etiket döner.
  - assign: çakışma yoksa atar, True döner.
  - assign: çakışma varsa atamaz, False döner.
  - force_assign: her zaman atar.
  - reset: varsayılana döner.
  - reset_all: tümü varsayılana döner.
  - conflict_for: aynı kısayol atanmışsa id döner.
  - conflict_for: exclude_id ile kendi kısayolu çakışma sayılmaz.
  - conflict_for: boş sequence → None.
  - conflict_for: normalizasyon (Ctrl+1 == ctrl+1).
  - changed sinyal atamada tetiklenir.
  - all_bindings: doğru dict.
  - ids: kayıtlı id listesi.
  - instance singleton.

DropZone kapsam:
  - accept_dirs=False, accept_files=True varsayılan.
  - _path_accepted: dosya + filtreli.
  - _path_accepted: dizin kabul/ret.
  - clicked sinyali mousePressEvent'te.
  - apply_theme crash yok.
  - set_active(False) → disabled.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock

class TestKeybindingRegistryCore(unittest.TestCase):
    def _make(self):
        from utils.keybinding_registry import KeybindingRegistry
        reg = KeybindingRegistry()   # yeni örnek (singleton değil)
        reg.register("nav_home", "Ctrl+1", label="Ana Sayfa")
        reg.register("nav_hash", "Ctrl+2", label="Hash")
        return reg

    def test_register_sequence_for(self):
        reg = self._make()
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+1")

    def test_default_for(self):
        reg = self._make()
        self.assertEqual(reg.default_for("nav_home"), "Ctrl+1")

    def test_label_for(self):
        reg = self._make()
        self.assertEqual(reg.label_for("nav_home"), "Ana Sayfa")

    def test_sequence_for_unknown(self):
        reg = self._make()
        self.assertEqual(reg.sequence_for("nonexistent"), "")

    def test_assign_no_conflict(self):
        reg = self._make()
        result = reg.assign("nav_home", "Ctrl+Home")
        self.assertTrue(result)
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+Home")

    def test_assign_conflict_fails(self):
        reg = self._make()
        result = reg.assign("nav_home", "Ctrl+2")   # nav_hash bunu kullanıyor
        self.assertFalse(result)
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+1")  # değişmedi

    def test_force_assign_overrides(self):
        reg = self._make()
        reg.force_assign("nav_home", "Ctrl+2")   # çakışma yok kontrolü
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+2")

    def test_reset_restores_default(self):
        reg = self._make()
        reg.assign("nav_home", "Ctrl+Home")
        reg.reset("nav_home")
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+1")

    def test_reset_all_restores_all(self):
        reg = self._make()
        reg.assign("nav_home", "Ctrl+Home")
        reg.assign("nav_hash", "Ctrl+End")
        reg.reset_all()
        self.assertEqual(reg.sequence_for("nav_home"), "Ctrl+1")
        self.assertEqual(reg.sequence_for("nav_hash"), "Ctrl+2")

    def test_conflict_for_found(self):
        reg = self._make()
        conflict = reg.conflict_for("Ctrl+2")
        self.assertEqual(conflict, "nav_hash")

    def test_conflict_for_none(self):
        reg = self._make()
        conflict = reg.conflict_for("Ctrl+9")
        self.assertIsNone(conflict)

    def test_conflict_for_exclude_id(self):
        reg = self._make()
        conflict = reg.conflict_for("Ctrl+1", exclude_id="nav_home")
        self.assertIsNone(conflict)

    def test_conflict_for_empty_sequence(self):
        reg = self._make()
        self.assertIsNone(reg.conflict_for(""))

    def test_conflict_case_insensitive(self):
        reg = self._make()
        conflict = reg.conflict_for("ctrl+2")
        self.assertEqual(conflict, "nav_hash")

    def test_conflict_after_assign(self):
        reg = self._make()
        reg.assign("nav_home", "Ctrl+9")
        self.assertEqual(reg.conflict_for("Ctrl+9", exclude_id="nav_home"), None)
        self.assertEqual(reg.conflict_for("Ctrl+9"), "nav_home")

    def test_changed_signal_on_assign(self):
        from utils.keybinding_registry import KeybindingRegistry
        reg = KeybindingRegistry()
        reg.register("x", "Ctrl+X")
        received = []
        reg.changed.connect(lambda i, s: received.append((i, s)))
        reg.assign("x", "Ctrl+Z")
        self.assertIn(("x", "Ctrl+Z"), received)

    def test_changed_signal_on_reset(self):
        from utils.keybinding_registry import KeybindingRegistry
        reg = KeybindingRegistry()
        reg.register("x", "Ctrl+X")
        reg.assign("x", "Ctrl+Z")
        received = []
        reg.changed.connect(lambda i, s: received.append((i, s)))
        reg.reset("x")
        self.assertIn(("x", "Ctrl+X"), received)

    def test_all_bindings(self):
        reg = self._make()
        b = reg.all_bindings()
        self.assertIn("nav_home", b)
        seq, label, default = b["nav_home"]
        self.assertEqual(seq, "Ctrl+1")
        self.assertEqual(label, "Ana Sayfa")
        self.assertEqual(default, "Ctrl+1")

    def test_ids(self):
        reg = self._make()
        self.assertIn("nav_home", reg.ids())
        self.assertIn("nav_hash", reg.ids())

    def test_register_idempotent(self):
        reg = self._make()
        reg.register("nav_home", "DIFFERENT")   # ikinci kez kayıt
        self.assertEqual(reg.default_for("nav_home"), "Ctrl+1")  # değişmemeli

    def test_singleton_instance(self):
        from utils.keybinding_registry import KeybindingRegistry
        a = KeybindingRegistry.instance()
        b = KeybindingRegistry.instance()
        self.assertIs(a, b)

try:
    from PySide6.QtWidgets import QApplication
    import sys as _sys
    _app = QApplication.instance() or QApplication(_sys.argv[:1])
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

_skip = unittest.skipUnless(_QT_AVAILABLE, "PySide6 not available")

@_skip
class TestDropZone(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self._parent = QWidget()

    def tearDown(self):
        self._parent.deleteLater()

    def _make(self, **kw):
        from utils.drop_zone import DropZone
        return DropZone(parent=self._parent, **kw)

    def test_default_no_dirs(self):
        z = self._make()
        self.assertFalse(z._accept_dirs)
        self.assertTrue(z._accept_files)

    def test_path_accepted_file_no_filter(self):
        import tempfile, os
        z = self._make(accept_files=True)
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            name = f.name
        try:
            self.assertTrue(z._path_accepted(name))
        finally:
            os.unlink(name)

    def test_path_accepted_file_with_filter_match(self):
        import tempfile, os
        z = self._make(accept_files=True, file_filter="*.txt *.md")
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            name = f.name
        try:
            self.assertTrue(z._path_accepted(name))
        finally:
            os.unlink(name)

    def test_path_accepted_file_with_filter_no_match(self):
        import tempfile, os
        z = self._make(accept_files=True, file_filter="*.png *.jpg")
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            name = f.name
        try:
            self.assertFalse(z._path_accepted(name))
        finally:
            os.unlink(name)

    def test_path_accepted_dir_when_allowed(self):
        import tempfile
        z = self._make(accept_dirs=True, accept_files=False)
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(z._path_accepted(d))

    def test_path_accepted_dir_when_not_allowed(self):
        import tempfile
        z = self._make(accept_dirs=False)
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(z._path_accepted(d))

    def test_set_active_false(self):
        z = self._make()
        z.set_active(False)
        self.assertFalse(z._active)
        self.assertFalse(z.isEnabled())

    def test_set_active_true(self):
        z = self._make()
        z.set_active(False)
        z.set_active(True)
        self.assertTrue(z._active)

    def test_apply_theme_no_crash(self):
        z = self._make()
        z.apply_theme()

    def test_set_label(self):
        z = self._make(label="Drop here")
        z.set_label("New label")
        self.assertEqual(z._label.text(), "New label")

    def test_set_hint(self):
        z = self._make(hint="or click")
        z.set_hint("new hint")
        self.assertEqual(z._hint.text(), "new hint")

    def test_clicked_signal_mouse_press(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QPointF, QPoint
        z = self._make()
        received = []
        z.clicked.connect(lambda: received.append(True))
        ev = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(10, 10),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        z.mousePressEvent(ev)
        self.assertEqual(received, [True])

if __name__ == "__main__":
    unittest.main()
