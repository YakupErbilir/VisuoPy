"""Depth Anything V2 monocular depth estimator, figure-ground metrics, and depth-guided blur."""

from __future__ import annotations

import logging
from typing import Any

import cv2
import numpy as np
from PIL import Image


def compute_depth_metrics(depth_norm: np.ndarray) -> dict[str, float]:
    """Compute figure-ground & scene depth complexity metrics from a ``[0, 1]`` depth map."""
    d = np.clip(np.asarray(depth_norm, dtype=np.float32), 0.0, 1.0)
    if d.ndim != 2 or d.size == 0:
        raise ValueError("depth_norm must be a non-empty 2D array")

    h, w = d.shape
    mean_v = float(np.mean(d))
    std_v = float(np.std(d))

    # Otsu foreground split on 8-bit quantized depth (higher = closer)
    d_u8 = np.clip(d * 255.0, 0.0, 255.0).astype(np.uint8)
    otsu_thr, _ = cv2.threshold(d_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    fg_ratio_pct = float(np.mean(d_u8 > otsu_thr)) * 100.0

    # Center 40% box vs outer 15% border surround
    cy1 = int(round(h * 0.30))
    cy2 = max(cy1 + 1, int(round(h * 0.70)))
    cx1 = int(round(w * 0.30))
    cx2 = max(cx1 + 1, int(round(w * 0.70)))
    center_mean = float(np.mean(d[cy1:cy2, cx1:cx2]))

    by = max(1, int(round(h * 0.15)))
    bx = max(1, int(round(w * 0.15)))
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:by, :] = True
    border_mask[-by:, :] = True
    border_mask[:, :bx] = True
    border_mask[:, -bx:] = True
    border_mean = float(np.mean(d[border_mask]))
    cs_diff = center_mean - border_mean

    # Mean Sobel gradient magnitude on normalized depth
    gx = cv2.Sobel(d, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(d, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = float(np.mean(np.sqrt(gx * gx + gy * gy)))

    return {
        "Depth_Mean": round(mean_v, 4),
        "Depth_Std": round(std_v, 4),
        "Depth_Foreground_Ratio_Pct": round(fg_ratio_pct, 2),
        "Depth_Center_Surround_Diff": round(cs_diff, 4),
        "Depth_Gradient_Complexity": round(grad_mag, 4),
    }


def render_depth_colormap_png(depth_norm: np.ndarray, *, max_edge: int = 960) -> bytes:
    """Render a normalized ``[0, 1]`` depth map as an Inferno colormap PNG."""
    d = np.clip(np.asarray(depth_norm, dtype=np.float32), 0.0, 1.0)
    h, w = d.shape[:2]
    if max_edge > 0 and max(h, w) > max_edge:
        scale = float(max_edge) / float(max(h, w))
        nw = max(1, int(round(w * scale)))
        nh = max(1, int(round(h * scale)))
        d = cv2.resize(d, (nw, nh), interpolation=cv2.INTER_AREA)
    d_u8 = np.clip(d * 255.0, 0.0, 255.0).astype(np.uint8)
    colored = cv2.applyColorMap(d_u8, cv2.COLORMAP_INFERNO)
    ok, buf = cv2.imencode(".png", colored)
    if not ok:
        raise RuntimeError("Failed to encode depth colormap PNG")
    return buf.tobytes()


def apply_depth_guided_blur(
    pil_img: Image.Image,
    depth_norm: np.ndarray,
    *,
    focus_threshold: float = 0.45,
    blur_strength: float = 12.0,
    invert_focus: bool = False,
) -> Image.Image:
    """Apply smooth depth-of-field blur driven by a normalized ``[0, 1]`` depth map.

    Higher depth values correspond to closer foreground regions by default.
    When ``invert_focus=True``, closer foreground is blurred and background stays sharp.
    """
    has_alpha = pil_img.mode in ("RGBA", "LA", "PA")
    rgba = pil_img.convert("RGBA")
    rgb = np.asarray(rgba.convert("RGB"), dtype=np.float32)
    h, w = rgb.shape[:2]

    d = np.clip(np.asarray(depth_norm, dtype=np.float32), 0.0, 1.0)
    if d.shape[0] != h or d.shape[1] != w:
        d = cv2.resize(d, (w, h), interpolation=cv2.INTER_LINEAR)

    thr = max(0.05, min(0.95, float(focus_threshold)))
    sigma = max(0.8, float(blur_strength))
    # Soft ramp width of 0.12 prevents harsh cutout seams.
    if invert_focus:
        blur_weight = np.clip((d - (thr - 0.06)) / 0.12, 0.0, 1.0)
    else:
        blur_weight = np.clip(((thr + 0.06) - d) / 0.12, 0.0, 1.0)

    blurred = cv2.GaussianBlur(rgb, (0, 0), sigmaX=sigma, sigmaY=sigma)
    w3 = blur_weight[:, :, None]
    out_rgb = np.clip(rgb * (1.0 - w3) + blurred * w3, 0.0, 255.0).astype(np.uint8)
    out_img = Image.fromarray(out_rgb, mode="RGB")
    if has_alpha:
        out_rgba = out_img.convert("RGBA")
        out_rgba.putalpha(rgba.getchannel("A"))
        return out_rgba
    return out_img


class DepthAnythingEstimator:
    """Monocular relative depth estimation via Depth Anything V2 (Apache-2.0)."""

    def __init__(self, model_id: str, device: str) -> None:
        from transformers import AutoImageProcessor, DepthAnythingForDepthEstimation

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor: Any = transformers_from_pretrained(
            AutoImageProcessor,
            model_id,
            component_label="DepthAnythingProcessor",
        )
        self._model: Any = transformers_from_pretrained(
            DepthAnythingForDepthEstimation,
            model_id,
            component_label="DepthAnythingForDepthEstimation",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=depth_anything_v2 model=%s torch_device=%s",
            model_id,
            device,
        )

    def predict_depth_map(self, pil_rgb: Any) -> np.ndarray:
        """Return a float32 ``[0, 1]`` relative depth map resized to ``(pil.height, pil.width)``."""
        import torch

        rgb = pil_rgb.convert("RGB")
        inputs = self._processor(images=rgb, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            outputs = self._model(**inputs)
            pred = outputs.predicted_depth
            resized = torch.nn.functional.interpolate(
                pred.unsqueeze(1),
                size=(rgb.height, rgb.width),
                mode="bicubic",
                align_corners=False,
            )
            arr = resized.squeeze().detach().float().cpu().numpy()

        vmin = float(np.min(arr))
        vmax = float(np.max(arr))
        if (vmax - vmin) > 1e-6:
            norm = (arr - vmin) / (vmax - vmin)
        else:
            norm = np.zeros_like(arr, dtype=np.float32)
        return np.clip(norm, 0.0, 1.0).astype(np.float32)
