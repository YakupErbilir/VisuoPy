"""
YERB Suite — Design Tokens (Sprint 1 / C1)

Tek kaynaklı tasarım sabitleri. `utils/ui_components.py` içindeki PALETTE ile
birlikte çalışır; PALETTE renk sözlüğüdür, bu modül **boyut / hiyerarşi /
zamanlama** sözlüğüdür.

Bilimsel temel:
    - W3C Design Tokens Community Group (DTCG) taksonomisi
    - Material Design 3 (m3.material.io) — type scale, elevation, motion
    - Apple HIG (2026) — touch / hit target ≥ 44pt eşdeğeri
    - WCAG 2.2 — kontrast oranı (Helper: ``contrast_ratio``, ``passes_aa``)
    - Cognitive Load Theory (Sweller, 1988) — 8'lik / 4'lik ölçek tutarlılığı
      bilişsel yükü düşürür.

Felsefe:
    1. **Dahil et, dayatma**: Mevcut `setContentsMargins(16, 8, 16, 8)` çağrılarını
       bozmaz. Yeni kod `Spacing.lg, Spacing.sm` kullanır; eski kod yavaş yavaş
       migrate edilir.
    2. **Sayısal sabitler değil, anlamlı isimler**: ``Type.body``,
       ``Motion.default``, ``Elevation.card`` — yan yana kıyaslanabilir.
    3. **Motion profile aware**: ``Motion.duration_for(token, profile)``
       `utils.motion_profile` ile entegre çalışır; OS reduced-motion respect.
    4. **Test edilebilir**: Tüm fonksiyonlar saf (Qt widget bağımlılığı yok).
       `apply_shadow`, `apply_a11y_focus_ring` gibi widget yardımcıları ayrı.
    5. **Tip güvenli**: `Final`, `Enum`, `dataclass(frozen=True)` ile yeniden
       atama engellenir.

Kullanım örneği:
    from utils.design_tokens import Spacing, Type, Motion, Radius, Elevation

    layout.setContentsMargins(*Spacing.gutter_md)        # (16, 12, 16, 12)
    label.setStyleSheet(f"font-size: {Type.body}px;")
    border_radius = Radius.md                             # 10
    fade_ms = Motion.duration_for(Motion.default, profile, anim_on)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final

# motion_profile entegrasyonu (Qt-bağımsız tutmak için lazy import)
from .motion_profile import motion_duration as _motion_duration_scale

__all__ = [
    "Spacing",
    "Radius",
    "Type",
    "Motion",
    "Elevation",
    "ZIndex",
    "HitTarget",
    "TokenScale",
    "contrast_ratio",
    "relative_luminance",
    "passes_aa",
    "passes_aaa",
    "apply_shadow",
    "apply_focus_ring",
    "tokens_summary",
]

# ─────────────────────────────────────────────────────────────────────────────
# 1. SPACING (8-point grid + 4-point fine adjustments)
# ─────────────────────────────────────────────────────────────────────────────

class Spacing:
    """
    8-point grid sistemi (Material 3, Apple HIG, Bootstrap, Tailwind ortak).
    Bilişsel ipucu: Spacing.md = "default rahat aralık".

    Skaler değerler:
        none = 0       → margin/padding yok
        xxs  = 2       → ikon-içi piksel ayarı
        xs   = 4       → kompakt ikon + label
        sm   = 8       → standart küçük aralık (control rows)
        md   = 12      → ortak gutter
        lg   = 16      → panel iç padding (yatay)
        xl   = 20      → bölüm üstü-altı
        xxl  = 24      → büyük panel root padding
        xxxl = 32      → splash, hero alanı
        huge = 48      → onboarding ekranı

    Hazır demet (margin tuple) yardımcıları:
        ``gutter_md``  = (16, 12, 16, 12)  → analyzer/hash standart panel margin'i
        ``gutter_lg``  = (24, 20, 24, 20)  → root panel margin'i
        ``card``       = (12, 10, 12, 10)  → kart iç padding'i (HomeStatCard ile uyumlu)
        ``zero``       = (0, 0, 0, 0)
        ``inline_h``   = (8, 4, 8, 4)      → nav item, tek satır kontrol
    """

    none: Final[int] = 0
    xxs: Final[int] = 2
    xs: Final[int] = 4
    sm: Final[int] = 8
    md: Final[int] = 12
    lg: Final[int] = 16
    xl: Final[int] = 20
    xxl: Final[int] = 24
    xxxl: Final[int] = 32
    huge: Final[int] = 48

    # Yaygın margin demetleri (left, top, right, bottom)
    zero: Final[tuple[int, int, int, int]] = (0, 0, 0, 0)
    inline_h: Final[tuple[int, int, int, int]] = (8, 4, 8, 4)
    card: Final[tuple[int, int, int, int]] = (12, 10, 12, 10)
    gutter_sm: Final[tuple[int, int, int, int]] = (12, 8, 12, 8)
    gutter_md: Final[tuple[int, int, int, int]] = (16, 12, 16, 12)
    gutter_lg: Final[tuple[int, int, int, int]] = (24, 20, 24, 20)
    panel_root: Final[tuple[int, int, int, int]] = (24, 20, 24, 20)

# ─────────────────────────────────────────────────────────────────────────────
# 2. RADIUS (border-radius scale)
# ─────────────────────────────────────────────────────────────────────────────

class Radius:
    """
    Köşe yuvarlama ölçeği. Material 3 + Apple HIG ortak.

    none = 0
    xs   = 4    → küçük chip / küçük buton
    sm   = 6    → input, line edit
    md   = 10   → kart, panel (mevcut build_stylesheet ile uyumlu)
    lg   = 14   → MetricCard, hero kart
    xl   = 20   → dialog, modal
    full = 9999 → pill / dairesel (avatar, mode toggle)
    """

    none: Final[int] = 0
    xs: Final[int] = 4
    sm: Final[int] = 6
    md: Final[int] = 10
    lg: Final[int] = 14
    xl: Final[int] = 20
    full: Final[int] = 9999

# ─────────────────────────────────────────────────────────────────────────────
# 3. TYPOGRAPHY SCALE
# ─────────────────────────────────────────────────────────────────────────────

class Type:
    """
    Tipografi ölçeği (px). Major Third (1.25) tabanlı modüler ölçek + Material 3
    body/label/title/display ayrımı.

    Boyutlar (Inter ailesi varsayılan; fallback için _css_font_family_list):
        micro    = 10   → status bar ipucu (limit; AA için min 11 önerilir)
        caption  = 11   → status bar, footer, meta
        small    = 12   → secondary label
        body     = 13   → varsayılan gövde metni (mevcut _ui_font_size)
        body_lg  = 14   → kart başlığı, vurgulu paragraf
        subtitle = 15   → bölüm alt başlığı
        title    = 18   → kart başlığı, dialog başlığı
        title_lg = 22   → panel başlığı
        display  = 28   → splash, hero
        display_lg = 36 → onboarding hero

    Font ağırlıkları (tek isim alanı):
        weight_regular  = 400
        weight_medium   = 500
        weight_semibold = 600
        weight_bold     = 700

    Line-height (px değeri olarak; QSS'de unitless de kabul):
        line_tight   = 1.2
        line_normal  = 1.45
        line_relaxed = 1.65
    """

    micro: Final[int] = 10
    caption: Final[int] = 11
    small: Final[int] = 12
    body: Final[int] = 13
    body_lg: Final[int] = 14
    subtitle: Final[int] = 15
    title: Final[int] = 18
    title_lg: Final[int] = 22
    display: Final[int] = 28
    display_lg: Final[int] = 36

    weight_regular: Final[int] = 400
    weight_medium: Final[int] = 500
    weight_semibold: Final[int] = 600
    weight_bold: Final[int] = 700

    line_tight: Final[float] = 1.2
    line_normal: Final[float] = 1.45
    line_relaxed: Final[float] = 1.65

# ─────────────────────────────────────────────────────────────────────────────
# 4. MOTION (durations + easing curves)
# ─────────────────────────────────────────────────────────────────────────────

class Motion:
    """
    Animasyon süre ve easing token'ları (ms). `utils.motion_profile` ile entegre.

    Süreler (Material 3 emphasized motion + Doherty Threshold 100ms):
        instant   = 0     → reduced motion fallback
        fast      = 120   → micro-interaction (hover, focus)
        default   = 220   → state change (open/close, theme switch)
        slow      = 340   → karmaşık geçiş (panel switch — opsiyonel)
        emphatic  = 480   → onboarding spotlight (nadiren)

    Easing (QEasingCurve sabitleri için string ID; widget kodunda dönüştürülür):
        ``ease_out``       = "OutCubic"   → giriş/çıkış (varsayılan)
        ``ease_in``        = "InCubic"    → çıkış (kapanış)
        ``standard``       = "InOutCubic" → state change
        ``emphasized``     = "OutQuint"   → vurgulu hareket
        ``decelerate``     = "OutQuart"   → girişe ağırlık
        ``linear``         = "Linear"     → progress bar, sürekli ilerleme

    Yardımcı:
        Motion.duration_for(base_ms, profile, animations_enabled) →
        motion_profile.motion_duration ile aynıdır; sadece pratik shortcut.
    """

    instant: Final[int] = 0
    fast: Final[int] = 120
    default: Final[int] = 220
    slow: Final[int] = 340
    emphatic: Final[int] = 480

    ease_out: Final[str] = "OutCubic"
    ease_in: Final[str] = "InCubic"
    standard: Final[str] = "InOutCubic"
    emphasized: Final[str] = "OutQuint"
    decelerate: Final[str] = "OutQuart"
    linear: Final[str] = "Linear"

    @staticmethod
    def duration_for(
        base_ms: int,
        profile: str = "normal",
        *,
        animations_enabled: bool = True,
        minimum_ms: int = 0,
    ) -> int:
        """`motion_profile.motion_duration`'a delegasyon (tek API noktası)."""
        return _motion_duration_scale(
            base_ms, profile, animations_enabled=animations_enabled, minimum_ms=minimum_ms
        )

    @staticmethod
    def to_qt_easing(easing_id: str):
        """String easing ID'yi QEasingCurve.Type değerine çevir.

        Lazy import: tests/CI ortamlarında QtCore yoksa modül yine de yüklenir.
        """
        from PySide6.QtCore import QEasingCurve  # lazy
        mapping = {
            "OutCubic": QEasingCurve.Type.OutCubic,
            "InCubic": QEasingCurve.Type.InCubic,
            "InOutCubic": QEasingCurve.Type.InOutCubic,
            "OutQuint": QEasingCurve.Type.OutQuint,
            "OutQuart": QEasingCurve.Type.OutQuart,
            "Linear": QEasingCurve.Type.Linear,
        }
        return mapping.get(easing_id, QEasingCurve.Type.OutCubic)

# ─────────────────────────────────────────────────────────────────────────────
# 5. ELEVATION (Material-3 inspired, Qt-uyumlu)
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ElevationSpec:
    """Tek elevation seviyesi için shadow parametreleri."""

    y_offset: int        # Dikey kayma (px)
    blur_radius: int     # Bulanıklaştırma yarıçapı (px)
    alpha: int           # 0-255, gölge yoğunluğu
    rgb: tuple[int, int, int] = (0, 0, 0)  # Gölge rengi (varsayılan saf siyah)

    def to_color(self):
        """QColor üretir (lazy import)."""
        from PySide6.QtGui import QColor
        c = QColor(*self.rgb)
        c.setAlpha(self.alpha)
        return c

class Elevation:
    """
    5 seviyeli elevation sistemi. Antigravity prensibi (spatial depth) için.

    Seviyeler:
        flat   = 0  border-only, gölgesiz
        card   = 1  varsayılan kart
        hover  = 2  hover state (kart kalkar)
        popup  = 3  dropdown, popover, command palette
        dialog = 4  modal dialog
        modal  = 5  full-screen modal (splash bypass)

    Kullanım:
        from utils.design_tokens import Elevation, apply_shadow
        apply_shadow(card_widget, Elevation.card)

    Performans uyarısı:
        QGraphicsDropShadowEffect her widget için CPU/GPU maliyetlidir.
        15+ kart aynı ekranda → toplam render bütçesi düşer.
        Kural: Yalnızca **kullanıcının dikkat ettiği** kartlara uygula.
        Liste itemları, satırlar shadow gerektirmez (border yeterli).
    """

    flat: Final[ElevationSpec] = ElevationSpec(y_offset=0, blur_radius=0, alpha=0)
    card: Final[ElevationSpec] = ElevationSpec(y_offset=2, blur_radius=8, alpha=22)     # ~%9
    hover: Final[ElevationSpec] = ElevationSpec(y_offset=4, blur_radius=14, alpha=32)   # ~%13
    popup: Final[ElevationSpec] = ElevationSpec(y_offset=6, blur_radius=20, alpha=44)   # ~%17
    dialog: Final[ElevationSpec] = ElevationSpec(y_offset=10, blur_radius=32, alpha=64) # ~%25
    modal: Final[ElevationSpec] = ElevationSpec(y_offset=16, blur_radius=48, alpha=80)  # ~%31

# ─────────────────────────────────────────────────────────────────────────────
# 6. Z-INDEX (stacking order — kavramsal; Qt'de raise_/lower ile uygulanır)
# ─────────────────────────────────────────────────────────────────────────────

class ZIndex:
    """Stacking sırası. Qt'de doğrudan z-index yok; widget oluşturma sırası
    + ``raise_()``/``lower()`` belirler. Bu sabitler, konvansiyon belirler."""

    base: Final[int] = 0
    nav_rail: Final[int] = 10
    panel: Final[int] = 20
    sticky_header: Final[int] = 30
    dropdown: Final[int] = 40
    tooltip: Final[int] = 50
    toast: Final[int] = 60
    command_palette: Final[int] = 70
    dialog: Final[int] = 80
    splash: Final[int] = 90

# ─────────────────────────────────────────────────────────────────────────────
# 7. HIT TARGETS (Apple HIG + Material — minimum erişilebilir hit area)
# ─────────────────────────────────────────────────────────────────────────────

class HitTarget:
    """
    Erişilebilir tıklama/dokunma alanı minimumları.

    Apple HIG: ≥ 44 pt (≈ 44 px @ 1x).
    Material 3: ≥ 48 dp.
    WCAG 2.2 (2.5.8 Target Size Minimum): ≥ 24×24 CSS px (Level AA).
    YERB masaüstü uygulaması olduğundan **44 px** baz alınır.

    Kullanım:
        button.setMinimumHeight(HitTarget.comfortable)
    """

    minimum: Final[int] = 24       # WCAG 2.2 AA hard floor
    compact: Final[int] = 32       # Compact buton (sade UI)
    standard: Final[int] = 40      # Varsayılan
    comfortable: Final[int] = 44   # Apple HIG / önerilen
    large: Final[int] = 56         # Mobile / touch optimized

# ─────────────────────────────────────────────────────────────────────────────
# 8. TOKEN SCALE (geriye dönük import için unified namespace)
# ─────────────────────────────────────────────────────────────────────────────

class TokenScale(Enum):
    """`design_tokens.TokenScale.SPACING_LG` gibi enum erişimi isteyenler için."""

    SPACING_NONE = 0
    SPACING_XS = Spacing.xs
    SPACING_SM = Spacing.sm
    SPACING_MD = Spacing.md
    SPACING_LG = Spacing.lg
    SPACING_XL = Spacing.xl
    SPACING_XXL = Spacing.xxl

# ─────────────────────────────────────────────────────────────────────────────
# 9. WCAG 2.2 KONTRAST YARDIMCILARI
# ─────────────────────────────────────────────────────────────────────────────

def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    """`"#RRGGBB"` → `(r, g, b)`; `"#RGB"` formatı da kabul."""
    s = value.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Beklenen 'RRGGBB', alındı: {value!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)

def relative_luminance(hex_color: str) -> float:
    """
    WCAG 2.2 §1.4.3 — relative luminance (0.0 = siyah, 1.0 = beyaz).

    Formül kaynağı: https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
    """
    r, g, b = _hex_to_rgb(hex_color)

    def _channel(c: int) -> float:
        cs = c / 255.0
        return cs / 12.92 if cs <= 0.03928 else ((cs + 0.055) / 1.055) ** 2.4

    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)

