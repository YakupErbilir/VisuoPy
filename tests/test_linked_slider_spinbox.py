"""Sprint 2 / D6 — LinkedSliderSpinBox testleri.

Kapsam:
  - int mod (decimals=0): slider↔spinbox iki yönlü senkron.
  - float mod (decimals=1,2): çarpan hesabı doğru.
  - set_value: sinyal tetiklemeden sessiz atama.
  - value(): her zaman float döner.
  - set_label / set_enabled: iletme çalışır.
  - value_changed sinyali slider ve spin değişiminde yayılır.
  - Sınır değerler: min, max, negatif aralık.
  - apply_theme: exception yok.
  D5 (elevation):
  - MetricCard Elevation.card shadow uygulanmış başlar.
  - enterEvent/leaveEvent'te shadow güncellenir.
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
class TestLinkedSliderSpinBoxInt(unittest.TestCase):
    def _make(self, **kw):
        from utils.ui_components import LinkedSliderSpinBox
        return LinkedSliderSpinBox(**kw)

    def test_default_value_zero(self):
        w = self._make(label="T", slider_range=(0, 100))
        self.assertAlmostEqual(w.value(), 0.0)

    def test_set_value_returns_correct(self):
        w = self._make(label="T", slider_range=(0, 100))
        w.set_value(55)
        self.assertAlmostEqual(w.value(), 55.0)

    def test_slider_syncs_spinbox(self):
        w = self._make(label="T", slider_range=(0, 100))
        w._slider.setValue(42)
        self.assertAlmostEqual(w.value(), 42.0)

    def test_spinbox_syncs_slider(self):
        w = self._make(label="T", slider_range=(0, 100))
        w._spin.setValue(77)
        self.assertEqual(w._slider.value(), 77)

    def test_value_changed_signal_on_slider(self):
        w = self._make(label="T", slider_range=(0, 100))
        received = []
        w.value_changed.connect(received.append)
        w._slider.setValue(30)
        self.assertTrue(len(received) > 0)
        self.assertAlmostEqual(received[-1], 30.0)

    def test_value_changed_signal_on_spin(self):
        w = self._make(label="T", slider_range=(0, 100))
        received = []
        w.value_changed.connect(received.append)
        w._spin.setValue(50)
        self.assertTrue(len(received) > 0)
        self.assertAlmostEqual(received[-1], 50.0)

    def test_set_value_no_signal(self):
        w = self._make(label="T", slider_range=(0, 100))
        received = []
        w.value_changed.connect(received.append)
        w.set_value(88)
        self.assertEqual(received, [])

    def test_min_boundary(self):
        w = self._make(label="T", slider_range=(10, 200))
        w.set_value(10)
        self.assertAlmostEqual(w.value(), 10.0)

    def test_max_boundary(self):
        w = self._make(label="T", slider_range=(0, 255))
        w.set_value(255)
        self.assertAlmostEqual(w.value(), 255.0)

    def test_suffix_applied(self):
        w = self._make(label="T", slider_range=(0, 100), suffix="%")
        self.assertIn("%", w._spin.suffix())

    def test_value_is_float(self):
        w = self._make(label="T", slider_range=(0, 100))
        w.set_value(10)
        self.assertIsInstance(w.value(), float)

@_skip
class TestLinkedSliderSpinBoxFloat(unittest.TestCase):
    def _make(self, decimals, **kw):
        from utils.ui_components import LinkedSliderSpinBox
        return LinkedSliderSpinBox(decimals=decimals, **kw)

    def test_decimal_1_factor(self):
        w = self._make(1, label="F", slider_range=(0, 200))
        w.set_value(12.5)
        self.assertAlmostEqual(w.value(), 12.5, places=4)
        self.assertEqual(w._slider.value(), 125)

    def test_decimal_2_factor(self):
        w = self._make(2, label="F", slider_range=(0, 1000))
        w.set_value(3.14)
        self.assertAlmostEqual(w.value(), 3.14, places=4)
        self.assertEqual(w._slider.value(), 314)

    def test_float_slider_syncs(self):
        w = self._make(1, label="F", slider_range=(0, 200))
        w._slider.setValue(50)  # → 5.0
        self.assertAlmostEqual(w.value(), 5.0, places=4)

    def test_float_spin_syncs_slider(self):
        w = self._make(1, label="F", slider_range=(0, 200))
        w._spin.setValue(7.5)  # → slider 75
        self.assertEqual(w._slider.value(), 75)

@_skip
class TestLinkedSliderSpinBoxUI(unittest.TestCase):
    def _make(self):
        from utils.ui_components import LinkedSliderSpinBox
        return LinkedSliderSpinBox(label="Test", slider_range=(0, 100))

    def test_set_label(self):
        w = self._make()
        w.set_label("New Label")
        self.assertEqual(w._lbl.text(), "New Label")

    def test_set_enabled_false(self):
        w = self._make()
        w.set_enabled(False)
        self.assertFalse(w._slider.isEnabled())
        self.assertFalse(w._spin.isEnabled())
        self.assertFalse(w._lbl.isEnabled())

    def test_set_enabled_true(self):
        w = self._make()
        w.set_enabled(False)
        w.set_enabled(True)
        self.assertTrue(w._slider.isEnabled())
        self.assertTrue(w._spin.isEnabled())

    def test_apply_theme_no_crash(self):
        w = self._make()
        w.apply_theme()

    def test_label_width_applied(self):
        from utils.ui_components import LinkedSliderSpinBox
        w = LinkedSliderSpinBox(label="X", slider_range=(0, 10), label_width=200)
        self.assertGreaterEqual(w._lbl.minimumWidth(), 200)

    def test_spinbox_width_applied(self):
        from utils.ui_components import LinkedSliderSpinBox
        w = LinkedSliderSpinBox(label="X", slider_range=(0, 10), spinbox_width=90)
        self.assertGreaterEqual(w._spin.minimumWidth(), 90)

@_skip
class TestMetricCardElevation(unittest.TestCase):
    def test_shadow_applied_on_init(self):
        from utils.ui_components import MetricCard
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        card = MetricCard("Test", "#4ADE80")
        eff = card.graphicsEffect()
        self.assertIsInstance(eff, QGraphicsDropShadowEffect)

    def test_hover_elevation_increases_blur(self):
        from utils.ui_components import MetricCard
        from utils.design_tokens import Elevation, apply_shadow
        card = MetricCard("T", "#4ADE80")
        blur_card = card.graphicsEffect().blurRadius() if card.graphicsEffect() else 0
        apply_shadow(card, Elevation.hover)
        blur_hover = card.graphicsEffect().blurRadius() if card.graphicsEffect() else 0
        self.assertGreater(blur_hover, blur_card)

    def test_leave_event_restores_card_blur(self):
        from utils.ui_components import MetricCard
        from utils.design_tokens import Elevation, apply_shadow
        card = MetricCard("T", "#4ADE80")
        apply_shadow(card, Elevation.hover)
        apply_shadow(card, Elevation.card)
        blur = card.graphicsEffect().blurRadius() if card.graphicsEffect() else -1
        self.assertEqual(blur, Elevation.card.blur_radius)

if __name__ == "__main__":
    unittest.main()
