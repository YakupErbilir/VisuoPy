"""Sprint 1 / C1 — `utils.design_tokens` token modülü testleri.

Amac:
    - Token degerleri sabit kalsin (regression koruma).
    - WCAG kontrast helper'lari resmi referans degerlerine uyum saglasin.
    - `apply_shadow` ve `apply_focus_ring` Qt baglantisini bozmadan calissin.
    - `tokens_summary()` butun gruplari dondursun.

Qt'siz testler her zaman calisir; widget yardimcilari (`apply_shadow`)
QApplication varsa cagrilir, yoksa skip.
"""

from __future__ import annotations

import math

import pytest

from utils.design_tokens import (
    Elevation,
    HitTarget,
    Motion,
    Radius,
    Spacing,
    Type,
    ZIndex,
    apply_focus_ring,
    apply_shadow,
    contrast_ratio,
    passes_aa,
    passes_aaa,
    relative_luminance,
    tokens_summary,
)

# ─────────────────────────────────────────────────────────────────────────────
# Spacing scale
# ─────────────────────────────────────────────────────────────────────────────

class TestSpacing:
    def test_8pt_grid_progression(self):
        # md/lg/xl/xxl 4'lu kati olmali (8-point grid + 4-point fine)
        assert Spacing.md % 4 == 0
        assert Spacing.lg % 4 == 0
        assert Spacing.xl % 4 == 0
        assert Spacing.xxl % 4 == 0
        assert Spacing.xxxl % 4 == 0

    def test_monotonic_ordering(self):
        scale = [
            Spacing.none, Spacing.xxs, Spacing.xs, Spacing.sm,
            Spacing.md, Spacing.lg, Spacing.xl, Spacing.xxl,
            Spacing.xxxl, Spacing.huge,
        ]
        assert scale == sorted(scale), "Spacing skalasi monoton artmali"

    def test_margin_tuples_are_4_long(self):
        for name in ("zero", "inline_h", "card", "gutter_sm", "gutter_md", "gutter_lg", "panel_root"):
            tup = getattr(Spacing, name)
            assert isinstance(tup, tuple) and len(tup) == 4, (
                f"Spacing.{name} setContentsMargins ile uyumsuz: {tup!r}"
            )
            assert all(isinstance(v, int) and v >= 0 for v in tup)

# ─────────────────────────────────────────────────────────────────────────────
# Radius scale
# ─────────────────────────────────────────────────────────────────────────────

def test_radius_scale_monotonic():
    seq = [Radius.none, Radius.xs, Radius.sm, Radius.md, Radius.lg, Radius.xl]
    assert seq == sorted(seq)
    assert Radius.full > Radius.xl  # pill / dairesel sınırsız büyük olmalı

# ─────────────────────────────────────────────────────────────────────────────
# Typography
# ─────────────────────────────────────────────────────────────────────────────

def test_type_scale_monotonic():
    seq = [Type.micro, Type.caption, Type.small, Type.body, Type.body_lg,
           Type.subtitle, Type.title, Type.title_lg, Type.display, Type.display_lg]
    assert seq == sorted(seq)

def test_type_weights_in_valid_range():
    for w in (Type.weight_regular, Type.weight_medium, Type.weight_semibold, Type.weight_bold):
        assert 100 <= w <= 900
    assert Type.weight_regular < Type.weight_medium < Type.weight_semibold < Type.weight_bold

# ─────────────────────────────────────────────────────────────────────────────
# Motion
# ─────────────────────────────────────────────────────────────────────────────

class TestMotion:
    def test_motion_durations_sane(self):
        assert Motion.instant == 0
        assert 0 < Motion.fast < Motion.default < Motion.slow < Motion.emphatic
        # Doherty Threshold (100ms) altinda fast olmali
        assert Motion.fast <= 200

    def test_duration_for_respects_animations_off(self):
        assert Motion.duration_for(Motion.default, "normal", animations_enabled=False) == 0

    def test_duration_for_reduced_profile(self):
        # OS reduced motion -> 0 ms
        assert Motion.duration_for(Motion.default, "reduced") == 0

    def test_duration_for_normal_profile_returns_base(self):
        assert Motion.duration_for(Motion.default, "normal") == Motion.default

    def test_duration_for_slow_profile_scales_up(self):
        d_normal = Motion.duration_for(Motion.default, "normal")
        d_slow = Motion.duration_for(Motion.default, "slow")
        assert d_slow > d_normal

    def test_to_qt_easing_returns_valid_curve(self):
        pytest.importorskip("PySide6.QtCore")
        from PySide6.QtCore import QEasingCurve

        assert Motion.to_qt_easing(Motion.ease_out) == QEasingCurve.Type.OutCubic
        assert Motion.to_qt_easing(Motion.standard) == QEasingCurve.Type.InOutCubic
        # Bilinmeyen ID -> guvenli fallback (OutCubic)
        assert Motion.to_qt_easing("not-a-real-curve") == QEasingCurve.Type.OutCubic

# ─────────────────────────────────────────────────────────────────────────────
# Elevation
# ─────────────────────────────────────────────────────────────────────────────

def test_elevation_levels_increase():
    levels = [Elevation.flat, Elevation.card, Elevation.hover, Elevation.popup,
              Elevation.dialog, Elevation.modal]
    blurs = [lv.blur_radius for lv in levels]
    alphas = [lv.alpha for lv in levels]
    assert blurs == sorted(blurs), "Elevation blur monoton artmali"
    assert alphas == sorted(alphas), "Elevation alpha monoton artmali"

