"""Tests for browse endpoint, Smart Studio, IQE, AI Classification, and Morph runners."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend_api.server import create_app


def _make_images(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    red = np.zeros((48, 48, 3), dtype=np.uint8)
    red[:, :] = (220, 40, 40)
    Image.fromarray(red, mode="RGB").save(folder / "red_01.png")

    blue = np.zeros((48, 48, 3), dtype=np.uint8)
    blue[:, :] = (40, 60, 220)
    Image.fromarray(blue, mode="RGB").save(folder / "blue_02.png")


def _wait_job(client: TestClient, job_id: str, timeout: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        data = r.json()
        if data["status"] in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not complete within {timeout}s")


def test_fs_browse_endpoint(tmp_path: Path):
    sub = tmp_path / "dataset_a"
    _make_images(sub)
    (tmp_path / "empty_sub").mkdir()
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        r = client.get("/api/fs/browse", params={"path": str(tmp_path)})
        assert r.status_code == 200
        data = r.json()
        assert data["path"] == str(tmp_path)
        dir_names = {d["name"] for d in data["dirs"]}
        assert "dataset_a" in dir_names and "empty_sub" in dir_names

        r_sub = client.get("/api/fs/browse", params={"path": str(sub)})
        assert r_sub.status_code == 200
        assert r_sub.json()["image_count"] == 2
        assert {f["name"] for f in r_sub.json()["files"]} == {"red_01.png", "blue_02.png"}


def test_smart_studio_gates_bg_remove_and_runs_canvas_fit_offline(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    _make_images(in_dir)
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        # BG remove without installed model -> 409
        blocked = client.post(
            "/api/jobs/smart-studio",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "enable_bg_remove": True,
                "bg_model_key": "birefnet_general",
            },
        )
        assert blocked.status_code == 409
        assert "birefnet_general" in blocked.json()["detail"]

        # Canvas fit alone works completely offline
        ok = client.post(
            "/api/jobs/smart-studio",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "enable_bg_remove": False,
                "enable_canvas_fit": True,
                "canvas_width": 64,
                "canvas_height": 64,
                "bg_color_hex": "#112233",
                "output_format": "PNG",
            },
        )
        assert ok.status_code == 200
        job = _wait_job(client, ok.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 2
        with Image.open(out_dir / "red_01.png") as im:
            assert im.size == (64, 64)


def test_iqe_enforces_model_gate(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    _make_images(in_dir)
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        blocked = client.post(
            "/api/jobs/iqe",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "model_key": "restormer",
            },
        )
        assert blocked.status_code == 409
        assert "restormer" in blocked.json()["detail"]


def test_ai_classification_rules_and_ai_gate(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    _make_images(in_dir)
    app = create_app(cache_dir=tmp_path / "empty_cache")

    with TestClient(app) as client:
        # AI mode gated when siglip missing -> 409
        blocked = client.post(
            "/api/jobs/ai-classification",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "mode": "ai",
                "ai_labels": "red, blue",
            },
        )
        assert blocked.status_code == 409
        assert "siglip" in blocked.json()["detail"]

        # Rules mode runs offline and sanitizes Windows reserved folder name CON -> CON_
        ok = client.post(
            "/api/jobs/ai-classification",
            json={
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "mode": "rules",
                "rules_text": "red => red_stim\nblue => CON",
                "operation": "copy",
                "dry_run": False,
            },
        )
        assert ok.status_code == 200
        job = _wait_job(client, ok.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 2
        assert job["result"]["counts_by_label"] == {"red_stim": 1, "CON_": 1}
        assert (out_dir / "red_stim" / "red_01.png").exists()
        assert (out_dir / "CON_" / "blue_02.png").exists()


def test_morph_sequence_non_face_fallback_grid(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "morph_out"
    _make_images(in_dir)
    app = create_app(cache_dir=tmp_path / "cache")

    with TestClient(app) as client:
        resp = client.post(
            "/api/jobs/morph",
            json={
                "source_a": str(in_dir / "red_01.png"),
                "source_b": str(in_dir / "blue_02.png"),
                "output_dir": str(out_dir),
                "steps": 3,
                "easing": "linear",
                "fit_mode": "match_a",
            },
        )
        assert resp.status_code == 200
        job = _wait_job(client, resp.json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["processed"] == 3
        for i in range(3):
            p = out_dir / f"morph_{i:03d}.png"
            assert p.exists()
            with Image.open(p) as im:
                assert im.size == (48, 48)
