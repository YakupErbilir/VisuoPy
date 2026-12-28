"""Tests for Python Lab isolated execution, Script Library CRUD, and security gating."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend_api.server import create_app
from utils.config_manager import ConfigManager


def _make_client(tmp_path: Path, monkeypatch, *, allow_python_lab: bool = True) -> TestClient:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    app = create_app(cache_dir=tmp_path / "hf_cache", allow_python_lab=allow_python_lab)
    return TestClient(app)


def _wait_job(client: TestClient, job_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        data = r.json()
        if data["status"] in {"completed", "failed", "cancelled"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_python_lab_templates_and_library_crud(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    st = client.get("/api/python-lab/status")
    assert st.status_code == 200
    assert st.json()["enabled"] is True

    tpl = client.get("/api/python-lab/templates")
    assert tpl.status_code == 200
    assert len(tpl.json()["templates"]) >= 5

    # Create
    created = client.post(
        "/api/python-lab/scripts",
        json={
            "name": "L* Kontrol",
            "description": "Örnek test betiği",
            "category": "analysis",
            "tags": ["lum", "csv"],
            "code": "print('merhaba')",
        },
    )
    assert created.status_code == 200
    sc = created.json()["script"]
    sid = sc["id"]
    assert sc["name"] == "L* Kontrol"

    # Update existing by id
    upd = client.post(
        "/api/python-lab/scripts",
        json={
            "id": sid,
            "name": "L* Kontrol v2",
            "code": "print('guncel')",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["script"]["id"] == sid
    assert upd.json()["script"]["name"] == "L* Kontrol v2"

    lst = client.get("/api/python-lab/scripts")
    assert lst.status_code == 200
    assert len(lst.json()["scripts"]) == 1

    # Delete
    d = client.delete(f"/api/python-lab/scripts/{sid}")
    assert d.status_code == 200
    assert len(d.json()["scripts"]) == 0


def test_python_lab_runs_suite_sdk_end_to_end(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    Image.fromarray(np.full((64, 64, 3), (90, 140, 200), dtype=np.uint8)).save(in_dir / "s1.png")

    code = """
rows = []
for i, p in enumerate(files):
    img = suite.load(p)
    ed = suite.edit(img, do_lum=True, auto_lum=False, lum_val=55)
    st = suite.analyze(ed, ["luminance", "rms_contrast"])
    suite.save(ed, f"{p.stem}_ed.png")
    suite.show(ed, title="preview_ed")
    rows.append({"file": p.name, **st})
    suite.progress(i + 1, len(files), p.name)
suite.save_table(rows, "summary.csv")
print("OK_COUNT", len(rows))
"""
    r = client.post(
        "/api/jobs/python-lab",
        json={
            "code": code,
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "script_name": "E2E",
        },
    )
    assert r.status_code == 200
    done = _wait_job(client, r.json()["job_id"], timeout=30.0)
    assert done["status"] == "completed", done
    res = done["result"]
    assert "OK_COUNT 1" in res["stdout"]
    assert len(res["images"]) == 1
    assert res["images"][0]["data_url"].startswith("data:image/png;base64,")
    assert len(res["tables"]) == 1
    assert res["tables"][0]["total_rows"] == 1
    assert (out_dir / "s1_ed.png").is_file()
    assert (out_dir / "summary.csv").is_file()


def test_python_lab_captures_error_and_cancel(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    # Error capture
    r_err = client.post(
        "/api/jobs/python-lab",
        json={"code": "raise ValueError('kasitli hata')"},
    )
    assert r_err.status_code == 200
    d_err = _wait_job(client, r_err.json()["job_id"])
    assert d_err["status"] == "failed"
    assert "ValueError: kasitli hata" in d_err["result"]["stderr"]

    # Safe subprocess cancellation
    r_long = client.post(
        "/api/jobs/python-lab",
        json={"code": "import time\nprint('started', flush=True)\ntime.sleep(30)"},
    )
    assert r_long.status_code == 200
    jid = r_long.json()["job_id"]
    time.sleep(0.35)
    c = client.post(f"/api/jobs/{jid}/cancel")
    assert c.status_code == 200
    d_cancel = _wait_job(client, jid, timeout=10.0)
    assert d_cancel["status"] == "cancelled"


def test_python_lab_remote_web_security_gate(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch, allow_python_lab=False)

    st = client.get("/api/python-lab/status")
    assert st.status_code == 200
    assert st.json()["enabled"] is False

    r = client.post("/api/jobs/python-lab", json={"code": "print(1)"})
    assert r.status_code == 403


def test_python_lab_new_perception_templates_execute_cleanly(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "stim"
    in_dir.mkdir()

    # Create 2 textured RGB stimuli so FFT, clutter, and eccentricity rings have real signal
    rng = np.random.default_rng(7)
    for idx in range(2):
        arr = np.zeros((160, 160, 3), dtype=np.uint8)
        arr[:, :, 0] = rng.integers(30, 220, size=(160, 160), dtype=np.uint8)
        arr[40:120, 40:120, 1] = 200 if idx == 0 else 80
        arr[:, :, 2] = np.tile(np.linspace(20, 235, 160, dtype=np.uint8), (160, 1))
        Image.fromarray(arr, mode="RGB").save(in_dir / f"stim_{idx}.png")

    tpl_res = client.get("/api/python-lab/templates")
    assert tpl_res.status_code == 200
    by_id = {t["id"]: t for t in tpl_res.json()["templates"]}

    expected_csv = {
        "tpl_phase_scrambling": "phase_scramble_validation.csv",
        "tpl_visual_clutter": "visual_clutter_metrics.csv",
        "tpl_foveal_acuity": "eccentricity_ring_analysis.csv",
    }

    for tid, csv_name in expected_csv.items():
        assert tid in by_id, f"Missing template {tid}"
        out_dir = tmp_path / f"out_{tid}"
        run = client.post(
            "/api/jobs/python-lab",
            json={
                "code": by_id[tid]["code"],
                "input_dir": str(in_dir),
                "output_dir": str(out_dir),
                "script_name": tid,
            },
        )
        assert run.status_code == 200
        done = _wait_job(client, run.json()["job_id"], timeout=30.0)
        assert done["status"] == "completed", (tid, done)
        assert len(done["result"]["images"]) >= 1
        assert len(done["result"]["tables"]) >= 1
        assert (out_dir / csv_name).is_file()
