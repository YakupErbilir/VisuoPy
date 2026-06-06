"""
SVG stroke icons (COLOR placeholder) shared by nav rail, mode toggle, browse buttons, presets.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

def _package_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent

def _svg_path(stem: str, catalog: str) -> Path | None:
    """catalog: 'nav' → resources/nav_icons, 'ui' → resources/ui_icons; cross-fallback."""
    root = _package_root() / "resources"
    primary = root / ("nav_icons" if catalog == "nav" else "ui_icons") / f"{stem}.svg"
    if primary.is_file():
        return primary
    fallback = root / ("ui_icons" if catalog == "nav" else "nav_icons") / f"{stem}.svg"
    return fallback if fallback.is_file() else None

def render_svg_icon(
    stem: str,
    color_hex: str,
    size: int = 22,
    *,
    catalog: str = "ui",
) -> QPixmap:
    """Render ``stem``.svg with ``COLOR`` replaced by ``color_hex``."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    path = _svg_path(stem, catalog)
    if path is None:
        return pm
    try:
        from PySide6.QtSvg import QSvgRenderer
    except ImportError:
        return pm
    data = path.read_text(encoding="utf-8").replace("COLOR", color_hex)
    if catalog == "nav":
        data = _normalize_nav_svg_style(data)
    renderer = QSvgRenderer(QByteArray(data.encode("utf-8")))
    if not renderer.isValid():
        return pm
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()
    return pm

def _normalize_nav_svg_style(svg_text: str) -> str:
    """
    Enforce a consistent premium stroke style for nav icons
    without rewriting each SVG file one by one.
    """
    out = re.sub(r'stroke-width="[^"]*"', 'stroke-width="2.5"', svg_text)
    out = re.sub(r'stroke-linecap="[^"]*"', 'stroke-linecap="round"', out)
    out = re.sub(r'stroke-linejoin="[^"]*"', 'stroke-linejoin="round"', out)
    return out

def qicon_svg(
    stem: str,
    color_hex: str,
    size: int = 22,
    *,
    catalog: str = "ui",
) -> QIcon:
    return QIcon(render_svg_icon(stem, color_hex, size, catalog=catalog))

def render_svg_pixmap_raw(
    stem: str,
    width: int,
    height: int,
    *,
    catalog: str = "ui",
) -> QPixmap:
    """Render ``stem``.svg as-is (no ``COLOR`` substitution). For assets with own fills/gradients."""
    pm = QPixmap(width, height)
    pm.fill(Qt.GlobalColor.transparent)
    path = _svg_path(stem, catalog)
    if path is None:
        return pm
    try:
        from PySide6.QtSvg import QSvgRenderer
    except ImportError:
        return pm
    renderer = QSvgRenderer(str(path))
    if not renderer.isValid():
        return pm
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    return pm
