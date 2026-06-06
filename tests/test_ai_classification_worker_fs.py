from pathlib import Path

from PIL import Image

from workers.ai_classification_worker import AiClassificationWorker

def _mk_img(path: Path) -> None:
    Image.new("RGB", (8, 8), color=(10, 20, 30)).save(path)

def test_worker_dry_run_creates_report_manifest_without_file_ops(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _mk_img(in_dir / "cat_1.jpg")
    params = {
        "input_dir": str(in_dir),
        "output_dir": str(out_dir),
        "method": "rule",
        "operation_mode": "copy",
        "dry_run": True,
        "rule_lines": "cat => Cats",
        "fallback_label": "Other",
    }
    worker = AiClassificationWorker(params)

    result = worker._process()

    assert result["processed"] == 1
    assert Path(result["report_path"]).is_file()
    assert Path(result["manifest_path"]).is_file()
    assert not (out_dir / "Cats" / "cat_1.jpg").exists()

def test_worker_copy_mode_writes_output_and_artifacts(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _mk_img(in_dir / "dog_1.jpg")
    params = {
        "input_dir": str(in_dir),
        "output_dir": str(out_dir),
        "method": "rule",
        "operation_mode": "copy",
        "dry_run": False,
        "rule_lines": "dog => Dogs",
        "fallback_label": "Other",
    }
    worker = AiClassificationWorker(params)

    result = worker._process()

    assert result["ok"] is True
    assert (out_dir / "Dogs" / "dog_1.jpg").is_file()
    assert (in_dir / "dog_1.jpg").is_file()
    assert Path(result["report_path"]).is_file()
    assert Path(result["manifest_path"]).is_file()

def test_worker_move_mode_relocates_file(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _mk_img(in_dir / "bird_1.jpg")
    params = {
        "input_dir": str(in_dir),
        "output_dir": str(out_dir),
        "method": "rule",
        "operation_mode": "move",
        "dry_run": False,
        "rule_lines": "bird => Birds",
        "fallback_label": "Other",
    }
    worker = AiClassificationWorker(params)

    result = worker._process()

    assert result["ok"] is True
    assert (out_dir / "Birds" / "bird_1.jpg").is_file()
    assert not (in_dir / "bird_1.jpg").exists()

