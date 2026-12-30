"""DeepGaze IIE neural human fixation prediction & saliency overlay rendering."""

from __future__ import annotations

import importlib
import logging
import math
import sys
import types
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from domain.use_cases.model_cache_paths import model_cache_dir_for
from domain.use_cases.spatial_layout import _quadrant_3x3


def ensure_boltons_compat_shim() -> None:
    """Inject a tiny ``boltons.cacheutils.LRU`` shim if ``boltons`` is not installed."""
    if "boltons.cacheutils" in sys.modules:
        return
    try:
        importlib.import_module("boltons.cacheutils")
        return
    except Exception:
        pass

    class _MiniLRU(dict[Any, Any]):
        def __init__(self, max_size: int = 128, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.max_size = max_size

        def __setitem__(self, key: Any, value: Any) -> None:
            if len(self) >= self.max_size and key not in self:
                try:
                    oldest = next(iter(self))
                    del self[oldest]
                except StopIteration:
                    pass
            super().__setitem__(key, value)

    boltons_mod = sys.modules.get("boltons")
    if boltons_mod is None:
        boltons_mod = types.ModuleType("boltons")
        sys.modules["boltons"] = boltons_mod
    cache_mod = types.ModuleType("boltons.cacheutils")
    setattr(cache_mod, "LRU", _MiniLRU)
    setattr(boltons_mod, "cacheutils", cache_mod)
    sys.modules["boltons.cacheutils"] = cache_mod


def compute_fixation_metrics(
    prob_map: np.ndarray,
    *,
    itti_map: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute gaze distribution statistics from a non-negative fixation map."""
    arr = np.maximum(0.0, np.asarray(prob_map, dtype=np.float64))
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("prob_map must be a non-empty 2D array")

    total = float(np.sum(arr))
    if total <= 1e-12:
        p = np.full_like(arr, 1.0 / float(arr.size))
    else:
        p = arr / total

    h, w = p.shape
    flat_idx = int(np.argmax(p))
    py, px = divmod(flat_idx, w)
    peak_x_norm = (px + 0.5) / float(w)
    peak_y_norm = (py + 0.5) / float(h)
    peak_region = _quadrant_3x3(peak_x_norm, peak_y_norm)

    # Shannon entropy (bits) and normalized entropy [0, 1]
    nz = p[p > 1e-15]
    entropy_bits = float(-np.sum(nz * np.log2(nz)))
    max_bits = math.log2(max(2, p.size))
    entropy_norm = max(0.0, min(1.0, entropy_bits / max_bits))

    # Central 1/3 x 1/3 probability mass (%)
    cy1, cy2 = h // 3, max((h // 3) + 1, (2 * h) // 3)
    cx1, cx2 = w // 3, max((w // 3) + 1, (2 * w) // 3)
    center_mass_pct = float(np.sum(p[cy1:cy2, cx1:cx2])) * 100.0

    # Top-10% salient pixel probability mass (%)
    flat_sorted = np.sort(p.ravel())[::-1]
    k_top = max(1, int(round(p.size * 0.10)))
    top10_pct = float(np.sum(flat_sorted[:k_top])) * 100.0

    out: dict[str, Any] = {
        "DeepGaze_Peak_X_Norm": round(peak_x_norm, 4),
        "DeepGaze_Peak_Y_Norm": round(peak_y_norm, 4),
        "DeepGaze_Peak_Region": peak_region,
        "DeepGaze_Entropy_Bits": round(entropy_bits, 4),
        "DeepGaze_Entropy_Norm": round(entropy_norm, 4),
        "DeepGaze_Center_Mass_Pct": round(center_mass_pct, 2),
        "DeepGaze_Top10_Concentration_Pct": round(top10_pct, 2),
    }

    if itti_map is not None:
        it = np.asarray(itti_map, dtype=np.float64)
        if it.shape != arr.shape:
            it = np.asarray(
                cv2.resize(it, (w, h), interpolation=cv2.INTER_LINEAR),
                dtype=np.float64,
            )
        p_flat = p.ravel() - float(np.mean(p))
        i_flat = it.ravel() - float(np.mean(it))
        denom = float(np.linalg.norm(p_flat) * np.linalg.norm(i_flat))
        corr = float(np.dot(p_flat, i_flat) / denom) if denom > 1e-12 else 0.0
        out["DeepGaze_Itti_Correlation"] = round(max(-1.0, min(1.0, corr)), 4)

    return out


def render_saliency_overlay_png(
    bgr: np.ndarray,
    prob_map: np.ndarray,
    *,
    max_edge: int = 960,
) -> bytes:
    """Blend a Turbo heatmap fixation prediction onto ``bgr`` with peak crosshair marker."""
    canvas = bgr.copy()
    h, w = canvas.shape[:2]
    arr = np.maximum(0.0, np.asarray(prob_map, dtype=np.float32))
    if arr.shape[0] != h or arr.shape[1] != w:
        arr = cv2.resize(arr, (w, h), interpolation=cv2.INTER_LINEAR)

    if max_edge > 0 and max(h, w) > max_edge:
        scale = float(max_edge) / float(max(h, w))
        nw = max(1, int(round(w * scale)))
        nh = max(1, int(round(h * scale)))
        canvas = cv2.resize(canvas, (nw, nh), interpolation=cv2.INTER_AREA)
        arr = cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_AREA)

    amax = float(np.max(arr))
    norm = arr / amax if amax > 1e-8 else np.zeros_like(arr)
    heat_u8 = np.clip(norm * 255.0, 0.0, 255.0).astype(np.uint8)
    heat_bgr = cv2.applyColorMap(heat_u8, cv2.COLORMAP_TURBO)
    blended = cv2.addWeighted(canvas, 0.55, heat_bgr, 0.45, 0.0)

    # Peak fixation crosshair
    flat_idx = int(np.argmax(norm))
    py, px = divmod(flat_idx, norm.shape[1])
    cv2.circle(blended, (px, py), 10, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.drawMarker(
        blended,
        (px, py),
        (255, 255, 255),
        markerType=cv2.MARKER_CROSS,
        markerSize=16,
        thickness=1,
        line_type=cv2.LINE_AA,
    )

    ok, buf = cv2.imencode(".png", blended)
    if not ok:
        raise RuntimeError("Failed to encode saliency overlay PNG")
    return buf.tobytes()


class DeepGazeSaliencyPredictor:
    """Offline wrapper around cached ``matthias-k/DeepGaze`` DeepGazeIIE weights."""

    def __init__(self, model_id: str, device: str) -> None:
        import torch

        cache_dir = model_cache_dir_for(model_id)
        if not cache_dir.is_dir():
            raise RuntimeError(
                f"DeepGaze IIE cache directory missing: {cache_dir}. Download it from Model Manager."
            )

        # Locate cached hub repo and MIT1003 centerbias log-density prior
        hub_repos = list(cache_dir.rglob("hubconf.py"))
        if not hub_repos:
            raise RuntimeError(
                "DeepGaze IIE torch.hub repository missing in local cache. Re-download from Model Manager."
            )
        repo_dir = hub_repos[0].parent

        cb_matches = list(cache_dir.rglob("centerbias_mit1003.npy"))
        self._centerbias_template: np.ndarray | None = None
        if cb_matches:
            self._centerbias_template = np.load(str(cb_matches[0])).astype(np.float32)

        ensure_boltons_compat_shim()
        prev_hub = torch.hub.get_dir()
        hub_root = repo_dir.parent
        try:
            torch.hub.set_dir(str(hub_root))
            self._model: Any = torch.hub.load(
                str(repo_dir),
                "DeepGazeIIE",
                source="local",
                pretrained=True,
            )
        finally:
            torch.hub.set_dir(prev_hub)

        self._device = device
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=deepgaze_iie model=%s torch_device=%s",
            model_id,
            device,
        )

    def predict_saliency_map(self, pil_rgb: Any) -> np.ndarray:
        """Return a normalized ``[0, 1]`` float32 fixation density map matching input size."""
        import torch
        from scipy.special import logsumexp

        rgb = np.asarray(pil_rgb.convert("RGB"), dtype=np.float32)
        h, w = rgb.shape[:2]

        # Build log-density centerbias matching target resolution
        if self._centerbias_template is not None:
            cb = np.asarray(
                cv2.resize(
                    self._centerbias_template,
                    (w, h),
                    interpolation=cv2.INTER_LINEAR,
                ),
                dtype=np.float32,
            )
            lse = logsumexp(cb)
            cb = cb - float(np.asarray(lse).item())
        else:
            cb = np.zeros((h, w), dtype=np.float32)

        img_t = torch.from_numpy(np.transpose(rgb, (2, 0, 1))[None, ...]).to(self._device)
        cb_t = torch.from_numpy(cb[None, ...]).to(self._device)

        with torch.inference_mode():
            log_density = self._model(img_t, cb_t)
            density = torch.exp(log_density).squeeze().detach().float().cpu().numpy()

        dmax = float(np.max(density))
        if dmax > 1e-12:
            norm = density / dmax
        else:
            norm = np.zeros((h, w), dtype=np.float32)
        return np.clip(norm, 0.0, 1.0).astype(np.float32)