def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """
    İki renk arasındaki WCAG kontrast oranı (1.0 — 21.0).

    Örn: ``contrast_ratio("#F1F5F9", "#08080F")`` → 18.2 (AAA kolay geçer).
    """
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)

def passes_aa(fg_hex: str, bg_hex: str, *, large_text: bool = False) -> bool:
    """WCAG 2.2 §1.4.3 AA: 4.5:1 (normal), 3.0:1 (büyük metin ≥18pt veya ≥14pt bold)."""
    threshold = 3.0 if large_text else 4.5
    return contrast_ratio(fg_hex, bg_hex) >= threshold

def passes_aaa(fg_hex: str, bg_hex: str, *, large_text: bool = False) -> bool:
    """WCAG 2.2 §1.4.6 AAA: 7.0:1 (normal), 4.5:1 (büyük metin)."""
    threshold = 4.5 if large_text else 7.0
    return contrast_ratio(fg_hex, bg_hex) >= threshold

# ─────────────────────────────────────────────────────────────────────────────
# 10. WIDGET YARDIMCILARI (Qt'ye lazy bağlı)
# ─────────────────────────────────────────────────────────────────────────────

def apply_shadow(widget, spec: ElevationSpec) -> None:
    """
    Bir widget'a `QGraphicsDropShadowEffect` uygular (elevation seviyesine göre).

    Uyarılar:
        - Aynı widget'a tekrar uygulanırsa eski effect değiştirilir (sızıntı yok).
        - ``Elevation.flat`` verilirse mevcut effect kaldırılır.
        - Listede 50+ kart için kullanmayın (border-only tercih edin).
    """
    from PySide6.QtWidgets import QGraphicsDropShadowEffect  # lazy

    if spec is Elevation.flat or (spec.alpha == 0 and spec.blur_radius == 0):
        widget.setGraphicsEffect(None)
        return

    eff = QGraphicsDropShadowEffect(widget)
    eff.setOffset(0, spec.y_offset)
    eff.setBlurRadius(spec.blur_radius)
    eff.setColor(spec.to_color())
    widget.setGraphicsEffect(eff)

