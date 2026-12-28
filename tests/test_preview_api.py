"""Tests for live optical Before/After preview endpoints."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend_api.server import create_app


def _write_sample(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    arr = np.zeros((64, 80, 3), dtype=np.uint8)
    arr[:, :40] = (90, 40, 40)
    arr[:, 40:] = (40, 110, 160)
    p = folder / "sample.png"
    Image.fromarray(arr, mode="RGB").save(p)
    return p


def test_editor_preview_shifts_luminance_and_returns_data_urls(tmp_path: Path):
    in_dir = tmp_path / "in"
    _write_sample(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        ok = client.post(
            "/api/preview/editor",
            json={
                "input_dir": str(in_dir),
                "do_lum": True,
                "auto_lum": False,
                "lum_val": 70.0,
                "do_grayscale": True,
            },
        )
        assert ok.status_code == 200
        d = ok.json()
        assert d["before_data_url"].startswith("data:image/png;base64,")
        assert d["after_data_url"].startswith("data:image/png;base64,")
        assert d["after_stats"]["mean_l_star"] > d["before_stats"]["mean_l_star"]

        missing = client.post(
            "/api/preview/editor",
            json={"image_path": str(tmp_path / "nope.png")},
        )
        assert missing.status_code == 400


def test_smart_studio_preview_gates_bg_remove_and_renders_canvas_fit(tmp_path: Path):
    in_dir = tmp_path / "in"
    sample = _write_sample(in_dir)
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        blocked = client.post(
            "/api/preview/smart-studio",
            json={
                "image_path": str(sample),
                "enable_bg_remove": True,
                "bg_model_key": "birefnet_general",
            },
        )
        assert blocked.status_code == 409

        ok = client.post(
            "/api/preview/smart-studio",
            json={
                "image_path": str(sample),
                "enable_bg_remove": False,
                "enable_canvas_fit": True,
                "canvas_width": 96,
                "canvas_height": 96,
                "bg_color_hex": "#223344",
            },
        )
        assert ok.status_code == 200
        d = ok.json()
        assert d["after_width"] == 96
        assert d["after_height"] == 96
        assert d["before_data_url"].startswith("data:image/png;base64,")
        assert d["after_data_url"].startswith("data:image/png;base64,")
