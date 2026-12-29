"""Tests for Smart Studio pure domain engine (Qt-free)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from application.services.model_cache_service import vision_hf_model_ids
from domain.smart_studio.studio_engine import (
    get_studio_hardware_summary,
    inpaint_image_with_mask,
    is_studio_model_cached,
    list_bg_models,
    list_inpaint_modes,
    remove_background_rgba,
    smart_crop_and_fit_canvas,
)


def test_smart_studio_models_registered_in_hf_catalog():
    ids = set(vision_hf_model_ids())
    for expected in (
        "ZhengPeng7/BiRefNet",
        "ZhengPeng7/BiRefNet_HR",
        "Carve/LaMa-ONNX",
    ):
        assert expected in ids
    for removed in (
        "briaai/RMBG-1.4",
        "plemeri/InSPyReNet",
        "flannel/u2net-onnx",
    ):
        assert removed not in ids


def _px_tuple(img: Image.Image, x: int, y: int) -> tuple[int, ...]:
    px = img.getpixel((x, y))
    assert isinstance(px, tuple)
    return tuple(int(v) for v in px)


def test_smart_crop_and_fit_canvas_solid_and_transparent(tmp_path: Path):
    src = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(src)
    draw.rectangle([220, 260, 319, 309], fill=(220, 30, 40, 255))

    fitted_solid = smart_crop_and_fit_canvas(
        src,
        auto_crop=True,
        canvas_width=1000,
        canvas_height=1000,
        fill_ratio_pct=80,
        alignment="center",
        bg_mode="solid",
        bg_color_hex="#FFFFFF",
    )
    assert fitted_solid.size == (1000, 1000)
    assert _px_tuple(fitted_solid, 0, 0) == (255, 255, 255, 255)
    assert _px_tuple(fitted_solid, 500, 500)[0] > 180
    assert _px_tuple(fitted_solid, 500, 295) == (255, 255, 255, 255)
    assert _px_tuple(fitted_solid, 500, 305)[0] > 180

    fitted_trans = smart_crop_and_fit_canvas(
        src,
        auto_crop=True,
        canvas_width=500,
        canvas_height=500,
        fill_ratio_pct=80,
        alignment="bottom",
        bg_mode="transparent",
    )
    assert _px_tuple(fitted_trans, 0, 0) == (0, 0, 0, 0)
    assert _px_tuple(fitted_trans, 250, 400)[3] == 255

    bg_path = tmp_path / "custom_bg.png"
    Image.new("RGB", (600, 600), (20, 80, 160)).save(bg_path)
    fitted_custom = smart_crop_and_fit_canvas(
        src,
        auto_crop=True,
        canvas_width=400,
        canvas_height=400,
        fill_ratio_pct=60,
        alignment="top",
        bg_mode="image",
        bg_image_path=str(bg_path),
    )
    assert fitted_custom.size == (400, 400)
    assert _px_tuple(fitted_custom, 5, 5)[:3] == (20, 80, 160)


def test_opencv_magic_eraser_inpainting():
    img = Image.new("RGB", (120, 120), (40, 110, 200))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 55, 90, 65], fill=(0, 0, 0))

    mask = np.zeros((120, 120), dtype=np.uint8)
    mask[53:68, 28:93] = 255

    for mode in ("opencv_telea", "opencv_ns"):
        healed = inpaint_image_with_mask(img, mask, mode=mode, radius=5)
        assert healed.size == (120, 120)
        center_px = _px_tuple(healed, 60, 60)
        assert abs(center_px[2] - 200) < 25
        assert center_px[0] < 80


def test_strict_ai_cache_gate_blocks_when_uncached(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "empty_hf_cache"))

    for m in list_bg_models():
        assert m.requires_cache is True
        assert m.available is False
        assert not is_studio_model_cached(m.model_id)

    modes = {m.key: m for m in list_inpaint_modes()}
    assert modes["opencv_telea"].available is True
    assert modes["opencv_ns"].available is True
    assert modes["lama_ai"].requires_cache is True
    assert modes["lama_ai"].available is False

    sample = Image.new("RGB", (64, 64), (100, 120, 140))
    with pytest.raises(RuntimeError):
        remove_background_rgba(sample, model_key="birefnet_general")

    mask = np.ones((64, 64), dtype=np.uint8) * 255
    with pytest.raises(RuntimeError):
        inpaint_image_with_mask(sample, mask, mode="lama_ai")


def test_studio_hardware_summary_cpu():
    hw = get_studio_hardware_summary("cpu")
    assert hw["torch_device"] == "cpu"


def test_preview_smart_studio_returns_live_inpainted_image(tmp_path: Path):
    import base64
    import io

    from backend_api.batch_runners import preview_smart_studio_image

    src = tmp_path / "sample.png"
    img = Image.new("RGB", (120, 120), (40, 110, 200))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 55, 90, 65], fill=(0, 0, 0))
    img.save(src)

    mask_im = Image.new("L", (120, 120), 0)
    mdraw = ImageDraw.Draw(mask_im)
    mdraw.rectangle([28, 53, 93, 68], fill=255)
    mbuf = io.BytesIO()
    mask_im.save(mbuf, format="PNG")
    mask_url = "data:image/png;base64," + base64.b64encode(mbuf.getvalue()).decode("ascii")

    res = preview_smart_studio_image(
        {
            "image_path": str(src),
            "enable_inpaint": True,
            "inpaint_mode": "opencv_telea",
            "inpaint_radius": 5,
            "mask_data_url": mask_url,
            "enable_bg_remove": False,
            "enable_canvas_fit": True,
            "canvas_width": 200,
            "canvas_height": 200,
        }
    )
    assert res["before_width"] == 120 and res["before_height"] == 120
    assert res["after_width"] == 200 and res["after_height"] == 200
    assert res["bg_cache_hit"] is False
    assert isinstance(res["inpainted_data_url"], str)
    assert res["inpainted_data_url"].startswith("data:image/png;base64,")