def test_elevation_flat_is_invisible():
    assert Elevation.flat.alpha == 0
    assert Elevation.flat.blur_radius == 0

# ─────────────────────────────────────────────────────────────────────────────
# Z-Index & HitTarget
# ─────────────────────────────────────────────────────────────────────────────

def test_z_index_layers_increase():
    layers = [ZIndex.base, ZIndex.nav_rail, ZIndex.panel, ZIndex.sticky_header,
              ZIndex.dropdown, ZIndex.tooltip, ZIndex.toast,
              ZIndex.command_palette, ZIndex.dialog, ZIndex.splash]
    assert layers == sorted(layers)

def test_hit_target_meets_apple_hig():
    # Apple HIG minimum 44pt; YERB komfortlu hit area buna uymali.
    assert HitTarget.comfortable >= 44
    # WCAG 2.2 §2.5.8 AA hard floor 24px.
    assert HitTarget.minimum >= 24

# ─────────────────────────────────────────────────────────────────────────────
# WCAG 2.2 contrast helpers
# ─────────────────────────────────────────────────────────────────────────────

class TestContrast:
    def test_relative_luminance_extremes(self):
        # WCAG referans: siyah = 0.0, beyaz = 1.0
        assert relative_luminance("#000000") == pytest.approx(0.0, abs=1e-6)
        assert relative_luminance("#FFFFFF") == pytest.approx(1.0, abs=1e-6)

    def test_contrast_extremes(self):
        # Maksimum kontrast oranı 21:1
        assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0, abs=0.01)
        assert contrast_ratio("#FFFFFF", "#000000") == pytest.approx(21.0, abs=0.01)
        # Aynı renk -> 1:1
        assert contrast_ratio("#7F7F7F", "#7F7F7F") == pytest.approx(1.0, abs=1e-6)

    def test_short_hex_format(self):
        # `#FFF` ve `#FFFFFF` aynı sonucu vermeli
        assert relative_luminance("#FFF") == pytest.approx(relative_luminance("#FFFFFF"))

    def test_invalid_hex_raises(self):
        with pytest.raises(ValueError):
            relative_luminance("#GGGGGG")
        with pytest.raises(ValueError):
            relative_luminance("12345")  # 5 hane gecersiz

    def test_palette_dark_text_primary_passes_aaa(self):
        # PALETTE_DARK gercek degerleriyle regression test
        assert passes_aaa("#F1F5F9", "#08080F"), "DARK text_primary AAA gecmeli"

    def test_palette_dark_text_dim_fails_aa(self):
        # Plan'daki bulgunun regression koruması: text_dim AA'yi gecmemeli.
        assert not passes_aa("#475569", "#08080F"), (
            "DARK text_dim renk degisirse bu test guncellenmeli"
        )

    def test_passes_aa_uses_45_for_normal_text(self):
        # Tam 4.5:1 -> AA pass
        # Approx renkler: WCAG resmi sample (#777 on white ~ 4.48:1; sınır)
        assert passes_aa("#FFFFFF", "#000000")
        assert not passes_aa("#777777", "#FFFFFF")  # 4.48 < 4.5

# ─────────────────────────────────────────────────────────────────────────────
# tokens_summary introspection
# ─────────────────────────────────────────────────────────────────────────────

def test_tokens_summary_has_all_groups():
    summary = tokens_summary()
    expected_groups = {"spacing", "radius", "type", "motion", "elevation", "z_index", "hit_target"}
    assert expected_groups.issubset(summary.keys())
    # Spacing.md degeri reachable mi?
    assert summary["spacing"]["md"] == Spacing.md
    # Elevation.card seviyesi blur degerinde mi?
    assert summary["elevation"]["card"]["blur"] == Elevation.card.blur_radius

# ─────────────────────────────────────────────────────────────────────────────
# Widget yardımcıları (Qt gerektirir)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    return app

def test_apply_shadow_attaches_effect(qapp):
    from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

    w = QWidget()
    apply_shadow(w, Elevation.card)
    assert isinstance(w.graphicsEffect(), QGraphicsDropShadowEffect)
    eff = w.graphicsEffect()
    assert eff.blurRadius() == Elevation.card.blur_radius

def test_apply_shadow_flat_clears_effect(qapp):
    from PySide6.QtWidgets import QWidget

    w = QWidget()
    apply_shadow(w, Elevation.card)
    assert w.graphicsEffect() is not None
    apply_shadow(w, Elevation.flat)
    assert w.graphicsEffect() is None

def test_apply_shadow_replaces_previous(qapp):
    """A2 fix garantisi: aynı widget'a iki kez uygulamak shadow biriktirmez."""
    from PySide6.QtWidgets import QWidget

    w = QWidget()
    apply_shadow(w, Elevation.card)
    eff1 = w.graphicsEffect()
    apply_shadow(w, Elevation.hover)
    eff2 = w.graphicsEffect()
    assert eff1 is not eff2
    assert eff2.blurRadius() == Elevation.hover.blur_radius

def test_apply_focus_ring_appends_to_stylesheet(qapp):
    from PySide6.QtWidgets import QPushButton

    btn = QPushButton("test")
    btn.setStyleSheet("QPushButton { background: red; }")
    apply_focus_ring(btn, "#3B82F6", width=2, radius=Radius.sm)
    qss = btn.styleSheet()
    assert "QPushButton { background: red; }" in qss
    assert ":focus" in qss
    assert "#3B82F6" in qss
