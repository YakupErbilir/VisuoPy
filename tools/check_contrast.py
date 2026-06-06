"""
YERB Suite -- WCAG 2.2 kontrast denetim CLI'i (Sprint 1 / C2).

Tum `utils.ui_components._THEME_PRESETS` tema paletlerini WCAG 2.2 §1.4.3
kontrast oranina karsi tarar, kritik metin/yuzey/aksan kombinasyonlari icin
AA (4.5:1 normal / 3.0:1 buyuk metin) ve AAA (7.0:1 / 4.5:1) sonuclarini
raporlar.

Kullanim:
    python -m tools.check_contrast                  # Konsol ozeti + tablo
    python -m tools.check_contrast --out report.md  # Markdown raporu yaz
    python -m tools.check_contrast --json           # JSON cikti (CI icin)
    python -m tools.check_contrast --theme dark     # Tek temayi tara
    python -m tools.check_contrast --strict aaa     # AAA esik (default: aa)
    python -m tools.check_contrast --fail-on-fail   # En az bir FAIL -> exit 1

CI/Pre-commit ornegi:
    python -m tools.check_contrast --fail-on-fail --strict aa

Bilimsel temel:
    - WCAG 2.2 §1.4.3 (Contrast Minimum, AA): https://www.w3.org/TR/WCAG22/#contrast-minimum
    - WCAG 2.2 §1.4.6 (Contrast Enhanced, AAA): https://www.w3.org/TR/WCAG22/#contrast-enhanced
    - "Buyuk metin": >= 18pt veya >= 14pt bold (WCAG tanimi). Bu CLI default
      olarak normal-text esikleri uygular; status/aksen renkleri rozet/buton
      olarak da kullanilabilecegi icin guvende tarafta kalir.

Cikti format ornegi (markdown):
    | Tema | Toplam | AA Fail | AAA Fail |
    |---|---:|---:|---:|
    | dark | 14 | 1 | 4 |
    | light | 14 | 0 | 2 |
    ...

Egitici not: Bu script tuketici degil, **bilgilendirici** olmasi icin tasarlandi.
FAIL sonuclar **ilgili rengi degistir** demektir, "kullanici hatasi" degil.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from utils.design_tokens import contrast_ratio, passes_aa, passes_aaa  # noqa: E402

# `_THEME_PRESETS` ozel API; gerekirse bu degisirse bu importu da guncelle.
from utils.ui_components import _THEME_PRESETS  # noqa: E402

# ─────────────────────────────────────────────────────────────────────────────
# 1. Olculecek kombinasyonlar
# ─────────────────────────────────────────────────────────────────────────────

# Format: (foreground_token, background_token, label, is_large_text)
#   - "Buyuk metin" sadece display/title icin true; geri kalan normal text.
#   - Yorumlar UI baglamlari acik tutar (Hangi gercek bilesen bunu kullanir?).
DEFAULT_PAIRS: tuple[tuple[str, str, str, bool], ...] = (
    # Birincil metin -- panel ic icindeki govde metni
    ("text_primary", "bg_deep",   "Govde metni / koyu zemin",        False),
    ("text_primary", "bg_panel",  "Govde metni / panel zemini",      False),
    ("text_primary", "bg_card",   "Kart icindeki baslik",             False),
    ("text_primary", "bg_card2",  "Ic kart (vurgu) icindeki metin",  False),

    # Ikincil metin -- meta bilgi, yardim metni, etiket
    ("text_secondary", "bg_deep",  "Meta bilgi / koyu zemin",        False),
    ("text_secondary", "bg_panel", "Meta bilgi / panel",             False),
    ("text_secondary", "bg_card",  "Meta bilgi / kart",              False),

    # Pasif/dim metin -- placeholder, yardim ipucu
    ("text_dim", "bg_deep",  "Pasif metin / koyu zemin",             False),
    ("text_dim", "bg_panel", "Pasif metin / panel",                  False),
    ("text_dim", "bg_card",  "Pasif metin / kart",                   False),

    # Aksent renkleri yuzeyle uyumlu mu? (buton arkasina rozet, vs.)
    ("accent_blue",   "bg_deep", "Mavi aksent / koyu zemin",         False),
    ("accent_orange", "bg_deep", "Turuncu aksent / koyu zemin",      False),
    ("accent_green",  "bg_deep", "Yesil aksent / koyu zemin",        False),

    # Status renkleri -- bildirim/badge metni
    ("success", "bg_card", "Basari mesaji / kart",                   False),
    ("warning", "bg_card", "Uyari mesaji / kart",                    False),
    ("error",   "bg_card", "Hata mesaji / kart",                     False),
)

# ─────────────────────────────────────────────────────────────────────────────
# 2. Veri modeli
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ContrastResult:
    """Tek bir (tema, fg, bg) kombinasyonunun sonucu."""

    theme: str
    fg_token: str
    bg_token: str
    fg_hex: str
    bg_hex: str
    label: str
    ratio: float
    aa: bool
    aaa: bool
    large_text: bool

    @property
    def status_aa(self) -> str:
        return "PASS" if self.aa else "FAIL"

    @property
    def status_aaa(self) -> str:
        return "PASS" if self.aaa else "FAIL"

    def to_dict(self) -> dict[str, object]:
        return {
            "theme": self.theme,
            "fg_token": self.fg_token,
            "bg_token": self.bg_token,
            "fg_hex": self.fg_hex,
            "bg_hex": self.bg_hex,
            "label": self.label,
            "ratio": round(self.ratio, 2),
            "aa": self.aa,
            "aaa": self.aaa,
            "large_text": self.large_text,
        }

@dataclass(frozen=True)
class ThemeSummary:
    """Tema bazinda toplu istatistik."""

    theme: str
    total: int
    aa_pass: int
    aaa_pass: int

    @property
    def aa_fail(self) -> int:
        return self.total - self.aa_pass

    @property
    def aaa_fail(self) -> int:
        return self.total - self.aaa_pass

# ─────────────────────────────────────────────────────────────────────────────
# 3. Olcum
# ─────────────────────────────────────────────────────────────────────────────

def measure_palette(
    theme: str,
    palette: dict[str, str],
    pairs: Iterable[tuple[str, str, str, bool]] = DEFAULT_PAIRS,
) -> list[ContrastResult]:
    """Bir paleti verilen kombinasyonlarla tara."""
    results: list[ContrastResult] = []
    for fg_tok, bg_tok, label, large in pairs:
        fg = palette.get(fg_tok)
        bg = palette.get(bg_tok)
        if not fg or not bg:
            # Bu palette o token yok -- atla, hata degil.
            continue
        try:
            ratio = contrast_ratio(fg, bg)
        except ValueError:
            continue
        results.append(
            ContrastResult(
                theme=theme,
                fg_token=fg_tok,
                bg_token=bg_tok,
                fg_hex=fg,
                bg_hex=bg,
                label=label,
                ratio=ratio,
                aa=passes_aa(fg, bg, large_text=large),
                aaa=passes_aaa(fg, bg, large_text=large),
                large_text=large,
            )
        )
    return results

def summarize(results: list[ContrastResult]) -> dict[str, ThemeSummary]:
    """Tema bazinda istatistik."""
    by_theme: dict[str, list[ContrastResult]] = {}
    for r in results:
        by_theme.setdefault(r.theme, []).append(r)
    return {
        theme: ThemeSummary(
            theme=theme,
            total=len(items),
            aa_pass=sum(1 for r in items if r.aa),
            aaa_pass=sum(1 for r in items if r.aaa),
        )
        for theme, items in by_theme.items()
    }

# ─────────────────────────────────────────────────────────────────────────────
# 4. Raporlama
# ─────────────────────────────────────────────────────────────────────────────

def render_markdown(
    results: list[ContrastResult],
    summaries: dict[str, ThemeSummary],
    *,
    strict_level: str = "aa",
) -> str:
    """Markdown rapor uret."""
    lines: list[str] = []
    lines.append("# WCAG 2.2 Kontrast Raporu")
    lines.append("")
    lines.append(
        "> Otomatik uretim: `python -m tools.check_contrast`. "
        "Bilimsel temel: [WCAG 2.2 §1.4.3](https://www.w3.org/TR/WCAG22/#contrast-minimum) "
        "(AA: 4.5:1 normal / 3.0:1 buyuk) + "
        "[§1.4.6](https://www.w3.org/TR/WCAG22/#contrast-enhanced) "
        "(AAA: 7.0:1 / 4.5:1)."
    )
    lines.append("")

    # ── Genel istatistik ──
    total_pairs = sum(s.total for s in summaries.values())
    total_aa_fail = sum(s.aa_fail for s in summaries.values())
    total_aaa_fail = sum(s.aaa_fail for s in summaries.values())
    n_themes = len(summaries)
    n_themes_clean_aa = sum(1 for s in summaries.values() if s.aa_fail == 0)
    n_themes_clean_aaa = sum(1 for s in summaries.values() if s.aaa_fail == 0)
    lines.append("## Yonetici Ozeti")
    lines.append("")
    lines.append(f"- Taranan tema sayisi: **{n_themes}**")
    lines.append(f"- Toplam kontrol: **{total_pairs}** (tema basina ortalama "
                 f"{total_pairs / max(n_themes, 1):.1f})")
    lines.append(f"- AA temiz tema: **{n_themes_clean_aa} / {n_themes}**  "
                 f"(toplam AA FAIL: {total_aa_fail})")
    lines.append(f"- AAA temiz tema: **{n_themes_clean_aaa} / {n_themes}**  "
                 f"(toplam AAA FAIL: {total_aaa_fail})")
    lines.append("")

    # ── Tema ozet tablosu ──
    lines.append("## Tema Bazinda Ozet")
    lines.append("")
    lines.append("| Tema | Toplam | AA Pass | AA Fail | AAA Pass | AAA Fail | AA Skoru |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    # AA fail sayisina gore azalan -> en sorunlu uste
    sorted_summaries = sorted(
        summaries.values(),
        key=lambda s: (-s.aa_fail, -s.aaa_fail, s.theme),
    )
    for s in sorted_summaries:
        score = (s.aa_pass / s.total * 100) if s.total else 100.0
        marker = " 🚨" if s.aa_fail > 0 else ""
        lines.append(
            f"| `{s.theme}`{marker} | {s.total} | {s.aa_pass} | {s.aa_fail} | "
            f"{s.aaa_pass} | {s.aaa_fail} | {score:.1f}% |"
        )
    lines.append("")

    # ── Strict seviyesinde basarisiz olanlar ──
    threshold_label = "AAA" if strict_level == "aaa" else "AA"
    fails = [
        r for r in results
        if (not r.aa if strict_level == "aa" else not r.aaa)
    ]
    if fails:
        lines.append(f"## {threshold_label} Esigini Gecemeyenler ({len(fails)} kombinasyon)")
        lines.append("")
        lines.append("| Tema | Kombinasyon | Token | Hex | Oran | AA | AAA |")
        lines.append("|---|---|---|---|---:|:-:|:-:|")
        for r in sorted(fails, key=lambda r: (r.theme, r.ratio)):
            tokens = f"`{r.fg_token}` / `{r.bg_token}`"
            hex_vals = f"`{r.fg_hex}` / `{r.bg_hex}`"
            aa = "✅" if r.aa else "❌"
            aaa = "✅" if r.aaa else "❌"
            lines.append(
                f"| `{r.theme}` | {r.label} | {tokens} | {hex_vals} | "
                f"{r.ratio:.2f}:1 | {aa} | {aaa} |"
            )
        lines.append("")

    # ── Tum sonuclar (referans) ──
    lines.append("## Tum Sonuclar (Detay)")
    lines.append("")
    lines.append("| Tema | Etiket | fg → bg | fg Hex | bg Hex | Oran | AA | AAA |")
    lines.append("|---|---|---|---|---|---:|:-:|:-:|")
    for r in sorted(results, key=lambda r: (r.theme, r.fg_token, r.bg_token)):
        tokens = f"`{r.fg_token}` → `{r.bg_token}`"
        aa = "✅" if r.aa else "❌"
        aaa = "✅" if r.aaa else "❌"
        lines.append(
            f"| `{r.theme}` | {r.label} | {tokens} | `{r.fg_hex}` | "
            f"`{r.bg_hex}` | {r.ratio:.2f}:1 | {aa} | {aaa} |"
        )
    lines.append("")

    # ── Footer / oneriler ──
    lines.append("## Iyilestirme Onerileri")
    lines.append("")
    lines.append(
        "1. **AA FAIL** durumlari (kontrast < 4.5:1) — degistirilmeden uretime cikarsa "
        "WCAG 2.2 §1.4.3'u ihlal eder. Genelde `text_dim` rengini koyu temalarda "
        "**daha aydinlik bir gri**ye (`#64748B` -> `#94A3B8`) cekmek yeterlidir."
    )
    lines.append(
        "2. **Aksent / status renkleri** kucuk metin (rozet, buton etiketi) icin "
        "kullaniliyorsa AA esikten uzak duranlari yumusatin."
    )
    lines.append(
        "3. CI'a `python -m tools.check_contrast --fail-on-fail` eklenerek paletlere "
        "yapilan her degisiklik otomatik denetlenebilir."
    )
    lines.append("")

    return "\n".join(lines)

def render_console(
    results: list[ContrastResult],
    summaries: dict[str, ThemeSummary],
    *,
    strict_level: str = "aa",
) -> str:
    """Konsol icin kompakt, ASCII-safe ozet (Windows cp1252 uyumlu)."""
    out: list[str] = []
    out.append("=" * 76)
    out.append("WCAG 2.2 Kontrast Raporu")
    out.append("=" * 76)
    n_themes = len(summaries)
    total_pairs = sum(s.total for s in summaries.values())
    total_aa_fail = sum(s.aa_fail for s in summaries.values())
    total_aaa_fail = sum(s.aaa_fail for s in summaries.values())
    n_themes_clean_aa = sum(1 for s in summaries.values() if s.aa_fail == 0)
    out.append(
        f"Tema: {n_themes}  |  Kontrol: {total_pairs}  |  "
        f"AA temiz: {n_themes_clean_aa}/{n_themes}  |  "
        f"AA fail: {total_aa_fail}  |  AAA fail: {total_aaa_fail}"
    )
    out.append("-" * 76)
    out.append(f"{'Tema':<22} {'Toplam':>7} {'AA P':>5} {'AA F':>5} "
               f"{'AAA P':>6} {'AAA F':>6} {'AA %':>7}")
    out.append("-" * 76)
    for s in sorted(summaries.values(), key=lambda s: (-s.aa_fail, s.theme)):
        score = (s.aa_pass / s.total * 100) if s.total else 100.0
        out.append(
            f"{s.theme:<22} {s.total:>7} {s.aa_pass:>5} {s.aa_fail:>5} "
            f"{s.aaa_pass:>6} {s.aaa_fail:>6} {score:>6.1f}%"
        )
    out.append("-" * 76)

    # Strict seviye fail'leri
    if strict_level == "aa":
        fails = [r for r in results if not r.aa]
        thr_label = "AA"
    else:
        fails = [r for r in results if not r.aaa]
        thr_label = "AAA"

    if fails:
        out.append(f"{thr_label} esigini gecemeyenler ({len(fails)} kombinasyon):")
        out.append("-" * 76)
        for r in sorted(fails, key=lambda r: (r.theme, r.ratio))[:30]:
            out.append(
                f"  [{r.theme:<18}] {r.fg_token:>14} on {r.bg_token:<10}  "
                f"{r.ratio:5.2f}:1   ({r.fg_hex} on {r.bg_hex})"
            )
        if len(fails) > 30:
            out.append(f"  ... ve {len(fails) - 30} kombinasyon daha "
                       f"(tum liste icin --out report.md kullanin).")
    else:
        out.append(f"OK -- Tum kombinasyonlar {thr_label} esigini geciyor.")
    out.append("=" * 76)
    return "\n".join(out)

# ─────────────────────────────────────────────────────────────────────────────
# 5. CLI
# ─────────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check_contrast",
        description="YERB Suite paletlerini WCAG 2.2 kontrast oranina karsi tarar.",
    )
    p.add_argument(
        "--out",
        type=Path,
        help="Markdown raporun yazilacagi dosya yolu. Verilmezse konsola ozet basilir.",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Konsola JSON olarak butun sonuclari yaz (CI/diger araclar icin).",
    )
    p.add_argument(
        "--theme",
        action="append",
        help="Sadece belirtilen tema(lar)i tara. Birden fazla --theme verilebilir.",
    )
    p.add_argument(
        "--strict",
        choices=("aa", "aaa"),
        default="aa",
        help="Hangi WCAG esigine gore FAIL bildirilsin (default: aa).",
    )
    p.add_argument(
        "--fail-on-fail",
        action="store_true",
        help="En az bir FAIL varsa exit code 1 dondur (CI/pre-commit icin).",
    )
    return p

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    # Windows konsolu icin UTF-8 zorla (mumkunse).
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception as e:
        print(f"[check_contrast] stdout reconfigure skipped: {e}", file=sys.stderr)

    # Tema filtreleme
    themes: dict[str, dict[str, str]]
    if args.theme:
        wanted = set(args.theme)
        unknown = wanted - set(_THEME_PRESETS.keys())
        if unknown:
            print(f"HATA: bilinmeyen tema(lar): {', '.join(sorted(unknown))}",
                  file=sys.stderr)
            print(f"Mevcut: {', '.join(sorted(_THEME_PRESETS.keys()))}",
                  file=sys.stderr)
            return 2
        themes = {k: v for k, v in _THEME_PRESETS.items() if k in wanted}
    else:
        themes = dict(_THEME_PRESETS)

    # Olcum
    all_results: list[ContrastResult] = []
    for theme_name, palette in themes.items():
        all_results.extend(measure_palette(theme_name, palette))
    summaries = summarize(all_results)

    # JSON ciktisi
    if args.json:
        payload = {
            "summaries": {
                t: {
                    "total": s.total,
                    "aa_pass": s.aa_pass,
                    "aa_fail": s.aa_fail,
                    "aaa_pass": s.aaa_pass,
                    "aaa_fail": s.aaa_fail,
                }
                for t, s in summaries.items()
            },
            "results": [r.to_dict() for r in all_results],
            "strict_level": args.strict,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))

    # Markdown ciktisi (dosyaya)
    if args.out:
        md = render_markdown(all_results, summaries, strict_level=args.strict)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
        print(f"Rapor yazildi: {args.out} "
              f"({len(all_results)} kontrol, {len(summaries)} tema)",
              file=sys.stderr)

    # Konsol ozeti (JSON yoksa varsayilan)
    if not args.json:
        print(render_console(all_results, summaries, strict_level=args.strict))

    # Exit code politikasi
    if args.fail_on_fail:
        if args.strict == "aaa":
            had_fail = any(not r.aaa for r in all_results)
        else:
            had_fail = any(not r.aa for r in all_results)
        return 1 if had_fail else 0
    return 0

if __name__ == "__main__":
    sys.exit(main())
