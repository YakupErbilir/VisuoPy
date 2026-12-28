"""Tests for gap-closure APIs: Presets/Scenarios CRUD, Mask Inpainting, Extended Calculator, Editor RGB/Padding."""

from __future__ import annotations

import base64
import io
import uuid
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend_api.server import create_app


def _make_sample_png(path: Path) -> Path:
    arr = np.full((64, 64, 3), (60, 100, 140), dtype=np.uint8)
    arr[20:44, 20:44] = (230, 50, 50)
    Image.fromarray(arr, mode="RGB").save(path)
    return path


def _make_mask_data_url() -> str:
    mask = Image.new("L", (64, 64), 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle([22, 22, 42, 42], fill=255)
    buf = io.BytesIO()
    mask.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_presets_and_scenarios_crud_lifecycle(tmp_path: Path, monkeypatch):
    from utils.config_manager import ConfigManager

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    old_inst = ConfigManager._instance
    ConfigManager._instance = None
    try:
        app = create_app(cache_dir=tmp_path / "cache")
        tag = uuid.uuid4().hex[:8]
        preset_name = f"__pytest_preset_{tag}"
        scenario_name = f"__pytest_scenario_{tag}"

        with TestClient(app) as client:
            # Presets Save -> Get -> Delete
            sv = client.post(
                "/api/presets/editor",
                json={"name": preset_name, "params": {"do_lum": True, "lum_val": 55}},
            )
            assert sv.status_code == 200
            assert preset_name in sv.json()["presets"]

            dl = client.delete(f"/api/presets/editor/{preset_name}")
            assert dl.status_code == 200
            assert preset_name not in dl.json()["presets"]

            # Scenarios Save -> List -> Delete
            sc_sv = client.post(
                "/api/scenarios",
                json={
                    "name": scenario_name,
                    "steps": [{"tool": "resizer", "params": {"format": "PNG"}}],
                    "in_dir": str(tmp_path / "in"),
                    "out_dir": str(tmp_path / "out"),
                },
            )
            assert sc_sv.status_code == 200
            assert any(s.get("name") == scenario_name for s in sc_sv.json()["scenarios"])

            sc_list = client.get("/api/scenarios")
            assert sc_list.status_code == 200
            assert any(s.get("name") == scenario_name for s in sc_list.json()["scenarios"])

            sc_del = client.delete(f"/api/scenarios/{scenario_name}")
            assert sc_del.status_code == 200
            assert not any(s.get("name") == scenario_name for s in sc_del.json()["scenarios"])
    finally:
        ConfigManager._instance = old_inst


def test_smart_studio_inpaint_mask_offline_and_lama_gate(tmp_path: Path):
    sample = _make_sample_png(tmp_path / "sample.png")
    mask_url = _make_mask_data_url()
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        # LaMa without weights -> 409
        blocked = client.post(
            "/api/preview/smart-studio",
            json={
                "image_path": str(sample),
                "enable_bg_remove": False,
                "enable_inpaint": True,
                "inpaint_mode": "lama_ai",
                "mask_data_url": mask_url,
            },
        )
        assert blocked.status_code == 409
        assert "lama_ai" in blocked.json()["detail"]

        # OpenCV Telea runs offline with binary PNG mask
        ok = client.post(
            "/api/preview/smart-studio",
            json={
                "image_path": str(sample),
                "enable_bg_remove": False,
                "enable_canvas_fit": False,
                "enable_inpaint": True,
                "inpaint_mode": "opencv_telea",
                "inpaint_radius": 5,
                "mask_data_url": mask_url,
            },
        )
        assert ok.status_code == 200
        assert ok.json()["after_data_url"].startswith("data:image/png;base64,")


def test_calculator_extended_endpoints(tmp_path: Path):
    app = create_app(cache_dir=tmp_path / "cache")
    with TestClient(app) as client:
        disp = client.get("/api/calculator/display")
        assert disp.status_code == 200
        assert disp.json()["width_px"] > 0

        mic = client.post(
            "/api/calculator/contrast",
            json={"lum_max": 100, "lum_min": 20, "contrast_type": "michelson"},
        )
        assert mic.status_code == 200
        assert 0.66 < mic.json()["outputs"]["contrast"] < 0.67

        web = client.post(
            "/api/calculator/contrast",
            json={"lum_max": 120, "lum_min": 100, "contrast_type": "weber", "lum_background": 100},
        )
        assert web.status_code == 200
        assert web.json()["outputs"]["contrast"] == 0.2

        amb = client.post(
            "/api/calculator/ambient",
            json={"ambient_lux": 100, "screen_max_nits": 250, "desired_contrast": 0.9},
        )
        assert amb.status_code == 200
        assert 0.0 <= amb.json()["outputs"]["achievable_contrast"] <= 1.0

        lut = client.post(
            "/api/calculator/gamma-lut",
            json={"levels": 256, "display_gamma": 2.2, "bit_depth": 8},
        )
        assert lut.status_code == 200
        vals = lut.json()["outputs"]["lut_values"]
        assert len(vals) == 256
        assert min(vals) == 0 and max(vals) == 255


def test_editor_preview_rgb_and_padding(tmp_path: Path):
    sample = _make_sample_png(tmp_path / "ed.png")
    app = create_app(cache_dir=tmp_path / "cache")
    with TestClient(app) as client:
        resp = client.post(
            "/api/preview/editor",
            json={
                "image_path": str(sample),
                "do_rgb": True,
                "r_val": 30,
                "do_padding": True,
                "pad_width": 128,
                "pad_height": 128,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["width"] == 128
        assert resp.json()["height"] == 128
