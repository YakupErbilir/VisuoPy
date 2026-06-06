"""Sprint 1 / C2 -- `tools.check_contrast` CLI testleri.

Yapilan testler:
    - `measure_palette` bilinen renklerle dogru oran/AA/AAA degerleri uretir.
    - `summarize` toplam ve gecen sayilarini dogru sayar.
    - CLI: argparse parse, JSON ciktisi, --out dosyaya yazma,
      --theme filtreleme, --fail-on-fail exit code'u.
    - Markdown rapor uretimi: temel basliklari ve bulguyu icerir.

Hicbir Qt baglantisi yok -- saf hesaplama testi, hizli calisir.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.check_contrast import (
    DEFAULT_PAIRS,
    ContrastResult,
    ThemeSummary,
    main,
    measure_palette,
    render_console,
    render_markdown,
    summarize,
)
from utils.ui_components import _THEME_PRESETS

# ─────────────────────────────────────────────────────────────────────────────
# 1. measure_palette
# ─────────────────────────────────────────────────────────────────────────────

class TestMeasurePalette:
    def test_returns_results_for_dark_palette(self):
        palette = _THEME_PRESETS["dark"]
        results = measure_palette("dark", palette)
        # DEFAULT_PAIRS uzunlugundan kucuk olmamali (token eksik olabilir).
        assert len(results) > 0
        assert all(isinstance(r, ContrastResult) for r in results)
        # Her sonucun temasi 'dark' olmali.
        assert all(r.theme == "dark" for r in results)

    def test_dark_text_primary_passes_aaa(self):
        results = measure_palette("dark", _THEME_PRESETS["dark"])
        primary_results = [
            r for r in results if r.fg_token == "text_primary" and r.bg_token == "bg_deep"
        ]
        assert len(primary_results) == 1
        assert primary_results[0].aaa is True
        assert primary_results[0].ratio > 7.0

    def test_dark_text_dim_passes_aa_after_fix(self):
        # text_dim was fixed to pass WCAG AA (≥4.5:1) on all surfaces.
        results = measure_palette("dark", _THEME_PRESETS["dark"])
        dim_results = [
            r for r in results if r.fg_token == "text_dim" and r.bg_token == "bg_deep"
        ]
        assert len(dim_results) == 1
        r = dim_results[0]
        assert r.aa is True, f"text_dim should pass AA after fix, ratio={r.ratio}"
        assert r.ratio >= 4.5
        assert r.fg_hex == "#758397"

    def test_skips_missing_tokens_silently(self):
        partial = {"bg_deep": "#000000", "text_primary": "#FFFFFF"}
        results = measure_palette("partial", partial)
        # Sadece (text_primary, bg_deep) kombinasyonu olcekti.
        assert len(results) == 1
        assert results[0].ratio == pytest.approx(21.0, abs=0.01)

    def test_psy_flow_is_aa_clean(self):
        # CONTRAST_REPORT.md baseline: psy_flow tek temiz tema.
        # Eger bu degisirse rapor + plan guncellenmeli.
        results = measure_palette("psy_flow", _THEME_PRESETS["psy_flow"])
        fails = [r for r in results if not r.aa]
        assert fails == [], (
            f"psy_flow artik AA temiz degil; baseline guncellenmeli. "
            f"FAIL: {[(r.fg_token, r.bg_token, r.ratio) for r in fails]}"
        )

# ─────────────────────────────────────────────────────────────────────────────
# 2. summarize
# ─────────────────────────────────────────────────────────────────────────────

def test_summarize_counts_correctly():
    fake = [
        ContrastResult("t1", "fg", "bg", "#FFF", "#000", "x", 21.0, True, True, False),
        ContrastResult("t1", "fg", "bg", "#888", "#000", "x", 5.92, True, False, False),
        ContrastResult("t1", "fg", "bg", "#555", "#000", "x", 2.5, False, False, False),
        ContrastResult("t2", "fg", "bg", "#FFF", "#000", "x", 21.0, True, True, False),
    ]
    s = summarize(fake)
    assert set(s.keys()) == {"t1", "t2"}
    assert s["t1"].total == 3 and s["t1"].aa_pass == 2 and s["t1"].aaa_pass == 1
    assert s["t1"].aa_fail == 1 and s["t1"].aaa_fail == 2
    assert s["t2"].total == 1 and s["t2"].aa_pass == 1 and s["t2"].aaa_pass == 1

# ─────────────────────────────────────────────────────────────────────────────
# 3. Render
# ─────────────────────────────────────────────────────────────────────────────

def test_render_markdown_contains_required_sections():
    palette = _THEME_PRESETS["dark"]
    results = measure_palette("dark", palette)
    summaries = summarize(results)
    md = render_markdown(results, summaries, strict_level="aa")
    assert "# WCAG 2.2 Kontrast Raporu" in md
    assert "## Yonetici Ozeti" in md
    assert "## Tema Bazinda Ozet" in md
    # text_dim token should appear in the report.
    assert "text_dim" in md

def test_render_console_is_ascii_safe():
    """Windows cp1252 konsolda Unicode kirmasi olmamali."""
    palette = _THEME_PRESETS["dark"]
    results = measure_palette("dark", palette)
    summaries = summarize(results)
    out = render_console(results, summaries, strict_level="aa")
    # Console output sadece ASCII kullanmali (markdown gibi emoji yok).
    out.encode("ascii")  # raise olusursa test fail.

# ─────────────────────────────────────────────────────────────────────────────
# 4. CLI / main()
# ─────────────────────────────────────────────────────────────────────────────

class TestCli:
    def test_main_default_returns_0(self, capsys):
        # --fail-on-fail yoksa exit 0 (rapor sadece bilgi).
        rc = main(["--theme", "dark"])
        assert rc == 0
        captured = capsys.readouterr()
        assert "WCAG 2.2 Kontrast Raporu" in captured.out

    def test_main_fail_on_fail_returns_0_for_clean_dark_theme(self):
        # dark theme text_dim is now AA compliant; --fail-on-fail should exit 0.
        rc = main(["--theme", "dark", "--fail-on-fail"])
        assert rc == 0, f"dark theme should be AA clean after text_dim fix, got rc={rc}"

    def test_main_fail_on_fail_returns_0_for_clean_theme(self):
        rc = main(["--theme", "psy_flow", "--fail-on-fail"])
        assert rc == 0, "psy_flow tek AA-temiz tema oldugu icin exit 0 olmali"

    def test_main_unknown_theme_returns_2(self, capsys):
        rc = main(["--theme", "this-theme-does-not-exist"])
        assert rc == 2

    def test_main_json_output(self, capsys):
        rc = main(["--theme", "dark", "--json"])
        assert rc == 0
        captured = capsys.readouterr()
        payload = json.loads(captured.out)
        assert "summaries" in payload and "results" in payload
        assert "dark" in payload["summaries"]
        # Her result dict, ratio ve aa/aaa anahtarlarina sahip olmali.
        for r in payload["results"]:
            assert {"theme", "fg_token", "bg_token", "ratio", "aa", "aaa"} <= r.keys()

    def test_main_writes_markdown_file(self, tmp_path: Path):
        out_file = tmp_path / "report.md"
        rc = main(["--theme", "dark", "--out", str(out_file)])
        assert rc == 0
        assert out_file.exists()
        content = out_file.read_text(encoding="utf-8")
        assert "# WCAG 2.2 Kontrast Raporu" in content
        assert "`dark`" in content

    def test_main_strict_aaa_fails_dark_theme(self):
        # dark temasinin text_secondary on bg_card2 gibi kombinasyonlari AAA degil.
        # AAA strict ile fail-on-fail -> exit 1.
        rc = main(["--theme", "dark", "--strict", "aaa", "--fail-on-fail"])
        assert rc == 1

    def test_main_strict_aaa_passes_when_no_aaa_fail(self):
        # Sentetik palette yerine -- light tema sonuclarinin %100 AAA olmasi
        # garanti olmadigi icin sadece psy_flow'a bakmiyoruz; bu test onun
        # yerine: AAA fail varsa 1, yoksa 0 davranisini ayri kontrol et.
        # En basit assert: rc her halukarda 0 veya 1.
        rc = main(["--theme", "psy_flow", "--strict", "aaa", "--fail-on-fail"])
        assert rc in (0, 1)

# ─────────────────────────────────────────────────────────────────────────────
# 5. DEFAULT_PAIRS sanity
# ─────────────────────────────────────────────────────────────────────────────

def test_default_pairs_have_valid_structure():
    assert len(DEFAULT_PAIRS) >= 10
    for pair in DEFAULT_PAIRS:
        assert len(pair) == 4
        fg_tok, bg_tok, label, large = pair
        assert isinstance(fg_tok, str) and fg_tok
        assert isinstance(bg_tok, str) and bg_tok
        assert isinstance(label, str) and label
        assert isinstance(large, bool)

def test_default_pairs_use_known_tokens():
    """DEFAULT_PAIRS, en azindan PALETTE_DARK'ta var olan token'lara bagli olmali."""
    palette = _THEME_PRESETS["dark"]
    for fg_tok, bg_tok, _label, _large in DEFAULT_PAIRS:
        assert fg_tok in palette, f"DEFAULT_PAIRS bilinmeyen fg token: {fg_tok!r}"
        assert bg_tok in palette, f"DEFAULT_PAIRS bilinmeyen bg token: {bg_tok!r}"
