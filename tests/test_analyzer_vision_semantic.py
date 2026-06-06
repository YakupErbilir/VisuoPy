"""Unit tests for vision semantic row merge (no Torch download)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from domain.use_cases.analyzer_vision_semantic import merge_vision_semantic_columns_into_row

@dataclass
class _FakeEmotic:
    def predict(self, pil: Any):
        from domain.use_cases.vision_semantic.emotic_predictor import EmoticResult

        return EmoticResult(
            dominant_label="happy",
            dominant_score=0.9,
            valence=0.5,
            arousal=0.3,
            label_probs={"happy": 0.9, "neutral": 0.1},
        )

class _FakeSiglip:
    def score_labels(self, pil: Any, text_labels: list[str]):
        p = np.zeros(len(text_labels), dtype=np.float32)
        p[0] = 0.7
        p[1] = 0.1
        p[2:] = 0.2 / max(1, len(text_labels) - 2)
        return p

class _FakeBlip:
    def caption(self, pil: Any, *, max_new_tokens: int = 64) -> str:
        return "a dog on grass"

@dataclass
class _FakePerceptclip:
    def predict(self, pil: Any):
        from domain.use_cases.vision_semantic.perceptclip_emotions_predictor import (
            PerceptclipEmotionsResult,
        )

        return PerceptclipEmotionsResult(
            dominant_label="amusement",
            dominant_score=0.88,
            valence=0.4,
            arousal=0.5,
            label_probs={"amusement": 0.88, "awe": 0.12},
        )

def test_merge_vision_semantic_all_branches():
    bgr = np.zeros((32, 48, 3), dtype=np.uint8)
    bgr[:, :] = (10, 120, 40)
    row: dict = {"Filename": "x.jpg", "Width_px": 48, "Height_px": 32}
    metrics = {"emotion_emotic", "scene_siglip", "caption_blip"}
    merge_vision_semantic_columns_into_row(
        row,
        metrics,
        bgr,
        emotic=_FakeEmotic(),
        siglip=_FakeSiglip(),
        blip=_FakeBlip(),
        perceptclip=None,
    )
    assert row["Emotic_Dominant"] == "happy"
    assert row["SigLIP_Category"] == "person"
    assert "SigLIP_Prob_person" in row
    assert row["BLIP_Caption"] == "a dog on grass"

def test_merge_missing_models():
    bgr = np.zeros((8, 8, 3), dtype=np.uint8)
    row: dict = {"Filename": "y.png"}
    merge_vision_semantic_columns_into_row(
        row,
        {
            "emotion_emotic",
            "emotion_perceptclip",
            "scene_siglip",
            "caption_blip",
        },
        bgr,
        emotic=None,
        siglip=None,
        blip=None,
        perceptclip=None,
    )
    assert row.get("Emotic_Error") == "Model not loaded"
    assert row.get("PerceptCLIP_Error") == "Model not loaded"
    assert row.get("SigLIP_Error") == "Model not loaded"
    assert row.get("BLIP_Error") == "Model not loaded"

def test_merge_perceptclip_branch():
    bgr = np.zeros((16, 16, 3), dtype=np.uint8)
    row: dict = {"Filename": "p.jpg"}
    merge_vision_semantic_columns_into_row(
        row,
        {"emotion_perceptclip"},
        bgr,
        emotic=None,
        siglip=None,
        blip=None,
        perceptclip=_FakePerceptclip(),
    )
    assert row["PerceptCLIP_Dominant"] == "amusement"
    assert row["PerceptCLIP_Dominant_Score"] == 0.88
    assert row["PerceptCLIP_Valence"] == 0.4
    assert row["PerceptCLIP_Arousal"] == 0.5
    assert row.get("PerceptCLIP_Prob_amusement") == 0.88

def test_merge_siglip_custom_prompts_columns():
    bgr = np.zeros((16, 16, 3), dtype=np.uint8)
    row: dict = {"Filename": "z.jpg"}
    custom = ["a photo of a dog", "a photo of a car"]
    merge_vision_semantic_columns_into_row(
        row,
        {"scene_siglip"},
        bgr,
        emotic=None,
        siglip=_FakeSiglip(),
        blip=None,
        siglip_scene_labels=custom,
    )
    assert "SigLIP_Error" not in row
    assert row["SigLIP_Category"] == "a_photo_of_a_dog"
    assert "SigLIP_Prob_a_photo_of_a_dog" in row
    assert "SigLIP_Prob_a_photo_of_a_car" in row
