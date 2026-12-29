"""Tests for the single-source AI model catalog and FastAPI sidecar."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend_api.server import create_app
from domain.use_cases.model_cache_paths import model_cache_dir_for
from domain.use_cases.model_catalog import (
    check_feature_model_readiness,
    get_model_catalog_with_status,
    get_model_entry,
    get_panel_model_requirements,
    list_model_catalog,
)


def _write_fake_safetensors(cache_root: Path, model_id: str, size_bytes: int = 2048) -> Path:
    repo_dir = model_cache_dir_for(model_id, cache_dir=cache_root)
    snap_dir = repo_dir / "snapshots" / "rev_test"
    snap_dir.mkdir(parents=True, exist_ok=True)
    weights = snap_dir / "model.safetensors"
    weights.write_bytes(b"\x01" * size_bytes)
    return weights


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_catalog_contains_all_17_permissive_models_and_metadata():
    entries = list_model_catalog()
    assert len(entries) == 17
    keys = {e.key for e in entries}
    assert len(keys) == 17

    for e in entries:
        assert e.display_name.strip()
        assert e.model_id.strip()
        assert e.purpose_tr.strip()
        assert e.purpose_en.strip()
        assert e.approx_size_mb > 0
        assert e.license.strip()
        assert e.commercial_ok is True
        assert len(e.used_in_panels) >= 1

    # Removed / consolidated legacy keys must not appear in catalog
    for removed in ("rmbg_1_4", "inspyrenet", "u2net", "aura_sr", "fftformer", "blip"):
        assert get_model_entry(removed) is None

    siglip = get_model_entry("siglip")
    assert siglip is not None
    assert "analyzer" in siglip.used_in_panels
    assert "ai_classification" in siglip.used_in_panels

    emotic = get_model_entry("emotic")
    assert emotic is not None
    assert emotic.direct_url.startswith("https://")
    assert emotic.direct_filename == "enet_b0_8_va_mtl.onnx"

    florence = get_model_entry("florence2")
    assert florence is not None
    assert "analyzer.caption_florence2" in florence.used_in_features
    assert "analyzer.ocr_florence2" in florence.used_in_features
    assert "analyzer.spatial_florence2" in florence.used_in_features


def test_catalog_readiness_detects_empty_partial_and_valid_artifacts(tmp_path: Path):
    # Empty cache -> all missing
    catalog_empty = get_model_catalog_with_status(cache_dir=tmp_path)
    assert all(not item["installed"] for item in catalog_empty)

    siglip_readiness = check_feature_model_readiness("analyzer.scene_siglip", cache_dir=tmp_path)
    assert siglip_readiness["requires_model"] is True
    assert siglip_readiness["ready"] is False
    assert siglip_readiness["missing_models"] == ["siglip"]

    # Non-AI feature is always ready
    lum_readiness = check_feature_model_readiness("analyzer.mean_luminance", cache_dir=tmp_path)
    assert lum_readiness["requires_model"] is False
    assert lum_readiness["ready"] is True

    # Too-small / incomplete artifact must NOT unlock the gate
    siglip_entry = get_model_entry("siglip")
    assert siglip_entry is not None
    _write_fake_safetensors(tmp_path, siglip_entry.model_id, size_bytes=256)
    assert check_feature_model_readiness("analyzer.scene_siglip", cache_dir=tmp_path)["ready"] is False

    # Valid (>1024 B) artifact unlocks BOTH analyzer & ai_classification
    _write_fake_safetensors(tmp_path, siglip_entry.model_id, size_bytes=2048)
    assert check_feature_model_readiness("analyzer.scene_siglip", cache_dir=tmp_path)["ready"] is True
    assert check_feature_model_readiness("ai_classification.method_ai", cache_dir=tmp_path)["ready"] is True

    panel_req = get_panel_model_requirements("analyzer", cache_dir=tmp_path)
    assert panel_req["models_installed"] == 1
    assert panel_req["any_installed"] is True
    assert panel_req["all_installed"] is False


def test_api_endpoints_health_models_scenario_and_calculator(tmp_path: Path):
    app = create_app(cache_dir=tmp_path)
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["models_total"] == 17
        assert h.json()["models_installed"] == 0

        models_resp = client.get("/api/models")
        assert models_resp.status_code == 200
        assert models_resp.json()["total"] == 17

        studio_resp = client.get("/api/models/panel/smart_studio")
        assert studio_resp.status_code == 200
        assert studio_resp.json()["panel_key"] == "smart_studio"
        assert studio_resp.json()["models_total"] == 4

        ready_resp = client.get("/api/models/readiness", params={"feature_id": "analyzer.scene_siglip"})
        assert ready_resp.status_code == 200
        assert ready_resp.json()["ready"] is False

        # Scenario validation rejects renamer Excel mode (rename_mode=1)
        val_resp = client.post(
            "/api/scenario/validate",
            json={"steps": [{"tool": "renamer", "params": {"rename_mode": 1}}]},
        )
        assert val_resp.status_code == 200
        assert val_resp.json()["ok"] is False
        assert len(val_resp.json()["errors"]) >= 1

        # Calculator PPD
        ppd_resp = client.post(
            "/api/calculator/ppd",
            json={"screen_width_px": 1920, "screen_width_cm": 53.0, "distance_cm": 60.0},
        )
        assert ppd_resp.status_code == 200
        assert ppd_resp.json()["outputs"]["ppd"] > 30

        # Calculator Frame Info
        fi_resp = client.post(
            "/api/calculator/frame-info",
            json={"refresh_rate_hz": 120.0, "desired_duration_ms": 50.0},
        )
        assert fi_resp.status_code == 200
        assert fi_resp.json()["outputs"]["nearest_frames"] == 6

        # Calculator Lag with exact refresh rate (160Hz -> half frame 3.125ms vs 8.33ms)
        lag_60 = client.post("/api/calculator/lag", json={"vsync": True, "dual_monitor": False})
        lag_160 = client.post(
            "/api/calculator/lag",
            json={"vsync": True, "dual_monitor": False, "refresh_rate_hz": 160.0},
        )
        assert lag_60.status_code == 200 and lag_160.status_code == 200
        assert lag_160.json()["outputs"]["estimated_lag_ms"] < lag_60.json()["outputs"]["estimated_lag_ms"]


def test_api_download_lifecycle_websocket_and_delete(tmp_path: Path):
    def fake_downloader(model_id: str) -> str:
        weights = _write_fake_safetensors(tmp_path, model_id, size_bytes=4096)
        return str(weights.parent)

    app = create_app(cache_dir=tmp_path, model_downloader=fake_downloader)
    with TestClient(app) as client:
        # Bad key validation
        assert client.post("/api/models/download", json={"keys": ["does_not_exist"]}).status_code == 400
        assert client.delete("/api/models/does_not_exist/cache").status_code == 404

        # Start download
        dl = client.post("/api/models/download", json={"keys": ["siglip"]})
        assert dl.status_code == 200
        job_id = dl.json()["job_id"]

        # Stream progress via WebSocket until terminal state
        messages = []
        with client.websocket_connect(f"/ws/jobs/{job_id}") as ws:
            while True:
                msg = ws.receive_json()
                messages.append(msg)
                if msg.get("status") in {"completed", "failed", "cancelled"}:
                    break
        assert messages[-1]["status"] == "completed"

        # Double-check via REST snapshot
        final_job = _wait_for_job(client, job_id)
        assert final_job["status"] == "completed"
        assert final_job["result"]["loaded_keys"] == ["siglip"]

        # Gate flips Ready -> True
        r_after = client.get("/api/models/readiness", params={"feature_id": "analyzer.scene_siglip"})
        assert r_after.json()["ready"] is True
        r_cls = client.get("/api/models/readiness", params={"feature_id": "ai_classification.method_ai"})
        assert r_cls.json()["ready"] is True

        # Delete cache -> gate flips back to False
        del_resp = client.delete("/api/models/siglip/cache")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted_files"] >= 1

        r_deleted = client.get("/api/models/readiness", params={"feature_id": "analyzer.scene_siglip"})
        assert r_deleted.json()["ready"] is False
