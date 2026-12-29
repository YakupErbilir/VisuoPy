"""Phase 5 API tests: Morph Studio parity and Settings backup/preferences."""

from __future__ import annotations

import base64
import io
import time
import zipfile
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend_api.server import create_app
from utils.config_manager import ConfigManager


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    app = create_app(cache_dir=tmp_path / "hf_cache")
    return TestClient(app)


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200
        data = res.json()
        if data["status"] in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not complete within {timeout}s")


def _write_test_img(path: Path, color: tuple[int, int, int], size: tuple[int, int] = (96, 96)) -> None:
    arr = np.full((size[1], size[0], 3), color, dtype=np.uint8)
    Image.fromarray(arr).save(path)


def test_morph_landmarks_preview_static_and_dynamic_gif_mp4(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    src_a = tmp_path / "a.png"
    src_b = tmp_path / "b.png"
    _write_test_img(src_a, (220, 60, 40))
    _write_test_img(src_b, (40, 180, 220))

    lm_res = client.post(
        "/api/morph/landmarks",
        json={"source_a": str(src_a), "source_b": str(src_b), "engine": "grid"},
    )
    assert lm_res.status_code == 200
    lm = lm_res.json()
    assert lm["image_a_data_url"].startswith("data:image/png;base64,")
    assert lm["image_b_data_url"].startswith("data:image/png;base64,")
    assert len(lm["points_a"]) >= 4
    assert len(lm["points_b"]) == len(lm["points_a"])

    prev_res = client.post(
        "/api/preview/morph",
        json={
            "source_a": str(src_a),
            "source_b": str(src_b),
            "alpha": 0.5,
            "engine": "grid",
            "manual_points_a": lm["points_a"],
            "manual_points_b": lm["points_b"],
            "manual_points_space": [lm["width"], lm["height"]],
        },
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["frame_data_url"].startswith("data:image/png;base64,")

    # Static sequence
    static_out = tmp_path / "out_static"
    st_launch = client.post(
        "/api/jobs/morph",
        json={
            "source_a": str(src_a),
            "source_b": str(src_b),
            "output_dir": str(static_out),
            "mode": "static",
            "steps": 3,
            "engine": "grid",
        },
    )
    assert st_launch.status_code == 200
    st_done = _wait_for_job(client, st_launch.json()["job_id"])
    assert st_done["status"] == "completed"
    assert len(list(static_out.glob("morph_*.png"))) == 3
    assert (static_out / "morph_metadata.json").is_file()

    # Dynamic GIF with ping-pong
    gif_out = tmp_path / "out_gif"
    gif_launch = client.post(
        "/api/jobs/morph",
        json={
            "source_a": str(src_a),
            "source_b": str(src_b),
            "output_dir": str(gif_out),
            "mode": "dynamic",
            "output_format": "gif",
            "fps": 10,
            "duration_ms": 300,
            "ping_pong": True,
            "engine": "grid",
        },
    )
    assert gif_launch.status_code == 200
    gif_done = _wait_for_job(client, gif_launch.json()["job_id"])
    assert gif_done["status"] == "completed"
    gif_file = gif_out / "dynamic_morph.gif"
    assert gif_file.is_file() and gif_file.stat().st_size > 0
    assert (gif_out / "morph_metadata.json").is_file()

    # Dynamic MP4
    mp4_out = tmp_path / "out_mp4"
    mp4_launch = client.post(
        "/api/jobs/morph",
        json={
            "source_a": str(src_a),
            "source_b": str(src_b),
            "output_dir": str(mp4_out),
            "mode": "dynamic",
            "output_format": "mp4",
            "fps": 10,
            "duration_ms": 300,
            "engine": "grid",
        },
    )
    assert mp4_launch.status_code == 200
    mp4_done = _wait_for_job(client, mp4_launch.json()["job_id"])
    assert mp4_done["status"] == "completed"
    mp4_file = mp4_out / "dynamic_morph.mp4"
    assert mp4_file.is_file() and mp4_file.stat().st_size > 0


def test_settings_preferences_json_and_zip_backup_restore(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    defaults = client.get("/api/settings")
    assert defaults.status_code == 200
    def_prefs = defaults.json()["preferences"]
    assert def_prefs["accent_preset"] == "iris"
    assert def_prefs["surface_style"] == "glass"
    assert def_prefs["corner_radius"] == "balanced"
    assert def_prefs["icon_style"] == "chromatic"
    assert def_prefs["glow_intensity"] == "subtle"
    assert def_prefs["ambient_fx"] == "both"

    upd = client.put(
        "/api/settings",
        json={
            "preferences": {
                "startup_panel": "morph",
                "density": "compact",
                "toast_duration_ms": 6000,
                "accent_preset": "cobalt",
                "surface_style": "liquid",
                "corner_radius": "soft",
                "icon_style": "mono",
                "glow_intensity": "vivid",
                "ambient_fx": "synaptic",
                "keybindings": {"command_palette": "Ctrl+P"},
            }
        },
    )
    assert upd.status_code == 200
    s = upd.json()
    assert s["preferences"]["startup_panel"] == "morph"
    assert s["preferences"]["density"] == "compact"
    assert s["preferences"]["toast_duration_ms"] == 6000
    assert s["preferences"]["accent_preset"] == "cobalt"
    assert s["preferences"]["surface_style"] == "liquid"
    assert s["preferences"]["corner_radius"] == "soft"
    assert s["preferences"]["icon_style"] == "mono"
    assert s["preferences"]["glow_intensity"] == "vivid"
    assert s["preferences"]["ambient_fx"] == "synaptic"
    assert s["preferences"]["keybindings"]["command_palette"] == "Ctrl+P"
    assert "config_dir" in s["directories"]

    # JSON export & import roundtrip
    exported = client.get("/api/settings/export-json")
    assert exported.status_code == 200
    snapshot = exported.json()["config"]

    mut = client.put("/api/settings", json={"preferences": {"density": "comfortable"}})
    assert mut.json()["preferences"]["density"] == "comfortable"

    imp = client.post("/api/settings/import-json", json={"config": snapshot})
    assert imp.status_code == 200
    assert imp.json()["preferences"]["density"] == "compact"

    # ZIP backup download
    bk = client.get("/api/settings/backup-zip")
    assert bk.status_code == 200
    assert bk.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(bk.content), "r") as zf:
        names = zf.namelist()
    assert any(n.startswith("config/") for n in names)

    # Zip Slip rejection
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w") as zf:
        zf.writestr("../evil.txt", "boom")
    evil_b64 = base64.b64encode(evil_buf.getvalue()).decode("ascii")
    bad = client.post("/api/settings/restore-zip", json={"zip_base64": evil_b64})
    assert bad.status_code == 400

    # Valid restore roundtrip
    client.put("/api/settings", json={"preferences": {"startup_panel": "hash"}})
    good_b64 = base64.b64encode(bk.content).decode("ascii")
    rest = client.post("/api/settings/restore-zip", json={"zip_base64": good_b64})
    assert rest.status_code == 200
    assert rest.json()["settings"]["preferences"]["startup_panel"] == "morph"

    # Clear temp cache endpoint
    clr = client.post("/api/settings/clear-temp-cache")
    assert clr.status_code == 200
    assert clr.json()["ok"] is True


def test_scenario_model_gating_and_stop_on_error(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _write_test_img(in_dir / "cat_01.png", (120, 140, 160))

    # IQE step with missing aura_sr -> 409
    r_iqe = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "steps": [{"tool": "image_quality_enhancer", "params": {"model_key": "aura_sr"}}],
        },
    )
    assert r_iqe.status_code == 409

    # AI Classification rules mode does NOT require SigLIP -> 200 and completes
    r_rules = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "steps": [
                {
                    "tool": "ai_classification",
                    "params": {"method": "rule", "rule_lines": "cat => felines", "dry_run": True},
                }
            ],
        },
    )
    assert r_rules.status_code == 200
    done = _wait_for_job(client, r_rules.json()["job_id"])
    assert done["status"] == "completed"
    assert done["result"]["step_results"][0]["result"]["mode"] == "rules"
    assert done["result"]["step_results"][0]["result"]["counts_by_label"].get("felines") == 1

    # AI Classification method='ai' (and legacy mode='ai') requires SigLIP -> 409
    r_ai = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "steps": [{"tool": "ai_classification", "params": {"method": "ai", "ai_labels": "cat,dog"}}],
        },
    )
    assert r_ai.status_code == 409

    r_ai_legacy = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "steps": [{"tool": "ai_classification", "params": {"mode": "ai", "ai_labels": "cat,dog"}}],
        },
    )
    assert r_ai_legacy.status_code == 409

    # stop_on_error=True vs False using a failing analyzer step (monkeypatched exception)
    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom step")

    monkeypatch.setattr("backend_api.batch_runners.run_analyzer_job", _boom)

    r_stop = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "stop_on_error": True,
            "steps": [
                {"tool": "analyzer", "params": {}},
                {"tool": "resizer", "params": {"format": "PNG", "width": 32, "height": 32}},
            ],
        },
    )
    assert r_stop.status_code == 200
    d_stop = _wait_for_job(client, r_stop.json()["job_id"])
    assert d_stop["status"] == "failed"
    assert d_stop["result"]["stopped_on_error"] is True
    assert len(d_stop["result"]["step_results"]) == 1

    r_cont = client.post(
        "/api/jobs/scenario",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "stop_on_error": False,
            "steps": [
                {"tool": "analyzer", "params": {}},
                {"tool": "resizer", "params": {"format": "PNG", "width": 32, "height": 32}},
            ],
        },
    )
    assert r_cont.status_code == 200
    d_cont = _wait_for_job(client, r_cont.json()["job_id"])
    assert d_cont["status"] == "completed"
    assert d_cont["result"]["ok"] is False
    assert len(d_cont["result"]["step_results"]) == 2
    assert len(d_cont["result"]["step_errors"]) == 1

