"""Architectural boundary tests locking domain/ and application/ free of Qt and reverse deps."""

from __future__ import annotations

import ast
import io
import pathlib

import numpy as np
from PIL import Image

from application.services import model_cache_service
from application.services.editor_job import bgr_to_preview_bytes, bgr_to_rgb_bytes
from domain.use_cases import model_cache_paths

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _collect_top_imports(folder: pathlib.Path) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for p in sorted(folder.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    hits.append((p.relative_to(ROOT).as_posix(), node.lineno, alias.name))
            elif isinstance(node, ast.ImportFrom) and node.module:
                hits.append((p.relative_to(ROOT).as_posix(), node.lineno, node.module))
    return hits


def test_domain_and_application_have_zero_qt_or_ui_imports():
    forbidden = {"PySide6", "PyQt5", "PyQt6", "qfluentwidgets", "panels", "workers"}
    violations = [
        h
        for folder in (ROOT / "domain", ROOT / "application")
        for h in _collect_top_imports(folder)
        if h[2].split(".")[0] in forbidden
    ]
    assert violations == [], f"Forbidden UI/Qt imports found: {violations}"


def test_domain_has_zero_application_imports():
    violations = [
        h
        for h in _collect_top_imports(ROOT / "domain")
        if h[2].split(".")[0] == "application"
    ]
    assert violations == [], f"Reverse domain->application imports found: {violations}"


def test_editor_job_ui_agnostic_preview_bytes():
    bgr = np.zeros((12, 16, 3), dtype=np.uint8)
    bgr[:, :, 2] = 200  # red in BGR
    rgb_bytes, w, h, bpl = bgr_to_rgb_bytes(bgr)
    assert (w, h, bpl) == (16, 12, 48)
    assert len(rgb_bytes) == 16 * 12 * 3
    assert rgb_bytes[:3] == bytes([200, 0, 0])

    png_bytes = bgr_to_preview_bytes(bgr, ".png")
    assert png_bytes.startswith(b"\x89PNG")
    with Image.open(io.BytesIO(png_bytes)) as im:
        assert im.size == (16, 12)
        assert im.convert("RGB").getpixel((0, 0)) == (200, 0, 0)


def test_model_cache_dir_for_reexport_parity():
    assert model_cache_paths.model_cache_dir_for is model_cache_service.model_cache_dir_for
    assert (
        model_cache_paths.writable_hf_model_cache_dir
        is model_cache_service.writable_hf_model_cache_dir
    )
