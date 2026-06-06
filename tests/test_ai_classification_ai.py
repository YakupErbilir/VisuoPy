from pathlib import Path

import numpy as np
from PIL import Image

from domain.use_cases.ai_classification_ai import choose_best_label, parse_ai_labels
from domain.use_cases.vision_semantic.siglip_scorer import MAX_SIGLIP_ZERO_SHOT_LABELS
from workers.ai_classification_worker import AiClassificationWorker

class _FakeScorer:
    def score_labels(self, pil_rgb, text_labels):
        return np.array([0.1, 0.8, 0.1], dtype=np.float32)

def test_parse_ai_labels_dedupes_and_trims():
    labels = parse_ai_labels(" person,animal,Person , , landscape ")
    assert labels == ["person", "animal", "landscape"]

def test_parse_ai_labels_caps_at_siglip_max():
    raw = ",".join(f"label_{i}" for i in range(80))
    labels = parse_ai_labels(raw)
    assert len(labels) == MAX_SIGLIP_ZERO_SHOT_LABELS
    assert labels[0] == "label_0"
    assert labels[-1] == f"label_{MAX_SIGLIP_ZERO_SHOT_LABELS - 1}"

def test_choose_best_label_returns_max_probability_label():
    best = choose_best_label(object(), scorer=_FakeScorer(), labels=["person", "animal", "object"])
    assert best == "animal"

def test_choose_best_label_threshold_rejects_low_confidence():
    best = choose_best_label(
        object(),
        scorer=_FakeScorer(),
        labels=["person", "animal", "object"],
        min_confidence=0.81,
    )
    assert best == ""

def test_ai_worker_process_uses_siglip_labels_without_real_model(tmp_path: Path, monkeypatch):
    input_dir = tmp_path / "in"
    output_dir = tmp_path / "out"
    input_dir.mkdir()
    output_dir.mkdir()
    Image.new("RGB", (8, 8), color=(120, 20, 20)).save(input_dir / "sample.jpg")

    params = {
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "method": "ai",
        "operation_mode": "copy",
        "dry_run": True,
        "ai_labels": "person,animal,object",
        "fallback_label": "unclassified",
    }
    worker = AiClassificationWorker(params)
    monkeypatch.setattr(worker, "_load_siglip_if_needed", lambda method, labels: _FakeScorer())

    result = worker._process()

    assert result["ok"] is True
    assert result["processed"] == 1
    assert result["ai_labels_used"] == 3

