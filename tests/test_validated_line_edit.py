"""Sprint 3 / C9 — ValidatedLineEdit testleri.

Kapsam:
  - Başlangıç durumu nötr ("").
  - validator=None → noop (boş metin nötr, dolu metin "ok").
  - _run_validate: durum doğru hesaplanır.
  - validation_changed sinyali tetiklenir.
  - committed sinyali yalnızca "ok" durumunda.
  - set_validator: yeni validator hemen uygulanır.
  - set_hint: dışarıdan durum ayarlanır.
  - force_validate: debounce atlanır.
  - state property: güncel durumu döndürür.
  - text() / setText() delegeler.
  - apply_theme crash yok.
  - debounce_ms=0 → anında tetiklenir.
  - bilinmeyen state → "" normalleştirilir.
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
class TestValidatedLineEditBasic(unittest.TestCase):
    def _make(self, **kw):
        from utils.validated_line_edit import ValidatedLineEdit
        return ValidatedLineEdit(**kw)

    def test_initial_state_neutral(self):
        w = self._make()
        self.assertEqual(w.state, "")

    def test_text_empty_on_init(self):
        w = self._make()
        self.assertEqual(w.text(), "")

    def test_set_text_get_text(self):
        w = self._make()
        w.setText("hello")
        self.assertEqual(w.text(), "hello")

    def test_placeholder_passed(self):
        w = self._make(placeholder="Type here")
        self.assertEqual(w._edit.placeholderText(), "Type here")

    def test_apply_theme_no_crash(self):
        w = self._make()
        w._apply_theme()

@_skip
class TestValidatedLineEditValidation(unittest.TestCase):
    def _make_ok_error(self):
        from utils.validated_line_edit import ValidatedLineEdit
        def val(t):
            if t.isdigit() and int(t) > 0:
                return ("ok", "")
            return ("error", "Pozitif sayı girin")
        return ValidatedLineEdit(validator=val, debounce_ms=0)

    def test_force_validate_ok(self):
        w = self._make_ok_error()
        w.setText("42")
        w.force_validate()
        self.assertEqual(w.state, "ok")

    def test_force_validate_error(self):
        w = self._make_ok_error()
        w.setText("abc")
        w.force_validate()
        self.assertEqual(w.state, "error")

    def test_validation_changed_signal(self):
        w = self._make_ok_error()
        received = []
        w.validation_changed.connect(lambda s, m: received.append((s, m)))
        w.setText("5")
        w.force_validate()
        self.assertTrue(any(s == "ok" for s, m in received))

    def test_validation_changed_not_duplicate(self):
        w = self._make_ok_error()
        received = []
        w.validation_changed.connect(lambda s, m: received.append((s, m)))
        w.setText("5")
        w.force_validate()
        count_first = len(received)
        w.force_validate()   # aynı durum; sinyal tekrarlamamalı
        self.assertEqual(len(received), count_first)

    def test_unknown_state_normalized(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(validator=lambda t: ("INVALID_STATE", ""), debounce_ms=0)
        w.setText("x")
        w.force_validate()
        self.assertEqual(w.state, "")

@_skip
class TestValidatedLineEditCommit(unittest.TestCase):
    def _make(self, val_fn):
        from utils.validated_line_edit import ValidatedLineEdit
        return ValidatedLineEdit(validator=val_fn, debounce_ms=0)

    def test_return_pressed_ok_emits_committed(self):
        w = self._make(lambda t: ("ok", ""))
        committed = []
        w.committed.connect(committed.append)
        w.setText("hi")
        w._on_return_pressed()
        self.assertEqual(committed, ["hi"])

    def test_return_pressed_error_no_commit(self):
        w = self._make(lambda t: ("error", "bad"))
        committed = []
        w.committed.connect(committed.append)
        w.setText("hi")
        w._on_return_pressed()
        self.assertEqual(committed, [])

    def test_editing_finished_ok_emits(self):
        w = self._make(lambda t: ("ok", ""))
        committed = []
        w.committed.connect(committed.append)
        w.setText("x")
        w._on_editing_finished()
        self.assertEqual(committed, ["x"])

@_skip
class TestValidatedLineEditAPI(unittest.TestCase):
    def test_set_validator_reruns(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(debounce_ms=0)
        w.setText("5")
        w.set_validator(lambda t: ("warn", "dikkat"))
        self.assertEqual(w.state, "warn")

    def test_set_hint(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(debounce_ms=0)
        w.set_hint("Kaydedildi", "ok")
        self.assertEqual(w.state, "ok")
        self.assertEqual(w._message, "Kaydedildi")

    def test_hint_label_shown_when_message(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(debounce_ms=0)
        w.set_hint("Hata!", "error")
        self.assertFalse(w._hint.isHidden())

    def test_hint_label_hidden_when_empty_message(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(debounce_ms=0)
        w.set_validator(lambda t: ("ok", ""))
        w.setText("x")
        w.force_validate()
        self.assertTrue(w._hint.isHidden())

    def test_warn_state(self):
        from utils.validated_line_edit import ValidatedLineEdit
        w = ValidatedLineEdit(
            validator=lambda t: ("warn", "dikkat") if t else ("", ""),
            debounce_ms=0,
        )
        w.setText("x")
        w.force_validate()
        self.assertEqual(w.state, "warn")

if __name__ == "__main__":
    unittest.main()
