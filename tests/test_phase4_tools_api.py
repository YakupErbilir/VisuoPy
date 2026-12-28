"""API tests for Phase 4: Hash pHash/actions, Renamer Excel/undo, AI Classify RT-DETR, Calculator."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend_api.server import create_app
from utils.config_manager import ConfigManager


def _wait_for_job(client: TestClient, job_id: str, timeout_s: float = 8.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "failed", "cancelled"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_s}s")


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    return TestClient(create_app(cache_dir=tmp_path / "hf"))


def _make_img(path: Path, color: tuple[int, int, int] = (100, 140, 180)) -> Path:
    im = Image.new("RGB", (64, 64), color=color)
    ImageDraw.Draw(im).rectangle([10, 10, 40, 40], fill=(220, 90, 50))
    im.save(path, format="PNG")
    return path


def test_hash_phash_and_move_delete_actions(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "imgs"
    in_dir.mkdir()
    a = _make_img(in_dir / "a.png")
    b = in_dir / "b_copy.png"
    shutil.copy2(a, b)
    c = in_dir / "c_near.jpg"
    Image.open(a).convert("RGB").save(c, format="JPEG", quality=85)

    launch = client.post(
        "/api/jobs/hash",
        json={"input_dir": str(in_dir), "use_phash": True, "phash_threshold": 8},
    )
    assert launch.status_code == 200
    done = _wait_for_job(client, launch.json()["job_id"])
    assert done["status"] == "completed"
    dups = done["result"]["duplicates"]
    assert len(dups) >= 2
    assert any(d["kind"] == "sha256" for d in dups)
    assert any(d["kind"] == "phash" for d in dups)

    # Move one duplicate
    mv_dir = tmp_path / "moved_dups"
    mv = client.post(
        "/api/hash/action",
        json={"action": "move", "file_paths": [dups[0]["file_path"]], "destination_dir": str(mv_dir)},
    )
    assert mv.status_code == 200
    assert mv.json()["acted"] == 1
    assert not Path(dups[0]["file_path"]).exists()

    # Delete second duplicate
    dl = client.post(
        "/api/hash/action",
        json={"action": "delete", "file_paths": [dups[1]["file_path"]]},
    )
    assert dl.status_code == 200
    assert dl.json()["acted"] == 1
    assert not Path(dups[1]["file_path"]).exists()


def test_renamer_excel_template_inspect_and_undo(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "ren"
    in_dir.mkdir()
    _make_img(in_dir / "orig1.png")
    _make_img(in_dir / "orig2.png", color=(40, 80, 120))

    tpl = client.post("/api/renamer/excel-template", json={"input_dir": str(in_dir)})
    assert tpl.status_code == 200
    tpl_path = Path(tpl.json()["path"])
    assert tpl_path.is_file()

    insp = client.get("/api/excel/inspect", params={"path": str(tpl_path)})
    assert insp.status_code == 200
    sheet = insp.json()["sheets"][0]
    assert "old_name" in insp.json()["columns"][sheet]

    # Edit mapping and run Excel rename
    df = pd.read_excel(tpl_path)
    df["new_name"] = ["stim_alpha", "stim_beta"]
    df.to_excel(tpl_path, index=False)

    launch = client.post(
        "/api/jobs/renamer",
        json={
            "input_dir": str(in_dir),
            "mode": "excel",
            "excel_path": str(tpl_path),
            "excel_sheet_name": sheet,
            "excel_old_col": "old_name",
            "excel_new_col": "new_name",
            "dry_run": False,
        },
    )
    assert launch.status_code == 200
    done = _wait_for_job(client, launch.json()["job_id"])
    assert done["status"] == "completed"
    assert done["result"]["renamed"] == 2
    assert (in_dir / "stim_alpha.png").is_file()
    assert (in_dir / "stim_beta.png").is_file()

    # Undo restores original filenames
    undo = client.post("/api/renamer/undo", json={"pairs": done["result"]["applied_pairs"]})
    assert undo.status_code == 200
    assert undo.json()["restored"] == 2
    assert (in_dir / "orig1.png").is_file()
    assert (in_dir / "orig2.png").is_file()


def test_ai_classify_rtdetr_gate_excel_and_calculator_endpoints(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    in_dir = tmp_path / "cls"
    out_dir = tmp_path / "cls_out"
    in_dir.mkdir()
    _make_img(in_dir / "cat_01.png")

    # RT-DETR gated when cache is empty
    gated = client.post(
        "/api/jobs/ai-classification",
        json={"input_dir": str(in_dir), "output_dir": str(out_dir), "mode": "rtdetr"},
    )
    assert gated.status_code == 409

    # Excel classification with explicit sheet name
    xl_path = tmp_path / "labels.xlsx"
    pd.DataFrame([{"filename": "cat_01.png", "label": "animals"}]).to_excel(
        xl_path, sheet_name="Stimuli", index=False
    )
    launch = client.post(
        "/api/jobs/ai-classification",
        json={
            "input_dir": str(in_dir),
            "output_dir": str(out_dir),
            "mode": "excel",
            "excel_path": str(xl_path),
            "excel_sheet_name": "Stimuli",
            "dry_run": True,
        },
    )
    assert launch.status_code == 200
    done = _wait_for_job(client, launch.json()["job_id"])
    assert done["status"] == "completed"
    assert done["result"]["counts_by_label"].get("animals") == 1

    # Calculator endpoints
    va = client.post("/api/calculator/visual-angle", json={"size_cm": 1.0, "distance_cm": 57.3})
    assert va.status_code == 200
    assert abs(va.json()["outputs"]["angle_degrees"] - 1.0) < 0.05

    ecc = client.post(
        "/api/calculator/eccentricity",
        json={"stimulus_x_px": 150, "stimulus_y_px": 0, "fovea_x_px": 0, "fovea_y_px": 0, "ppd": 30},
    )
    assert ecc.status_code == 200
    assert abs(ecc.json()["outputs"]["eccentricity_deg"] - 5.0) < 0.05

    fd = client.post(
        "/api/calculator/frame-drops",
        json={"frame_timestamps_ms": [0, 16.6, 33.3, 66.7, 83.3], "refresh_rate_hz": 60},
    )
    assert fd.status_code == 200
    assert fd.json()["outputs"]["dropped_count"] >= 1
