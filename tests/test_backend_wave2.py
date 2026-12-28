"""Wave 2 backend correctness tests: IQE, Morph, SigLIP, Smart Studio, Resize, Renamer, AI, Hardware."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from domain.morph.affine_warper import morph_triangle
from domain.morph.alpha_blender import ease_sigmoid, get_alpha
from domain.morph.morph_engine import MorphEngine, _ssim_gray
from domain.smart_studio.studio_engine import (
    _alpha_array_from_ort_output,
    smart_crop_and_fit_canvas,
)
from domain.use_cases.ai_classification_excel import resolve_label_from_excel_map
from domain.use_cases.ai_classification_rules import sanitize_folder_name
from domain.use_cases.image_quality_enhancer.pipeline_runtime import (
    _edge_ramp,
    tiled_enhance,
)
from domain.use_cases.renamer_engine import compute_rename_pairs
from domain.use_cases.resize_ops import clean_resize_format, ensure_saveable_mode
from domain.use_cases.vision_semantic.siglip_scorer import SiglipScorer
from infrastructure.hardware.input_lag_estimator import InputLagEstimator


# ── IQE tiling ───────────────────────────────────────────────────────────────


def test_iqe_edge_ramp_symmetric_and_nonzero():
    ramp = _edge_ramp(20, 6)
    assert float(ramp.min()) > 0.0
    assert ramp[0] < ramp[5]
    assert ramp[-6] > ramp[-1]
    assert np.allclose(ramp[:6], ramp[-6:][::-1])


def test_iqe_tiled_enhance_seamless_and_no_double_first_tile():
    src = Image.new("RGB", (300, 300), (120, 150, 200))
    call_sizes: list[tuple[int, int]] = []

    def _identity(tile: Image.Image) -> Image.Image:
        call_sizes.append(tile.size)
        return tile.copy()

    out = tiled_enhance(src, tile_size=128, overlap=32, enhancer=_identity)
    assert np.array_equal(np.asarray(out), np.asarray(src))
    # Full-size 3x3 grid: xs=ys=[0, 96, 172] -> exactly 9 tiles, all 128x128 (no sliver tiles, no double probe)
    assert len(call_sizes) == 9
    assert all(sz == (128, 128) for sz in call_sizes)


# ── Morph ────────────────────────────────────────────────────────────────────


def test_alpha_blender_underscore_and_continuous_sigmoid():
    assert get_alpha(1, 5, "ease_in") == pytest.approx(get_alpha(1, 5, "ease-in"))
    assert get_alpha(1, 5, "ease_in") < get_alpha(1, 5, "linear")
    assert get_alpha(1, 5, "ease_out") == pytest.approx(get_alpha(1, 5, "ease-out"))
    assert get_alpha(1, 5, "ease_out") > get_alpha(1, 5, "linear")

    assert ease_sigmoid(0.0) == 0.0
    assert ease_sigmoid(1.0) == 1.0
    assert ease_sigmoid(0.001) < 0.01
    assert ease_sigmoid(0.999) > 0.99


def test_ssim_gray_detects_structural_difference():
    h, w = 64, 64
    a = np.zeros((h, w, 3), dtype=np.uint8)
    b = np.zeros((h, w, 3), dtype=np.uint8)
    a[::2, :, :] = 200  # horizontal stripes
    b[:, ::2, :] = 200  # vertical stripes
    assert _ssim_gray(a, a) > 0.999
    # Same mean and std, orthogonal structure -> true local SSIM must be low
    assert _ssim_gray(a, b) < 0.3


def test_morph_triangle_skips_degenerate_triangle():
    img1 = np.full((32, 32, 3), 100.0, dtype=np.float32)
    img2 = np.full((32, 32, 3), 200.0, dtype=np.float32)
    dst = np.full((32, 32, 3), 50.0, dtype=np.float32)
    collinear = [(2.0, 2.0), (10.0, 10.0), (20.0, 20.0)]
    morph_triangle(img1, img2, dst, collinear, collinear, collinear, 0.5)
    assert np.isfinite(dst).all()
    assert np.all(dst == 50.0)


def test_morph_align_faces_handles_single_landmark():
    eng = MorphEngine(engine="grid")
    img = np.zeros((64, 64, 3), dtype=np.uint8)
    one_pt = np.array([[32.0, 32.0]], dtype=np.float32)
    out1, out2, lm1, lm2 = eng.align_faces(img, img, one_pt, one_pt)
    assert out1.shape == img.shape
    assert out2.shape == img.shape
    assert len(lm1) == len(lm2)


# ── SigLIP ───────────────────────────────────────────────────────────────────


def test_siglip_uses_sigmoid_not_softmax():
    import torch

    class _FakeModel:
        def __call__(self, **_kwargs):
            return SimpleNamespace(logits_per_image=torch.tensor([[-5.0]]))

    class _FakeProcessor:
        def __call__(self, **_kwargs):
            return {"input_ids": torch.zeros((1, 2), dtype=torch.long)}

    scorer = SiglipScorer.__new__(SiglipScorer)
    scorer._device = "cpu"
    scorer._model = _FakeModel()
    scorer._processor = _FakeProcessor()

    probs_neg = scorer.score_labels(Image.new("RGB", (8, 8)), ["cat"])
    assert probs_neg.shape == (1,)
    assert float(probs_neg[0]) < 0.05  # softmax would wrongly return 1.0

    class _FakePosModel:
        def __call__(self, **_kwargs):
            return SimpleNamespace(logits_per_image=torch.tensor([[5.0]]))

    scorer._model = _FakePosModel()
    probs_pos = scorer.score_labels(Image.new("RGB", (8, 8)), ["cat"])
    assert float(probs_pos[0]) > 0.95


# ── Smart Studio ─────────────────────────────────────────────────────────────


def test_smart_studio_alpha_no_noise_amplification():
    low_noise = np.linspace(0.0, 0.01, 64, dtype=np.float32).reshape(1, 1, 8, 8)
    alpha = _alpha_array_from_ort_output(low_noise)
    assert int(alpha.max()) < 10


def test_smart_studio_8_digit_rgba_hex_preserves_alpha():
    fg = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    out = smart_crop_and_fit_canvas(
        fg,
        auto_crop=False,
        canvas_width=64,
        canvas_height=64,
        bg_mode="solid",
        bg_color_hex="#11223380",
    )
    r, g, b, a = out.getpixel((0, 0))
    assert (r, g, b) == (0x11, 0x22, 0x33)
    assert a == 0x80


# ── Resize & Renamer ─────────────────────────────────────────────────────────


def test_resize_format_aliases_and_white_alpha_composite():
    assert clean_resize_format("jpg") == "JPEG"
    assert clean_resize_format("tif") == "TIFF"

    transparent = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    out_jpg = ensure_saveable_mode(transparent, "JPEG")
    assert out_jpg.mode == "RGB"
    assert out_jpg.getpixel((0, 0)) == (255, 255, 255)


def test_renamer_sanitizes_invalid_chars_and_preserves_stem_on_empty():
    files = [Path("C:/x/orig.png")]
    pairs = compute_rename_pairs(files, [{"tip": "text", "deger": "a/b:c*"}], "_")
    assert pairs[0][1].name == "a_b_c_.png"

    pairs_empty = compute_rename_pairs(files, [{"tip": "text", "deger": "   "}], "_")
    assert pairs_empty[0][1].name == "orig.png"


# ── AI Classification & Hardware ─────────────────────────────────────────────


def test_ai_classification_windows_reserved_and_stem_excel_fallback():
    assert sanitize_folder_name("CON") == "CON_"
    assert sanitize_folder_name("nul") == "nul_"
    assert sanitize_folder_name("cats") == "cats"

    label_map = {"stim01": "cat", "exact.png": "dog"}
    assert resolve_label_from_excel_map("stim01.png", label_map, "unclassified") == "cat"
    assert resolve_label_from_excel_map("exact.png", label_map, "unclassified") == "dog"
    assert resolve_label_from_excel_map("missing.png", label_map, "unclassified") == "unclassified"


def test_input_lag_estimator_uses_exact_refresh_rate():
    est = InputLagEstimator()
    lag_60 = est.estimate_lag_ms(platform="windows", gpu_type="nvidia", vsync=True, refresh_rate_hz=60.0)
    lag_240 = est.estimate_lag_ms(platform="windows", gpu_type="nvidia", vsync=True, refresh_rate_hz=240.0)
    assert lag_240 < lag_60
    # estimate_lag_ms rounds return value to 1 decimal place
    assert (lag_60 - lag_240) == pytest.approx(6.2, abs=0.1)
