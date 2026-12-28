"""API tests for Phase 2: user profiles, password gate, notebooks, presets, sharing, and About."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend_api.server import create_app
from utils.config_manager import ConfigManager


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    app = create_app(cache_dir=tmp_path / "hf")
    return TestClient(app)


def test_profile_crud_validation_and_password_gate(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    # Initial list ensures an active profile exists without exposing hashes
    r0 = client.get("/api/profiles")
    assert r0.status_code == 200
    body = r0.json()
    assert body["active_user"]
    assert len(body["profiles"]) >= 1
    assert "password_hash" not in body["profiles"][0]
    assert "password_salt" not in body["profiles"][0]

    # Invalid key rejected
    bad = client.post("/api/profiles", json={"display_name": "Bad", "key": "../evil"})
    assert bad.status_code == 400

    # Create profile with password
    created = client.post(
        "/api/profiles",
        json={
            "display_name": "Dr. Deniz",
            "key": "dr_deniz",
            "description": "Vision Lab",
            "color": "#2EA043",
            "contact_email": "deniz@example.com",
            "password": "secret",
        },
    )
    assert created.status_code == 200
    assert created.json()["key"] == "dr_deniz"

    # Duplicate key rejected
    dup = client.post("/api/profiles", json={"display_name": "Dup", "key": "dr_deniz"})
    assert dup.status_code == 409

    # Verify password fields are never leaked
    profiles = created.json()["profiles"]
    deniz = next(p for p in profiles if p["key"] == "dr_deniz")
    assert deniz["password_enabled"] is True
    assert "password_hash" not in deniz
    assert "password_salt" not in deniz

    # Switching without/wrong password -> 401
    assert client.post("/api/profiles/switch", json={"key": "dr_deniz", "password": ""}).status_code == 401
    assert client.post("/api/profiles/switch", json={"key": "dr_deniz", "password": "wrong"}).status_code == 401

    # Correct password -> 200
    sw = client.post("/api/profiles/switch", json={"key": "dr_deniz", "password": "secret"})
    assert sw.status_code == 200
    assert sw.json()["active_user"] == "dr_deniz"

    # Update metadata & defaults
    upd = client.put(
        "/api/profiles/dr_deniz",
        json={"display_name": "Dr. Deniz Kaya", "description": "Updated"},
    )
    assert upd.status_code == 200
    defs = client.put(
        "/api/profiles/dr_deniz/defaults",
        json={"default_input_folder": str(tmp_path), "default_output_folder": str(tmp_path)},
    )
    assert defs.status_code == 200

    # Clear password requires current password
    assert client.post(
        "/api/profiles/dr_deniz/password",
        json={"action": "clear", "current_password": "wrong"},
    ).status_code == 401
    clr = client.post(
        "/api/profiles/dr_deniz/password",
        json={"action": "clear", "current_password": "secret"},
    )
    assert clr.status_code == 200
    deniz_after = next(p for p in clr.json()["profiles"] if p["key"] == "dr_deniz")
    assert deniz_after["password_enabled"] is False

    # Export & import roundtrip (sanitized)
    exp = client.get("/api/profiles/dr_deniz/export")
    assert exp.status_code == 200
    exp_profile = exp.json()["profile"]
    assert exp_profile["password_hash"] == ""
    assert exp_profile["password_enabled"] is False

    imp = client.post("/api/profiles/import", json={"profile_data": exp_profile})
    assert imp.status_code == 200
    imp_key = imp.json()["key"]
    assert imp_key != "dr_deniz"

    # Delete imported profile and dr_deniz; cannot delete Varsayilan
    assert client.delete(f"/api/profiles/{imp_key}").status_code == 200
    assert client.delete("/api/profiles/dr_deniz").status_code == 200
    assert client.delete("/api/profiles/Varsayilan").status_code == 400


def test_notebooks_presets_sharing_and_about(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    # Notebooks CRUD
    assert client.get("/api/profiles/notebooks").status_code == 200
    assert client.delete("/api/profiles/notebooks/Genel").status_code == 400
    assert client.post("/api/profiles/notebooks", json={"name": "Pilot"}).status_code == 200
    assert client.post("/api/profiles/notebooks/Pilot/notes", json={"text": "Luminance ok"}).status_code == 200
    nbs = client.get("/api/profiles/notebooks").json()["notebooks"]
    assert len(nbs["Pilot"]) == 1

    # Deleting custom notebook merges notes into Genel
    assert client.delete("/api/profiles/notebooks/Pilot").status_code == 200
    nbs2 = client.get("/api/profiles/notebooks").json()["notebooks"]
    assert "Pilot" not in nbs2
    assert any(n["text"] == "Luminance ok" for n in nbs2["Genel"])

    # Presets export/import
    imp_p = client.post(
        "/api/profiles/presets/import",
        json={"presets": {"resizer": {"512_png": {"width": 512, "height": 512, "format": "PNG"}}}},
    )
    assert imp_p.status_code == 200
    exp_p = client.get("/api/profiles/presets/export")
    assert exp_p.status_code == 200
    assert "512_png" in exp_p.json()["presets"]["resizer"]

    # Scenario sharing
    save_s = client.post(
        "/api/scenarios",
        json={"name": "StudyA", "steps": [{"tool": "resizer", "params": {"width": 256}}], "in_dir": "", "out_dir": ""},
    )
    assert save_s.status_code == 200
    share = client.put(
        "/api/scenarios/StudyA/sharing",
        json={"visibility": "shared", "shared_with": ["dr_other"]},
    )
    assert share.status_code == 200
    sc = next(s for s in share.json()["scenarios"] if s["name"] == "StudyA")
    assert sc["visibility"] == "shared"
    assert "dr_other" in sc["shared_with"]

    # System about endpoint
    about = client.get("/api/system/about")
    assert about.status_code == 200
    ab = about.json()
    assert ab["app_name"] == "YERB Suite"
    assert "python_version" in ab["runtime"]
    assert len(ab["libraries"]) >= 5
    assert "profiles_dir" in ab["directories"]
