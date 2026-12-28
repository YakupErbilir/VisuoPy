"""API tests for Phase 1 desktop shell endpoints: logs, explorer, and single-file mode."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

import backend_api.server as server_mod
from backend_api.server import create_app


def _wait_for_job(client: TestClient, job_id: str, timeout_s: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "failed", "cancelled"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_s}s")


def _make_sample_png(path: Path) -> Path:
    img = Image.new("RGB", (64, 48), color=(120, 150, 180))
    img.save(path, format="PNG")
    return path


def test_logs_startup_capture_and_clear(tmp_path: Path) -> None:
    app = create_app(cache_dir=tmp_path / "hf")
    client = TestClient(app)

    r0 = client.get("/api/logs")
    assert r0.status_code == 200
    body = r0.json()
    assert body["total"] >= 1
    assert any(entry["source"] == "sidecar" for entry in body["logs"])

    src = _make_sample_png(tmp_path / "stim.png")
    out_dir = tmp_path / "out_res"
    launch = client.post(
        "/api/jobs/resizer",
        json={
            "single_file": str(src),
            "output_dir": str(out_dir),
            "width": 32,
            "height": 32,
            "format": "PNG",
        },
    )
    assert launch.status_code == 200
    job = _wait_for_job(client, launch.json()["job_id"])
    assert job["status"] == "completed"

    r1 = client.get("/api/logs", params={"level": "success"})
    assert r1.status_code == 200
    logs = r1.json()["logs"]
    assert any(e["source"] == "resizer" and e["level"] == "success" for e in logs)

    cleared = client.delete("/api/logs")
    assert cleared.status_code == 200
    assert cleared.json()["ok"] is True
    assert cleared.json()["cleared"] >= 1

    r2 = client.get("/api/logs")
    assert r2.status_code == 200
    assert r2.json()["total"] == 0


def test_open_folder_validation_and_mocked_dispatch(tmp_path: Path, monkeypatch) -> None:
    app = create_app(cache_dir=tmp_path / "hf")
    client = TestClient(app)

    missing = client.post("/api/fs/open-folder", json={"path": str(tmp_path / "nope")})
    assert missing.status_code == 400

    called_with: list[str] = []

    def _fake_open(path_str: str) -> dict:
        called_with.append(path_str)
        return {"ok": True, "opened": path_str}

    monkeypatch.setattr(server_mod, "open_path_in_explorer", _fake_open)
    target = tmp_path / "existing_dir"
    target.mkdir()
    ok = client.post("/api/fs/open-folder", json={"path": str(target)})
    assert ok.status_code == 200
    assert ok.json() == {"ok": True, "opened": str(target)}
    assert called_with == [str(target)]


def test_single_file_mode_resizer_editor_analyzer_and_inspect(tmp_path: Path) -> None:
    app = create_app(cache_dir=tmp_path / "hf")
    client = TestClient(app)

    # Reject missing single_file when input_dir is empty
    bad = client.post(
        "/api/jobs/resizer",
        json={
            "input_dir": "",
            "single_file": str(tmp_path / "missing.png"),
            "output_dir": str(tmp_path / "bad_out"),
        },
    )
    assert bad.status_code == 400

    src = _make_sample_png(tmp_path / "one.png")
    insp = client.get("/api/fs/inspect", params={"path": str(src)})
    assert insp.status_code == 200
    assert insp.json()["exists"] is True
    assert insp.json()["is_file"] is True
    assert insp.json()["is_dir"] is False
    assert insp.json()["image_count"] == 1

    # Resizer single-file
    r_out = tmp_path / "r_out"
    rj = client.post(
        "/api/jobs/resizer",
        json={"single_file": str(src), "output_dir": str(r_out), "width": 32, "height": 24},
    )
    assert rj.status_code == 200
    r_done = _wait_for_job(client, rj.json()["job_id"])
    assert r_done["status"] == "completed"
    assert r_done["result"]["processed"] == 1
    assert (r_out / "one.png").is_file()

    # Editor single-file
    e_out = tmp_path / "e_out"
    ej = client.post(
        "/api/jobs/editor",
        json={
            "single_file": str(src),
            "output_dir": str(e_out),
            "do_grayscale": True,
        },
    )
    assert ej.status_code == 200
    e_done = _wait_for_job(client, ej.json()["job_id"])
    assert e_done["status"] == "completed"
    assert e_done["result"]["processed"] == 1
    assert (e_out / "one.png").is_file()

    # Analyzer single-file
    a_out = tmp_path / "a_out"
    aj = client.post(
        "/api/jobs/analyzer",
        json={
            "single_file": str(src),
            "output_dir": str(a_out),
            "metrics": ["mean_luminance", "rms_contrast"],
            "export_format": "csv",
        },
    )
    assert aj.status_code == 200
    a_done = _wait_for_job(client, aj.json()["job_id"])
    assert a_done["status"] == "completed"
    assert a_done["result"]["processed"] == 1
    assert len(a_done["result"]["preview_rows"]) == 1
