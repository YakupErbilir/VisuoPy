"""End-to-end tests for FastAPI batch worker endpoints."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend_api.batch_runners import _LiveThumbThrottler, _make_live_thumb_data_url
from backend_api.server import create_app


def _make_sample_images(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    # 1. RGBA PNG with transparent corner and red center
    rgba = np.zeros((48, 64, 4), dtype=np.uint8)
    rgba[8:40, 12:52] = (210, 40, 30, 255)
    Image.fromarray(rgba, mode="RGBA").save(folder / "1.png")

    # 2. Gradient RGB PNG
    x = np.linspace(20, 235, 64, dtype=np.uint8)
    grad = np.tile(x, (48, 1))
    rgb = np.stack([grad, grad[::-1], np.full_like(grad, 120)], axis=2)
    Image.fromarray(rgb, mode="RGB").save(folder / "2.png")


def _wait_job(client: TestClient, job_id: str, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        data = r.json()
        if data["status"] in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} timed out after {timeout}s")


def test_fs_inspect_endpoint(tmp_path: Path):
    in_dir = tmp_path / "imgs"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        ok = client.get("/api/fs/inspect", params={"path": str(in_dir)})
        assert ok.status_code == 200
        assert ok.json()["exists"] is True
        assert ok.json()["is_dir"] is True
        assert ok.json()["image_count"] == 2
        assert ok.json()["sample_files"] == ["1.png", "2.png"]

        miss = client.get("/api/fs/inspect", params={"path": str(tmp_path / "missing")})
        assert miss.status_code == 200
        assert miss.json()["exists"] is False
        assert miss.json()["image_count"] == 0


def test_resizer_rgba_to_jpeg_white_composite(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        resp = client.post(
            "/api/jobs/resizer",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "format": "JPEG",
                "width": 32,
                "height": 24,
                "resize_method": "stretch",
            },
        )
        assert resp.status_code == 200
        job = _wait_job(client, resp.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 2

        out_jpg = out_dir / "1.jpg"
        assert out_jpg.exists()
        with Image.open(out_jpg) as im:
            assert im.size == (32, 24)
            # Transparent top-left pixel must be flattened onto white
            px = im.convert("RGB").getpixel((0, 0))
            assert px[0] > 240 and px[1] > 240 and px[2] > 240


def test_renamer_dry_run_and_chained_live_rename(tmp_path: Path):
    in_dir = tmp_path / "ren"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        # 1. Dry-run preview does not touch disk
        dry = client.post(
            "/api/jobs/renamer",
            json={
                "input_dir": str(in_dir),
                "rules": [{"tip": "number", "val": "2"}],
                "separator": "_",
                "dry_run": True,
            },
        )
        assert dry.status_code == 200
        j_dry = _wait_job(client, dry.json()["job_id"])
        assert j_dry["status"] == "completed"
        assert j_dry["result"]["dry_run"] is True
        assert j_dry["result"]["preview"] == [
            {"old": "1.png", "new": "2.png"},
            {"old": "2.png", "new": "3.png"},
        ]
        assert (in_dir / "1.png").exists() and (in_dir / "2.png").exists()

        # 2. Live chained rename (1.png -> 2.png, 2.png -> 3.png) preserves both files
        live = client.post(
            "/api/jobs/renamer",
            json={
                "input_dir": str(in_dir),
                "rules": [{"tip": "number", "val": "2"}],
                "separator": "_",
                "dry_run": False,
            },
        )
        assert live.status_code == 200
        j_live = _wait_job(client, live.json()["job_id"])
        assert j_live["status"] == "completed"
        assert j_live["result"]["renamed"] == 2
        assert sorted(p.name for p in in_dir.iterdir()) == ["2.png", "3.png"]


def test_editor_batch_with_science_stack(tmp_path: Path):
    in_dir = tmp_path / "ed_in"
    out_dir = tmp_path / "ed_out"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        resp = client.post(
            "/api/jobs/editor",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "do_lum": True,
                "auto_lum": True,
                "do_gamma": True,
                "gamma_val": 1.2,
                "do_noise": True,
                "noise_intensity": 5.0,
            },
        )
        assert resp.status_code == 200
        job = _wait_job(client, resp.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 2
        assert (out_dir / "1.png").exists()
        assert (out_dir / "2.png").exists()


def test_analyzer_exports_and_enforces_ai_model_gate(tmp_path: Path):
    in_dir = tmp_path / "an_in"
    out_dir = tmp_path / "an_out"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        # AI metric requested without model installed -> HTTP 409 Conflict
        blocked = client.post(
            "/api/jobs/analyzer",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "metrics": ["mean_luminance", "scene_siglip"],
            },
        )
        assert blocked.status_code == 409
        assert "siglip" in blocked.json()["detail"]

        # Deterministic metrics succeed offline & write CSV + XLSX
        ok = client.post(
            "/api/jobs/analyzer",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "metrics": [
                    "mean_luminance",
                    "rms_contrast",
                    "sf_slope",
                    "laplacian_var",
                    "hue_sat",
                    "saliency",
                ],
                "export_format": "both",
            },
        )
        assert ok.status_code == 200
        job = _wait_job(client, ok.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 2
        assert len(job["result"]["preview_rows"]) == 2
        assert "Mean_Luminance" in job["result"]["columns"]
        assert "Saliency_Peak" in job["result"]["columns"]
        exports = [Path(p) for p in job["result"]["export_paths"]]
        assert len(exports) == 2
        assert all(p.exists() and p.stat().st_size > 0 for p in exports)


def test_hash_scan_detects_exact_duplicate(tmp_path: Path):
    in_dir = tmp_path / "hash_in"
    _make_sample_images(in_dir)
    shutil.copy2(in_dir / "1.png", in_dir / "1_copy.png")
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        resp = client.post("/api/jobs/hash", json={"input_dir": str(in_dir)})
        assert resp.status_code == 200
        job = _wait_job(client, resp.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["scanned"] == 3
        assert job["result"]["unique_count"] == 2
        assert job["result"]["duplicate_count"] == 1
        assert job["result"]["duplicates"][0]["file"] == "1_copy.png"
        assert job["result"]["duplicates"][0]["original"] == "1.png"


def test_scenario_three_step_chain_end_to_end(tmp_path: Path):
    in_dir = tmp_path / "sc_in"
    out_dir = tmp_path / "sc_out"
    _make_sample_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        resp = client.post(
            "/api/jobs/scenario",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "steps": [
                    {"tool": "resizer", "params": {"format": "PNG", "width": 32, "height": 32}},
                    {"tool": "editor", "params": {"do_lum": True, "lum_val": 50}},
                    {"tool": "analyzer", "params": {"export_format": "csv"}},
                ],
            },
        )
        assert resp.status_code == 200
        job = _wait_job(client, resp.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["ok"] is True
        assert len(job["result"]["step_results"]) == 3
        csv_files = list(out_dir.glob("analysis_*.csv"))
        assert len(csv_files) == 1
        # Temp staging folders must be cleaned up
        assert not any(p.name.startswith(".visuopy_scenario_tmp_") for p in out_dir.iterdir())


def test_live_thumb_helper_and_throttler():
    bgr = np.full((600, 800, 3), (40, 120, 210), dtype=np.uint8)
    thumb_bgr = _make_live_thumb_data_url(bgr)
    assert thumb_bgr is not None
    assert thumb_bgr.startswith("data:image/jpeg;base64,")
    assert len(thumb_bgr) < 30_000

    pil_rgba = Image.new("RGBA", (640, 480), (180, 60, 90, 255))
    thumb_pil = _make_live_thumb_data_url(pil_rgba)
    assert thumb_pil is not None
    assert thumb_pil.startswith("data:image/jpeg;base64,")
    assert len(thumb_pil) < 30_000

    throttler = _LiveThumbThrottler(min_interval_s=10.0)
    assert throttler.should_emit(0, 5) is True
    assert throttler.should_emit(1, 5) is False
    assert throttler.should_emit(2, 5) is False
    assert throttler.should_emit(4, 5) is True
