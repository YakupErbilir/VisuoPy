"""Unit tests for Model Catalog v2 Phase 1 upgrades and spatial layout engine."""

from __future__ import annotations

import math
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from application.services.model_cache_service import preload_hf_models
from domain.use_cases.image_quality_enhancer.provider_registry import (
    create_provider,
    list_model_meta,
)
from domain.use_cases.image_quality_enhancer.providers.restormer_provider import (
    RestormerProvider,
    build_spec as build_restormer_spec,
)
from domain.use_cases.model_catalog import (
    check_feature_model_readiness,
    get_model_entry,
)
from domain.use_cases.spatial_layout import (
    enrich_detections_with_spatial_metrics,
    render_spatial_overlay_png,
    summarize_spatial_detections,
)
from domain.use_cases.vision_semantic.emotic_predictor import (
    HSEMOTION_AFFECTNET8_LABELS,
    parse_hsemotion_mtl_output,
)
from domain.use_cases.vision_semantic.florence2_analyzer import (
    parse_florence2_ocr_result,
    parse_florence2_spatial_result,
)
from domain.use_cases.vision_semantic.grounding_dino_detector import (
    format_grounding_prompt,
)
from domain.use_cases.vision_semantic.siglip_scorer import (
    compute_affective_dimensions_from_probs,
)


def test_spatial_enrichment_all_regions_and_clamping():
    w, h = 900, 600
    # Center box (300..600, 200..400) -> 300x200 = 11.11% area, ecc=0
    # Top-left corner box (-20..-0? clamped to 0..100, 0..100)
    # Bottom-right box (750..950, 450..650) -> clamped to 750..900, 450..600
    dets = [
        {"bbox": [300, 200, 600, 400], "class_name": "subject", "confidence": 0.92},
        {"bbox": [-10, -10, 100, 100], "class_name": "badge", "confidence": 0.8},
        {"bbox": [750, 450, 950, 650], "class_name": "logo", "confidence": 0.7},
    ]
    enriched = enrich_detections_with_spatial_metrics(dets, w, h)
    assert len(enriched) == 3
    # Sorted descending by area_pct
    assert enriched[0]["label"] == "subject"
    assert enriched[0]["quadrant_3x3"] == "center"
    assert enriched[0]["bbox_px"] == [300, 200, 600, 400]
    assert math.isclose(enriched[0]["area_pct"], 11.11, abs_tol=0.05)
    assert math.isclose(enriched[0]["eccentricity_pct"], 0.0, abs_tol=0.01)

    by_lbl = {it["label"]: it for it in enriched}
    assert by_lbl["badge"]["quadrant_3x3"] == "top-left"
    assert by_lbl["badge"]["bbox_px"] == [0, 0, 100, 100]
    assert by_lbl["logo"]["quadrant_3x3"] == "bottom-right"
    assert by_lbl["logo"]["bbox_px"] == [750, 450, 900, 600]
    assert by_lbl["logo"]["eccentricity_pct"] > 70.0


def test_spatial_union_coverage_overlapping_boxes_and_overlay_png():
    w, h = 200, 200
    # Two identical boxes covering 25% of image -> union coverage must stay ~25%, NOT 50%
    dets = [
        {"bbox": [0, 0, 100, 100], "class_name": "a", "confidence": 0.9},
        {"bbox": [0, 0, 100, 100], "class_name": "b", "confidence": 0.8},
    ]
    enriched = enrich_detections_with_spatial_metrics(dets, w, h)
    summary = summarize_spatial_detections(enriched, prefix="Spatial_Test", image_w=w, image_h=h)
    assert summary["Spatial_Test_Count"] == 2
    assert 23.0 <= summary["Spatial_Test_Total_Coverage_Pct"] <= 27.0
    assert summary["Spatial_Test_Largest_Label"] == "a"
    assert summary["Spatial_Test_Largest_Region"] == "top-left"

    bgr = np.full((h, w, 3), 120, dtype=np.uint8)
    png = render_spatial_overlay_png(bgr, enriched)
    assert png.startswith(b"\x89PNG")
    assert len(png) > 500


def test_hsemotion_mtl_output_parsing_direct_va():
    raw = np.array([0.1, 0.0, -0.5, 0.2, 4.0, 0.5, -0.2, 0.1, 0.78, 0.42], dtype=np.float32)
    res = parse_hsemotion_mtl_output(raw)
    assert res.va_source == "neural_mtl"
    assert res.dominant_label == "Happiness"
    assert len(res.label_probs) == 8
    assert set(res.label_probs.keys()) == set(HSEMOTION_AFFECTNET8_LABELS)
    assert math.isclose(sum(res.label_probs.values()), 1.0, abs_tol=1e-6)
    assert math.isclose(res.valence, 0.78, abs_tol=1e-4)
    assert math.isclose(res.arousal, 0.42, abs_tol=1e-4)

    # Clamping bounds check
    raw_extreme = np.array([0, 0, 0, 0, 0, 0, 0, 0, 2.5, -3.1], dtype=np.float32)
    res_ext = parse_hsemotion_mtl_output(raw_extreme)
    assert res_ext.valence == 1.0
    assert res_ext.arousal == -1.0


