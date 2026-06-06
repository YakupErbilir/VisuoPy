#!/usr/bin/env python3
"""
Generate unique Home hero SVG backdrops per theme id.

Usage (run from src):
  python tools/generate_home_backdrops.py
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import sys

from utils.ui_components import THEME_IDS, _THEME_PRESETS  # type: ignore

def _mix(a: str, b: str, t: float) -> str:
    def _h(x: str) -> tuple[int, int, int]:
        x = x.lstrip("#")
        return int(x[0:2], 16), int(x[2:4], 16), int(x[4:6], 16)

    r1, g1, b1 = _h(a)
    r2, g2, b2 = _h(b)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    bb = int(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{bb:02x}"

def _theme_seed(theme_id: str) -> int:
    h = hashlib.sha256(theme_id.encode("utf-8")).digest()
    return int.from_bytes(h[:4], "big")

def _svg_for_theme(theme_id: str, pal: dict[str, str]) -> str:
    seed = _theme_seed(theme_id)
    mode = 1  # always city-illustration mode (Tokyo-like)
    c1 = pal.get("accent_blue", "#60a5fa")
    c2 = pal.get("accent_purple", "#a78bfa")
    c3 = pal.get("accent_cyan", "#22d3ee")
    tx = pal.get("text_secondary", "#94a3b8")
    d1 = _mix(c1, c2, 0.45)
    d2 = _mix(c2, c3, 0.55)

    lines = []
    lines.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 260">')
    moon = _mix(c2, "#ffffff", 0.58)
    sky_top = _mix(pal.get("bg_deep", "#0b1020"), c2, 0.22)
    sky_bot = _mix(pal.get("bg_panel", "#141a33"), c1, 0.18)

    lines.append("  <defs>")
    lines.append('    <linearGradient id="g1" x1="0" y1="0" x2="1" y2="1">')
    lines.append(f'      <stop offset="0%" stop-color="{c1}" stop-opacity="0.23"/>')
    lines.append(f'      <stop offset="50%" stop-color="{d1}" stop-opacity="0.17"/>')
    lines.append(f'      <stop offset="100%" stop-color="{d2}" stop-opacity="0.20"/>')
    lines.append("    </linearGradient>")
    lines.append('    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">')
    lines.append(f'      <stop offset="0%" stop-color="{sky_top}" stop-opacity="0.98"/>')
    lines.append(f'      <stop offset="100%" stop-color="{sky_bot}" stop-opacity="0.98"/>')
    lines.append("    </linearGradient>")
    lines.append('    <radialGradient id="moonGlow" cx="0.85" cy="0.22" r="0.18">')
    lines.append(f'      <stop offset="0%" stop-color="{moon}" stop-opacity="0.95"/>')
    lines.append(f'      <stop offset="100%" stop-color="{moon}" stop-opacity="0.00"/>')
    lines.append("    </radialGradient>")
    lines.append("  </defs>")
    lines.append('  <rect width="1200" height="260" fill="url(#sky)"/>')
    lines.append('  <circle cx="1010" cy="62" r="34" fill="url(#moonGlow)"/>')
    lines.append(f'  <circle cx="1010" cy="62" r="18" fill="{moon}" fill-opacity="0.78"/>')

    if mode == 0:
        # layered waves
        y0 = 180 + (seed % 18)
        y1 = 86 + (seed % 14)
        lines.append('  <g fill="url(#g1)" opacity="0.64">')
        lines.append(
            f'    <path d="M0 {y0} C160 110, 300 122, 420 170 S 700 248, 900 172 S 1080 120, 1200 150 L1200 260 L0 260 Z"/>'
        )
        lines.append(
            f'    <path d="M0 {y1} C220 24, 360 38, 540 92 S 860 168, 1200 84 L1200 0 L0 0 Z" opacity="0.58"/>'
        )
        lines.append("  </g>")
        lines.append(f'  <g stroke="{tx}" stroke-opacity="0.20" stroke-width="1.1">')
        for i in range(3):
            y = 212 + i * 14
            lines.append(f'    <line x1="0" y1="{y}" x2="1200" y2="{y}"/>')
        lines.append("  </g>")
    elif mode == 1:
        # skyline + neon bands
        lines.append('  <g stroke="url(#g1)" stroke-width="1.2" fill="none" opacity="0.92">')
        for y in (126, 156, 186):
            lines.append(f'    <path d="M0 {y} H1200"/>')
        lines.append("  </g>")
        lines.append(f'  <g fill="{_mix(pal.get("bg_deep", "#0f172a"), "#000000", 0.22)}" opacity="0.70">')
        x = 50
        for i in range(10):
            w = 60 + ((seed >> (i % 8)) % 36)
            h = 70 + ((seed >> ((i + 2) % 10)) % 80)
            y = 188 - h
            lines.append(f'    <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/>')
            x += w + 24
        lines.append("  </g>")
        lines.append('  <g fill="url(#g1)" opacity="0.52">')
        x = 80
        for i in range(9):
            w = 30 + (i % 4) * 8
            y = 70 + (i % 3) * 30
            lines.append(f'    <rect x="{x}" y="{y}" width="{w}" height="8" rx="2"/>')
            x += 120
        lines.append("  </g>")
        lines.append(f'  <g stroke="{_mix(c3, "#ffffff", 0.20)}" stroke-opacity="0.34" stroke-width="1.0">')
        for x in range(70, 1130, 120):
            lines.append(f'    <line x1="{x}" y1="92" x2="{x+22}" y2="154"/>')
        lines.append("  </g>")
        lines.append(f'  <g fill="{_mix(c2, c1, 0.35)}" fill-opacity="0.42">')
        petals = (
            (146, 42), (168, 54), (193, 39), (216, 58), (239, 43),
            (920, 28), (944, 46), (969, 32), (994, 48), (1018, 34),
        )
        for px, py in petals:
            lines.append(f'    <ellipse cx="{px}" cy="{py}" rx="6" ry="3.2" transform="rotate(-24 {px} {py})"/>')
        lines.append("  </g>")
    else:
        # network graph
        lines.append('  <g stroke="url(#g1)" stroke-width="1.5" fill="none" opacity="0.88">')
        lines.append('    <path d="M30 210 C 150 145, 280 134, 435 165 S 710 230, 880 160 S 1090 90, 1170 110"/>')
        lines.append('    <path d="M20 72 C 160 96, 315 46, 490 88 S 735 173, 950 92 S 1110 44, 1180 62"/>')
        lines.append('    <path d="M96 130 C 235 72, 392 191, 560 142 S 865 34, 1135 130"/>')
        lines.append("  </g>")
        lines.append(f'  <g fill="{c3}" opacity="0.34">')
        x = 110
        for i in range(8):
            y = 78 + (i % 4) * 24 + (seed % 7)
            r = 3.0 + (i % 3) * 0.7
            lines.append(f'    <circle cx="{x}" cy="{y}" r="{r}"/>')
            x += 130
        lines.append("  </g>")
        lines.append(f'  <g fill="{c2}" opacity="0.20">')
        for x, y, r in ((76, 190, 24), (312, 198, 28), (648, 206, 22), (982, 201, 26)):
            lines.append(f'    <circle cx="{x}" cy="{y}" r="{r}"/>')
        lines.append("  </g>")

    lines.append("</svg>")
    return "\n".join(lines) + "\n"

def main() -> int:
    root = Path(__file__).resolve().parent.parent
    out_dir = root / "resources" / "home_backdrops"
    out_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    for theme_id in THEME_IDS:
        pal = _THEME_PRESETS.get(theme_id, _THEME_PRESETS["dark"])
        svg = _svg_for_theme(theme_id, pal)
        (out_dir / f"{theme_id}.svg").write_text(svg, encoding="utf-8")
        count += 1

    # Keep generic fallbacks in same illustration style.
    pal = _THEME_PRESETS.get("dark", {})
    (out_dir / "abstract.svg").write_text(_svg_for_theme("abstract", pal), encoding="utf-8")
    (out_dir / "tokyo.svg").write_text(_svg_for_theme("tokyo", _THEME_PRESETS.get("tokyo_night", pal)), encoding="utf-8")
    (out_dir / "neural.svg").write_text(_svg_for_theme("neural", _THEME_PRESETS.get("ai_neural", pal)), encoding="utf-8")
    print(f"Generated {count} theme backdrops in {out_dir}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
