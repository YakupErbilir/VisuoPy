"""API tests for Phase 3: full Analyzer metrics, Editor SF/pipeline/save, Smart Studio options, IQE preview."""

from __future__ import annotations

import base64
import io
import time
from pathlib import Path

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


def _make_textured_png(path: Path, size: tuple[int, int] = (128, 96)) -> Path:
    img = Image.new("RGB", size, color=(80, 120, 160))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, 64, 72], fill=(220, 80, 60))
    draw.ellipse([72, 24, 112, 68], fill=(60, 200, 120))
    img.save(path, format="PNG")
    return path


def test_analyzer_all_deterministic_metrics_and_max_edge(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    src = _make_textured_png(tmp_path / "tex.png", size=(160, 120))
    out = tmp_path / "an_out"
    client = TestClient(create_app(cache_dir=tmp_path / "hf"))

    all_metrics = [
        "mean_luminance",
        "rms_contrast",
        "brightness_uniformity",
        "laplacian_var",
        "quality_score",
        "sf_slope",
        "fft_spectrum",
        "entropy",
        "edge_density",
        "symmetry",
        "texture_analysis",
        "gradient_magnitude",
        "color_means",
        "hue_sat",
        "color_variance",
        "dominant_colors",
        "color_harmony",
        "chroma_dist",
        "saliency",
        "noise_estimate",
        "psnr",
        "aspect_ratio",
        "exif",
    ]
    resp = client.post(
        "/api/jobs/analyzer",
        json={
            "single_file": str(src),
            "output_dir": str(out),
            "metrics": all_metrics,
            "max_edge": 96,
            "image_ppd": 32.0,
            "export_format": "csv",
        },
    )
    assert resp.status_code == 200
    done = _wait_for_job(client, resp.json()["job_id"])
    assert done["status"] == "completed"
    row = done["result"]["preview_rows"][0]
    assert row["Width"] == 96
    for expected in (
        "Mean_Luminance",
        "RMS_Contrast",
        "Mean_R",
        "Visual_Complexity_Entropy",
        "Edge_Density",
        "Symmetry_Horizontal_Corr",
        "Aspect_Ratio",
        "Sharpness_Score",
        "Brightness_Uniformity_Ratio",
        "Estimated_Noise_Std",
        "Dominant_Color_1",
        "Harmony_Complementary_Score",
        "Chroma_Mean",
        "PSNR_vs_Blur",
        "FFT_Low_Freq_Energy",
        "LBP_Entropy",
        "Gradient_Mean",
        "Saliency_Peak",
    ):
        assert expected in row, f"Missing column: {expected}"


def test_editor_sf_pipeline_blur_and_save_single(tmp_path: Path) -> None:
    src = _make_textured_png(tmp_path / "ed.png")
    out = tmp_path / "ed_out"
    client = TestClient(create_app(cache_dir=tmp_path / "hf"))

    prev = client.post(
        "/api/preview/editor",
        json={
            "image_path": str(src),
            "do_sf": True,
            "sf_batch_mode": 2,
            "sf_screen_w_px": 1920,
            "sf_screen_w_cm": 52.7,
            "sf_view_dist_cm": 57.0,
            "sf_cutoff_cpd": 4.0,
            "sf_order": 3,
            "do_blur_sharpen": True,
            "blur_sharpen_val": -12.0,
        },
    )
    assert prev.status_code == 200
    assert prev.json()["after_data_url"].startswith("data:image/png;base64,")

    pipe_prev = client.post(
        "/api/preview/editor",
        json={
            "image_path": str(src),
            "use_pipeline": True,
            "pipeline_steps": [
                {"type": "grayscale", "params": {}},
                {"type": "noise", "params": {"type": "gaussian", "intensity": 8}},
            ],
        },
    )
    assert pipe_prev.status_code == 200

    saved = client.post(
        "/api/editor/save-single",
        json={
            "image_path": str(src),
            "output_dir": str(out),
            "do_grayscale": True,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["ok"] is True
    assert Path(saved.json()["output_path"]).is_file()


def test_smart_studio_modes_and_iqe_preview_gate(tmp_path: Path) -> None:
    src = _make_textured_png(tmp_path / "st.png")
    bg = _make_textured_png(tmp_path / "bg.png", size=(200, 200))
    client = TestClient(create_app(cache_dir=tmp_path / "hf"))

    # Create tiny binary mask
    mask_im = Image.new("L", (128, 96), color=0)
    ImageDraw.Draw(mask_im).rectangle([20, 20, 40, 40], fill=255)
    buf = io.BytesIO()
    mask_im.save(buf, format="PNG")
    mask_url = f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

    p_trans = client.post(
        "/api/preview/smart-studio",
        json={
            "image_path": str(src),
            "enable_bg_remove": False,
            "enable_inpaint": True,
            "inpaint_mode": "opencv_ns",
            "mask_data_url": mask_url,
            "bg_mode": "transparent",
            "alignment": "top",
        },
    )
    assert p_trans.status_code == 200

    p_img = client.post(
        "/api/preview/smart-studio",
        json={
            "image_path": str(src),
            "enable_bg_remove": False,
            "bg_mode": "image",
            "bg_image_path": str(bg),
        },
    )
    assert p_img.status_code == 200

    # IQE preview gated when model cache is empty
    iqe_prev = client.post(
        "/api/preview/iqe",
        json={"image_path": str(src), "model_key": "restormer"},
    )
    assert iqe_prev.status_code == 409