def apply_focus_ring(widget, color_hex: str, *, width: int = 2, radius: int = Radius.sm) -> None:
    """
    Widget'a klavye-erişilebilir focus halkası (border) ekler.

    Bu, QSS hover state'inden farklıdır — `QPushButton:focus` selector'ünün
    başaramadığı durumlar (örn. custom QWidget'lar) için manuel uygular.

    Kullanım:
        widget.installEventFilter(FocusRingFilter(color_hex))
    veya QSS pseudo-state ile:
        widget.setStyleSheet(f":focus {{ border: {width}px solid {color_hex};
                                          border-radius: {radius}px; }}")
    """
    qss = (
        f"{type(widget).__name__}:focus {{"
        f" border: {width}px solid {color_hex};"
        f" border-radius: {radius}px;"
        f" outline: none;"
        f" }}"
    )
    existing = widget.styleSheet() or ""
    widget.setStyleSheet(f"{existing}\n{qss}")

# ─────────────────────────────────────────────────────────────────────────────
# 11. INTROSPECTION
# ─────────────────────────────────────────────────────────────────────────────

def tokens_summary() -> dict[str, dict[str, object]]:
    """
    Tüm token'ların düz dict olarak özetini döndürür. CI/debug ve
    `tools/check_contrast.py` gibi denetim scriptleri için.
    """
    def _public_attrs(cls) -> dict[str, object]:
        return {
            k: getattr(cls, k)
            for k in vars(cls)
            if not k.startswith("_") and not callable(getattr(cls, k))
        }

    return {
        "spacing": _public_attrs(Spacing),
        "radius": _public_attrs(Radius),
        "type": _public_attrs(Type),
        "motion": _public_attrs(Motion),
        "elevation": {
            name: {"y": spec.y_offset, "blur": spec.blur_radius, "alpha": spec.alpha}
            for name, spec in (
                ("flat", Elevation.flat),
                ("card", Elevation.card),
                ("hover", Elevation.hover),
                ("popup", Elevation.popup),
                ("dialog", Elevation.dialog),
                ("modal", Elevation.modal),
            )
        },
        "z_index": _public_attrs(ZIndex),
        "hit_target": _public_attrs(HitTarget),
    }

