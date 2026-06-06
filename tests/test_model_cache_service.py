import sys
from pathlib import Path

from application.services import model_cache_service as mcs
from application.services.model_cache_service import (
    _is_windows_symlink_privilege_error,
    clear_hf_model_cache,
    clear_hf_cache_dir,
    dir_size_bytes,
    format_bytes,
    hf_model_cache_statuses,
    model_cache_dir_for,
    preload_hf_models,
    writable_hf_model_cache_dir,
)

def test_dir_size_and_clear_cache(tmp_path: Path):
    cache = tmp_path / "hf"
    cache.mkdir()
    (cache / "a.bin").write_bytes(b"1234")
    sub = cache / "nested"
    sub.mkdir()
    (sub / "b.bin").write_bytes(b"12")

    assert dir_size_bytes(cache) == 6
    files, dirs = clear_hf_cache_dir(cache)
    assert files == 2
    assert dirs >= 1
    assert dir_size_bytes(cache) == 0

def test_preload_hf_models_collects_success_and_errors():
    seen: list[str] = []

    def _fake(repo_id: str) -> str:
        seen.append(repo_id)
        if repo_id == "bad/model":
            raise RuntimeError("boom")
        return f"/tmp/{repo_id}"

    loaded, errors = preload_hf_models(["ok/model", "bad/model"], downloader=_fake)
    assert loaded == ["ok/model"]
    assert len(errors) == 1
    assert seen == ["ok/model", "bad/model"]

def test_format_bytes_humanized():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1024) == "1.0 KB"

def test_model_cache_statuses_detects_ready_and_missing(tmp_path: Path):
    cache = tmp_path / "hf"
    ok_dir = model_cache_dir_for("org/model-a", cache)
    ok_dir.mkdir(parents=True)
    (ok_dir / "f.bin").write_bytes(b"123")
    statuses = hf_model_cache_statuses(["org/model-a", "org/model-b"], cache_dir=cache)
    by_id = {s["model_id"]: s for s in statuses}
    assert by_id["org/model-a"]["exists"] is True
    assert by_id["org/model-a"]["size_bytes"] == 3
    assert by_id["org/model-a"]["updated_at"] != "-"
    assert by_id["org/model-b"]["exists"] is False
    assert by_id["org/model-b"]["updated_at"] == "-"

def test_clear_hf_model_cache_only_selected_model(tmp_path: Path):
    cache = tmp_path / "hf"
    a = model_cache_dir_for("org/model-a", cache)
    b = model_cache_dir_for("org/model-b", cache)
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    (a / "aa.bin").write_bytes(b"1")
    (b / "bb.bin").write_bytes(b"1")

    files, _dirs = clear_hf_model_cache("org/model-a", cache_dir=cache)

    assert files == 1
    assert not (a / "aa.bin").exists()
    assert (b / "bb.bin").exists()

def test_model_cache_dir_prefers_bundled_when_frozen(tmp_path: Path, monkeypatch):
    me = tmp_path / "meipass"
    bundled = me / "models" / "models--org--demo"
    bundled.mkdir(parents=True)
    (bundled / "w.pth").write_bytes(b"x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(me), raising=False)
    mcs._bundled_hf_repo_cache_dir.cache_clear()
    assert model_cache_dir_for("org/demo") == bundled

def test_model_cache_dir_explicit_cache_skips_bundle(tmp_path: Path, monkeypatch):
    me = tmp_path / "meipass"
    bundled = me / "models" / "models--org--demo"
    bundled.mkdir(parents=True)
    (bundled / "w.pth").write_bytes(b"x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(me), raising=False)
    mcs._bundled_hf_repo_cache_dir.cache_clear()
    other = tmp_path / "other_hf"
    other.mkdir()
    assert model_cache_dir_for("org/demo", other) == other / "models--org--demo"

def test_clear_hf_model_cache_targets_writable_not_bundle(tmp_path: Path, monkeypatch):
    me = tmp_path / "meipass"
    bundled = me / "models" / "models--org--demo"
    bundled.mkdir(parents=True)
    (bundled / "keep.pth").write_bytes(b"bundle")
    user_hf = tmp_path / "user_hf"
    user_repo = user_hf / "models--org--demo"
    user_repo.mkdir(parents=True)
    (user_repo / "del.bin").write_bytes(b"u")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(me), raising=False)
    mcs._bundled_hf_repo_cache_dir.cache_clear()

    files, _ = clear_hf_model_cache("org/demo", cache_dir=user_hf)
    assert files == 1
    assert (bundled / "keep.pth").exists()
    assert not (user_repo / "del.bin").exists()

def test_hf_model_cache_statuses_respects_bundle_when_no_cache_dir(
    tmp_path: Path, monkeypatch
):
    me = tmp_path / "meipass"
    bundled = me / "models" / "models--a--b"
    bundled.mkdir(parents=True)
    (bundled / "x.bin").write_bytes(b"12")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(me), raising=False)
    mcs._bundled_hf_repo_cache_dir.cache_clear()
    st = hf_model_cache_statuses(["a/b"])
    assert len(st) == 1
    assert st[0]["exists"] is True
    assert st[0]["path"] == str(bundled)

def test_writable_hf_model_cache_dir_matches_layout(tmp_path: Path):
    w = writable_hf_model_cache_dir("x/y", cache_dir=tmp_path / "hub")
    assert w == tmp_path / "hub" / "models--x--y"

def test_detects_windows_symlink_privilege_error():
    class _E(Exception):
        pass

    e = _E("denied")
    e.winerror = 1314
    assert _is_windows_symlink_privilege_error(e) is True

    e2 = _E("other")
    e2.winerror = 5
    assert _is_windows_symlink_privilege_error(e2) is False