def test_florence2_and_grounding_dino_parsers():
    od = parse_florence2_spatial_result(
        {"<OD>": {"bboxes": [[10, 20, 100, 120]], "labels": ["cat"]}},
        "<OD>",
    )
    assert len(od) == 1 and od[0]["class_name"] == "cat" and od[0]["bbox"] == [10.0, 20.0, 100.0, 120.0]

    dense = parse_florence2_spatial_result(
        {"<DENSE_REGION_CAPTION>": {"bboxes": [[5, 5, 50, 50]], "labels": ["red mug"]}},
        "<DENSE_REGION_CAPTION>",
    )
    assert len(dense) == 1 and dense[0]["class_name"] == "red mug"

    ocr = parse_florence2_ocr_result(
        {
            "<OCR_WITH_REGION>": {
                "quad_boxes": [[0, 0, 40, 0, 40, 20, 0, 20]],
                "labels": ["WATERMARK</s>"],
            }
        }
    )
    assert ocr["has_text"] is True
    assert ocr["count"] == 1
    assert ocr["texts"] == ["WATERMARK"]
    assert ocr["regions"][0]["bbox"] == [0.0, 0.0, 40.0, 20.0]

    assert format_grounding_prompt(["Person", "animal.", "person", "Text"]) == "person. animal. text."


def test_siglip2_affective_dimensions_bounded():
    # High valence, high arousal, high dominance
    probs_pos = np.array([0.9, 0.9, 0.1, 0.1, 0.85, 0.85, 0.15, 0.15, 0.8, 0.2], dtype=np.float32)
    vad = compute_affective_dimensions_from_probs(probs_pos)
    assert 0.5 < vad["valence"] <= 1.0
    assert 0.5 < vad["arousal"] <= 1.0
    assert 0.5 < vad["dominance"] <= 1.0

    # Negative valence, calm arousal
    probs_neg = np.array([0.1, 0.1, 0.9, 0.9, 0.1, 0.1, 0.9, 0.9, 0.2, 0.8], dtype=np.float32)
    vad2 = compute_affective_dimensions_from_probs(probs_neg)
    assert -1.0 <= vad2["valence"] < -0.5
    assert 0.0 <= vad2["arousal"] < 0.3
    assert 0.0 <= vad2["dominance"] < 0.3


def test_restormer_unified_denoise_deblur_and_legacy_fftformer_alias(tmp_path: Path):
    meta_keys = {m.key for m in list_model_meta()}
    assert meta_keys == {"pft_sr", "restormer", "scunet", "swinir"}

    (tmp_path / "real_denoising.pth").write_bytes(b"\x01" * 2048)
    (tmp_path / "single_image_defocus_deblurring.pth").write_bytes(b"\x01" * 2048)
    (tmp_path / "dual_pixel_defocus_deblurring.pth").write_bytes(b"\x01" * 2048)
    (tmp_path / "gaussian_gray_denoising_blind.pth").write_bytes(b"\x01" * 2048)

    prov = RestormerProvider(build_restormer_spec("deepinv/Restormer"), tmp_path)
    denoise_ckpt = prov._find_checkpoint(task="denoise")
    deblur_ckpt = prov._find_checkpoint(task="deblur")
    assert denoise_ckpt is not None and denoise_ckpt.name == "real_denoising.pth"
    assert deblur_ckpt is not None and deblur_ckpt.name == "single_image_defocus_deblurring.pth"

    legacy_prov = create_provider("fftformer")
    assert isinstance(legacy_prov, RestormerProvider)
    assert legacy_prov._default_task == "deblur"


def test_direct_url_download_unlocks_emotic_gate(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    emotic = get_model_entry("emotic")
    assert emotic is not None and emotic.direct_url

    assert check_feature_model_readiness("analyzer.emotion_emotic", cache_dir=tmp_path)["ready"] is False
    assert check_feature_model_readiness("analyzer.caption_blip", cache_dir=tmp_path)["ready"] is False
    assert check_feature_model_readiness("image_quality_enhancer.fftformer", cache_dir=tmp_path)["ready"] is False

    fake_bytes = b"ONNX_FAKE_WEIGHTS" * 200
    fake_resp = MagicMock()
    fake_resp.__enter__.return_value = fake_resp
    fake_resp.read.side_effect = [fake_bytes, b""]

    with patch("urllib.request.urlopen", return_value=fake_resp):
        loaded, errors = preload_hf_models([emotic.model_id])

    assert errors == []
    assert loaded == [emotic.model_id]
    assert check_feature_model_readiness("analyzer.emotion_emotic", cache_dir=tmp_path)["ready"] is True