if __name__ == "__main__":
    # `python -m utils.design_tokens` -> tum token'lari yazdir + ornek
    # kontrast hesabi. ASCII-safe (Windows cp1252 uyumlu).
    import json
    import sys

    # Windows konsolunda UTF-8 zorla (mevcutsa).
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception as e:
        print(f"[design_tokens] stdout reconfigure skipped: {e}", file=sys.stderr)

    print(json.dumps(tokens_summary(), indent=2, default=str))
    print("-" * 60)
    print("Kontrast ornekleri (WCAG 2.2):")
    samples = [
        ("#F1F5F9", "#08080F", "DARK   text_primary   on bg_deep"),
        ("#94A3B8", "#08080F", "DARK   text_secondary on bg_deep"),
        ("#475569", "#08080F", "DARK   text_dim       on bg_deep"),
        ("#0F172A", "#F8FAFC", "LIGHT  text_primary   on bg_deep"),
        ("#94A3B8", "#F8FAFC", "LIGHT  text_dim       on bg_deep"),
    ]
    for fg, bg, label in samples:
        ratio = contrast_ratio(fg, bg)
        aa = "PASS" if passes_aa(fg, bg) else "FAIL"
        aaa = "PASS" if passes_aaa(fg, bg) else "FAIL"
        print(f"  {label:<40} {ratio:5.2f}:1  AA:{aa}  AAA:{aaa}")
