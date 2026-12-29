"""Unit tests for Model Catalog v2 Phase 2 predictors and model gating."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

from domain.use_cases.model_catalog import (
    check_feature_model_readiness,
    get_download_spec_for_model_id,
    get_model_entry,
)
from domain.use_cases.vision_semantic.deepgaze_saliency import (
    compute_fixation_metrics,
    ensure_boltons_compat_shim,
    render_saliency_overlay_png,
)
from domain.use_cases.vision_semantic.depth_anything_estimator import (
    apply_depth_guided_blur,
    compute_depth_metrics,
    render_depth_colormap_png,
)
from domain.use_cases.vision_semantic.dinov2_embedder import (
    analyze_embedding_batch,
    write_similarity_matrix_csv,
)
from domain.use_cases.vision_semantic.perceptclip_memorability_predictor import (
    normalize_memorability_score,
)


def test_depth_metrics_colormap_and_guided_blur():
    h, w = 120, 120
    # Foreground bright square in center (depth=1.0), background far (depth=0.1)
    dmap = np.full((h, w), 0.1, dtype=np.float32)
    dmap[35:85, 35:85] = 1.0

    m = compute_depth_metrics(dmap)
    assert m["Depth_Center_Surround_Diff"] > 0.5
    assert 10.0 <= m["Depth_Foreground_Ratio_Pct"] <= 30.0
    assert m["Depth_Gradient_Complexity"] > 0.0

    png = render_depth_colormap_png(dmap)
    assert png.startswith(b"\x89PNG")

    # High-frequency checkerboard image: blur reduces std in blurred region only
    yy, xx = np.indices((h, w))
    checker = (((xx // 2 + yy // 2) % 2) * 255).astype(np.uint8)
    rgb = np.stack([checker, checker, checker], axis=-1)
    pil = Image.fromarray(rgb, mode="RGB")

    dof = np.asarray(
        apply_depth_guided_blur(pil, dmap, focus_threshold=0.5, blur_strength=6.0, invert_focus=False),
        dtype=np.float32,
    )
    center_std = float(np.std(dof[45:75, 45:75]))
    corner_std = float(np.std(dof[2:25, 2:25]))
    assert center_std > corner_std * 2.0

    dof_inv = np.asarray(
        apply_depth_guided_blur(pil, dmap, focus_threshold=0.5, blur_strength=6.0, invert_focus=True),
        dtype=np.float32,
    )
    assert float(np.std(dof_inv[2:25, 2:25])) > float(np.std(dof_inv[45:75, 45:75])) * 2.0


def test_dinov2_similarity_clustering_and_export(tmp_path: Path):
    # Two very similar images + one orthogonal image
    emb = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.98, 0.2, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float32,
    )
    names = ["a.jpg", "b.jpg", "c.jpg"]
    res = analyze_embedding_batch(names, emb, cluster_threshold=0.80)
    assert res["per_image"][0]["nearest_neighbor"] == "b.jpg"
    assert res["per_image"][0]["nearest_similarity"] > 0.95
    assert res["per_image"][0]["cluster_id"] == res["per_image"][1]["cluster_id"]
    assert res["per_image"][2]["cluster_id"] != res["per_image"][0]["cluster_id"]
    assert res["top_pairs"][0]["file_a"] == "a.jpg"
    assert res["top_pairs"][0]["file_b"] == "b.jpg"

    csv_path = write_similarity_matrix_csv(tmp_path, names, res["matrix"], embeddings=emb)
    assert csv_path.is_file()
    assert (tmp_path / "dinov2_embeddings.npz").is_file()
    header = csv_path.read_text(encoding="utf-8").splitlines()[0]
    assert header == "Filename,a.jpg,b.jpg,c.jpg"


def test_perceptclip_memorability_tiers():
    assert normalize_memorability_score(-0.2) == (0.0, "low")
    assert normalize_memorability_score(0.42) == (0.42, "low")
    assert normalize_memorability_score(0.65) == (0.65, "medium")
    assert normalize_memorability_score(0.88) == (0.88, "high")
    assert normalize_memorability_score(1.5) == (1.0, "high")


def test_deepgaze_boltons_shim_metrics_and_overlay():
    import importlib

    ensure_boltons_compat_shim()
    lru_cls = getattr(importlib.import_module("boltons.cacheutils"), "LRU")

    lru = lru_cls(max_size=2)
    lru["a"] = 1
    lru["b"] = 2
    assert len(lru) == 2

    h, w = 90, 90
    yy, xx = np.indices((h, w))
    # Sharp Gaussian peak right at center (45, 45)
    gmap = np.exp(-((xx - 45) ** 2 + (yy - 45) ** 2) / (2 * 6.0**2)).astype(np.float32)
    metrics = compute_fixation_metrics(gmap, itti_map=gmap)
    assert metrics["DeepGaze_Peak_Region"] == "center"
    assert math.isclose(metrics["DeepGaze_Peak_X_Norm"], 0.5, abs_tol=0.05)
    assert math.isclose(metrics["DeepGaze_Peak_Y_Norm"], 0.5, abs_tol=0.05)
    assert metrics["DeepGaze_Center_Mass_Pct"] > 90.0
    assert metrics["DeepGaze_Top10_Concentration_Pct"] > 95.0
    assert math.isclose(metrics["DeepGaze_Itti_Correlation"], 1.0, abs_tol=1e-4)

    bgr = np.full((h, w, 3), 110, dtype=np.uint8)
    png = render_saliency_overlay_png(bgr, gmap)
    assert png.startswith(b"\x89PNG")


def test_phase2_model_gates_and_download_specs(tmp_path: Path):
    for fid in (
        "analyzer.depth_anything_v2",
        "smart_studio.depth_blur",
        "analyzer.similarity_dinov2",
        "analyzer.saliency_deepgaze",
        "analyzer.memorability_perceptclip",
    ):
        r = check_feature_model_readiness(fid, cache_dir=tmp_path)
        assert r["requires_model"] is True
        assert r["ready"] is False

    dg = get_model_entry("deepgaze_iie")
    assert dg is not None
    spec = get_download_spec_for_model_id(dg.model_id)
    assert spec is not None and spec["download_kind"] == "deepgaze_iie"
