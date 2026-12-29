"""
Akıllı Stüdyo (Smart Studio) — Arka plan kaldırma, akıllı tuval yerleştirme ve
nesne/metin silme (Magic Eraser / Inpainting) çekirdek motoru.

Tüm yapay zeka modelleri yalnızca Ayarlar → AI Model Önbelleği üzerinden
yerel Hugging Face önbelleğine indirilmişse çalıştırılır (çevrimdışı ilkeli).
"""

from __future__ import annotations

import io
import logging
import os
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageColor, ImageOps

from domain.use_cases.model_cache_paths import model_cache_dir_for
from domain.use_cases.vision_semantic.device_util import (
    onnxruntime_runtime_summary,
    pick_torch_device,
    torch_runtime_summary,
)
from utils.config_manager import (
    default_vision_studio_birefnet_hf_id,
    default_vision_studio_inspyrenet_hf_id,
    default_vision_studio_lama_hf_id,
    default_vision_studio_rmbg_hf_id,
    default_vision_studio_u2net_hf_id,
)

_logger = logging.getLogger(__name__)

_WEIGHT_SUFFIXES = (".onnx", ".safetensors", ".bin", ".pth", ".pt")
_SESSION_LOCK = threading.Lock()
_ORT_SESSION_CACHE: dict[tuple[str, tuple[str, ...]], Any] = {}
_TORCH_MODEL_CACHE: dict[tuple[str, str], Any] = {}


@dataclass(frozen=True)
class StudioModelMeta:
    key: str
    task: str  # "bg_remove" | "inpaint"
    label: str
    model_id: str
    requires_cache: bool
    available: bool
    recommended: bool = False


def _find_weight_files(cache_dir: Path) -> list[Path]:
    """Return non-empty model weight files under a local HF cache directory."""
    if not cache_dir.is_dir():
        return []
    found: list[Path] = []
    # Check snapshots/<rev> first, then cache root
    snapshots_dir = cache_dir / "snapshots"
    search_roots = [snapshots_dir, cache_dir] if snapshots_dir.is_dir() else [cache_dir]
    for root in search_roots:
        for ext in _WEIGHT_SUFFIXES:
            for p in root.rglob(f"*{ext}"):
                try:
                    if p.is_file() and p.stat().st_size > 1024:
                        found.append(p)
                except OSError:
                    continue
        if found:
            break
    # Prefer onnx/model.onnx or root model.onnx deterministically
    found.sort(key=lambda p: (0 if p.suffix.lower() == ".onnx" else 1, len(p.parts), p.name))
    return found


def is_studio_model_cached(model_id: str) -> bool:
    """True only when local HF cache has at least one valid weight artifact."""
    if not model_id:
        return False
    try:
        cache_dir = model_cache_dir_for(model_id)
        return len(_find_weight_files(cache_dir)) > 0
    except Exception:
        return False


def _resolve_snapshot_dir(model_id: str) -> Path | None:
    cache_dir = model_cache_dir_for(model_id)
    if not cache_dir.is_dir():
        return None
    snapshots = cache_dir / "snapshots"
    if snapshots.is_dir():
        candidates = [d for d in snapshots.iterdir() if d.is_dir()]
        if candidates:
            candidates.sort(key=lambda d: d.stat().st_mtime, reverse=True)
            for cand in candidates:
                if any(cand.rglob("*")):
                    return cand
    return cache_dir


def list_bg_models() -> list[StudioModelMeta]:
    """Available background-removal model definitions and local cache readiness."""
    specs = [
        ("birefnet_general", "BiRefNet-General (En Keskin / Tavsiye)", default_vision_studio_birefnet_hf_id(), True),
        ("rmbg_1_4", "BRIA RMBG-1.4 (Stüdyo / E-Ticaret)", default_vision_studio_rmbg_hf_id(), False),
        ("inspyrenet", "InSPyReNet (Yüksek Çözünürlük / Az Halo)", default_vision_studio_inspyrenet_hf_id(), False),
        ("u2net", "U2-Net (Hafif / Düşük Sistem)", default_vision_studio_u2net_hf_id(), False),
    ]
    out: list[StudioModelMeta] = []
    for key, label, model_id, rec in specs:
        out.append(
            StudioModelMeta(
                key=key,
                task="bg_remove",
                label=label,
                model_id=model_id,
                requires_cache=True,
                available=is_studio_model_cached(model_id),
                recommended=rec,
            )
        )
    return out


def list_inpaint_modes() -> list[StudioModelMeta]:
    """Available Magic Eraser / Inpainting modes."""
    lama_id = default_vision_studio_lama_hf_id()
    return [
        StudioModelMeta(
            key="opencv_telea",
            task="inpaint",
            label="Mod A: Hızlı Algoritmik Silgi (OpenCV Telea)",
            model_id="opencv-telea",
            requires_cache=False,
            available=True,
            recommended=False,
        ),
        StudioModelMeta(
            key="opencv_ns",
            task="inpaint",
            label="Mod A+: Navier-Stokes Algoritmik (OpenCV NS)",
            model_id="opencv-ns",
            requires_cache=False,
            available=True,
            recommended=False,
        ),
        StudioModelMeta(
            key="lama_ai",
            task="inpaint",
            label="Mod B: Yerel Yapay Zeka Silgisi (LaMa AI)",
            model_id=lama_id,
            requires_cache=True,
            available=is_studio_model_cached(lama_id),
            recommended=True,
        ),
    ]


@lru_cache(maxsize=8)
def _cached_hardware_summary(pref: str) -> dict[str, Any]:
    t_sum = torch_runtime_summary()
    o_sum = onnxruntime_runtime_summary()

    if pref == "cpu":
        selected_torch = "cpu"
    elif pref == "cuda":
        selected_torch = pick_torch_device("cuda")
    else:
        selected_torch = pick_torch_device(None)

    providers = resolve_ort_providers(pref)
    gpu_accel = (
        selected_torch in ("cuda", "mps")
        or any(p != "CPUExecutionProvider" for p in providers)
    )
    return {
        "device_pref": pref,
        "torch_device": selected_torch,
        "cuda_available": t_sum.get("cuda_available") == "true",
        "ort_providers": list(providers),
        "ort_available_providers": o_sum.get("providers", ""),
        "gpu_accelerated": gpu_accel,
    }


def get_studio_hardware_summary(device_pref: str = "auto") -> dict[str, Any]:
    """Return Torch + ONNX Runtime hardware summary for UI badges & runtime selection."""
    pref = str(device_pref or "auto").strip().lower()
    if pref not in ("auto", "cuda", "cpu"):
        pref = "auto"
    cached = _cached_hardware_summary(pref)
    out = dict(cached)
    out["ort_providers"] = list(cached.get("ort_providers", ()))
    return out


def resolve_ort_providers(device_pref: str = "auto") -> list[str]:
    """Choose ONNX Runtime execution providers ordered by preference and availability."""
    pref = str(device_pref or "auto").strip().lower()
    if pref == "cpu":
        return ["CPUExecutionProvider"]
    try:
        import onnxruntime as ort

        avail = list(ort.get_available_providers())
    except Exception:
        return ["CPUExecutionProvider"]

    priority = [
        "CUDAExecutionProvider",
        "DmlExecutionProvider",
        "ROCMExecutionProvider",
        "CoreMLExecutionProvider",
        "CPUExecutionProvider",
    ]
    if pref == "cuda":
        ordered = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
        return ordered or ["CPUExecutionProvider"]

    ordered = [p for p in priority if p in avail]
    if "CPUExecutionProvider" not in ordered:
        ordered.append("CPUExecutionProvider")
    return ordered


def _get_ort_session(onnx_path: Path, providers: list[str]):
    key = (str(onnx_path.resolve()), tuple(providers))
    with _SESSION_LOCK:
        if key in _ORT_SESSION_CACHE:
            return _ORT_SESSION_CACHE[key]
        import onnxruntime as ort

        try:
            sess = ort.InferenceSession(str(onnx_path), providers=providers)
        except Exception:
            so = ort.SessionOptions()
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
            sess = ort.InferenceSession(str(onnx_path), sess_options=so, providers=providers)
        _ORT_SESSION_CACHE[key] = sess
        return sess


def _require_cached_model_meta(meta_list: list[StudioModelMeta], key: str) -> StudioModelMeta:
    k = str(key or "").strip().lower()
    for m in meta_list:
        if m.key == k:
            if m.requires_cache and not m.available:
                raise RuntimeError(
                    f"Model yerel önbellekte bulunamadı: {m.model_id}. "
                    "Lütfen Ayarlar → AI Model Önbelleği bölümünden indirin."
                )
            return m
    raise ValueError(f"Desteklenmeyen Akıllı Stüdyo modeli: {key}")


def _sigmoid(x: np.ndarray) -> np.ndarray:
    x_clip = np.clip(x.astype(np.float32), -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-x_clip))


def _alpha_array_from_ort_output(raw_out: np.ndarray) -> np.ndarray:
    arr = np.asarray(raw_out, dtype=np.float32)
    while arr.ndim > 2:
        # Handle (B, C, H, W) or (1, 1, H, W)
        arr = arr[0]
    vmin = float(np.min(arr))
    vmax = float(np.max(arr))
    if vmin < 0.0 or vmax > 1.0:
        arr = _sigmoid(arr)
        vmin = float(np.min(arr))
        vmax = float(np.max(arr))
    # Only stretch dynamic range when a meaningful foreground signal is present;
    # avoid amplifying empty-background noise [0.001, 0.01] to full white (255).
    if vmax > 0.05 and (vmax - vmin) > 0.05:
        arr = (arr - vmin) / (vmax - vmin)
    return np.clip(arr * 255.0, 0.0, 255.0).astype(np.uint8)


def _run_bg_onnx(
    rgb_img: Image.Image,
    onnx_path: Path,
    model_key: str,
    device_pref: str,
) -> np.ndarray:
    providers = resolve_ort_providers(device_pref)
    sess = _get_ort_session(onnx_path, providers)
    inp_meta = sess.get_inputs()[0]
    shape = inp_meta.shape  # Typically [N, 3, H, W]

    default_res = 320 if model_key == "u2net" else 1024
    in_h = shape[2] if len(shape) >= 4 and isinstance(shape[2], int) and shape[2] > 0 else default_res
    in_w = shape[3] if len(shape) >= 4 and isinstance(shape[3], int) and shape[3] > 0 else default_res

    resized = rgb_img.resize((in_w, in_h), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32) / 255.0

    if model_key == "rmbg_1_4":
        mean = np.array([0.5, 0.5, 0.5], dtype=np.float32)
        std = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    else:
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)

    norm = (arr - mean) / std
    chw = np.transpose(norm, (2, 0, 1))[None, ...].astype(np.float32)
    outputs = sess.run(None, {inp_meta.name: chw})
    # Pick last or primary saliency map output
    pred = outputs[0] if model_key != "birefnet_general" or len(outputs) == 1 else outputs[-1]
    matte_small = _alpha_array_from_ort_output(pred)
    matte_img = Image.fromarray(matte_small, mode="L").resize(
        (rgb_img.width, rgb_img.height), Image.Resampling.LANCZOS
    )
    return np.asarray(matte_img, dtype=np.uint8)


def _run_bg_transformers(
    rgb_img: Image.Image,
    snap_dir: Path,
    model_id: str,
    model_key: str,
    device_pref: str,
) -> np.ndarray:
    import torch
    from transformers import AutoModelForImageSegmentation

    explicit = None if device_pref == "auto" else device_pref
    device = pick_torch_device(explicit)
    cache_key = (model_id, device)
    with _SESSION_LOCK:
        model = _TORCH_MODEL_CACHE.get(cache_key)
        if model is None:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            model = AutoModelForImageSegmentation.from_pretrained(
                str(snap_dir),
                trust_remote_code=True,
                local_files_only=True,
            )
            model.to(device)
            model.eval()
            _TORCH_MODEL_CACHE[cache_key] = model

    res = 320 if model_key == "u2net" else 1024
    resized = rgb_img.resize((res, res), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    if model_key == "rmbg_1_4":
        mean = np.array([0.5, 0.5, 0.5], dtype=np.float32)
        std = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    else:
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    chw = np.transpose((arr - mean) / std, (2, 0, 1))[None, ...].astype(np.float32)
    model_dtype = next((p.dtype for p in model.parameters()), torch.float32)
    tensor = torch.from_numpy(chw).to(device=device, dtype=model_dtype)
    with torch.no_grad():
        preds = model(tensor)
        if isinstance(preds, (list, tuple)):
            pred_t = preds[-1]
            if isinstance(pred_t, (list, tuple)):
                pred_t = pred_t[0]
        elif hasattr(preds, "logits"):
            pred_t = preds.logits
        else:
            pred_t = preds
        if isinstance(pred_t, (list, tuple)):
            pred_t = pred_t[0]
        raw_np = pred_t.squeeze().detach().float().cpu().numpy()
        vmin_r, vmax_r = float(raw_np.min()), float(raw_np.max())
        if vmin_r < 0.0 or vmax_r > 1.0:
            raw_np = _sigmoid(raw_np)

    vmin, vmax = float(raw_np.min()), float(raw_np.max())
    if vmax > 0.05 and (vmax - vmin) > 0.05:
        raw_np = (raw_np - vmin) / (vmax - vmin)
    matte_small = np.clip(raw_np * 255.0, 0.0, 255.0).astype(np.uint8)
    matte_img = Image.fromarray(matte_small, mode="L").resize(
        (rgb_img.width, rgb_img.height), Image.Resampling.LANCZOS
    )
    return np.asarray(matte_img, dtype=np.uint8)


def _refine_alpha(alpha_u8: np.ndarray, erode_px: int = 0, feather_px: int = 0) -> np.ndarray:
    refined = alpha_u8.copy()
    er = max(0, int(erode_px))
    if er > 0:
        k = er * 2 + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        refined = cv2.erode(refined, kernel, iterations=1)
    ft = max(0, int(feather_px))
    if ft > 0:
        k = ft * 2 + 1
        refined = cv2.GaussianBlur(refined, (k, k), sigmaX=max(0.5, ft * 0.65))
    return refined


def compute_raw_bg_alpha(
    image: Image.Image,
    *,
    model_key: str = "birefnet_general",
    device_pref: str = "auto",
) -> np.ndarray:
    """
    Compute the unrefined uint8 alpha matte (H, W) for ``image`` using a locally
    cached AI model. Separated from edge refinement so previews can cache the
    heavy inference output across erode/feather/canvas/bg tweaks.
    """
    meta = _require_cached_model_meta(list_bg_models(), model_key)
    cache_dir = model_cache_dir_for(meta.model_id)
    weights = _find_weight_files(cache_dir)
    if not weights:
        raise RuntimeError(
            f"Model ağırlıkları bulunamadı: {meta.model_id}. "
            "Ayarlar → AI Model Önbelleği bölümünden indirin."
        )

    rgb_src = image.convert("RGB")
    onnx_weights = [w for w in weights if w.suffix.lower() == ".onnx"]
    if onnx_weights:
        return _run_bg_onnx(rgb_src, onnx_weights[0], meta.key, device_pref)

    snap_dir = _resolve_snapshot_dir(meta.model_id)
    if snap_dir is None:
        raise RuntimeError(f"Yerel model snapshot klasörü okunamadı: {meta.model_id}")

    if meta.key == "inspyrenet":
        import importlib

        try:
            tb_mod = importlib.import_module("transparent_background")
            Remover = getattr(tb_mod, "Remover")
        except Exception:
            cfg_path = snap_dir / "config.json"
            has_model_type = False
            if cfg_path.is_file():
                try:
                    import json as _json
                    has_model_type = "model_type" in _json.loads(cfg_path.read_text(encoding="utf-8"))
                except Exception:
                    has_model_type = False
            if not has_model_type:
                raise RuntimeError(
                    "InSPyReNet modeli için opsiyonel 'transparent-background' paketi gereklidir "
                    "(pip install transparent-background) veya BiRefNet General / BRIA RMBG-1.4 seçin."
                )
        else:
            pth_weights = sorted(
                (w for w in weights if w.suffix.lower() in (".pth", ".pt")),
                key=lambda p: (0 if "ckpt_base" in p.name.lower() else 1, len(str(p))),
            )
            ckpt_arg = str(pth_weights[0]) if pth_weights else None
            explicit = None if device_pref == "auto" else device_pref
            device = pick_torch_device(explicit)
            cache_key = (f"inspyrenet::{ckpt_arg}", device)
            with _SESSION_LOCK:
                remover = _TORCH_MODEL_CACHE.get(cache_key)
                if remover is None:
                    remover = Remover(ckpt=ckpt_arg, device=device) if ckpt_arg else Remover(device=device)
                    _TORCH_MODEL_CACHE[cache_key] = remover
            out_rgba = remover.process(rgb_src, type="rgba")
            return np.asarray(out_rgba.convert("RGBA").getchannel("A"), dtype=np.uint8)

    return _run_bg_transformers(rgb_src, snap_dir, meta.model_id, meta.key, device_pref)


def apply_alpha_matte_rgba(
    image: Image.Image,
    raw_alpha_u8: np.ndarray,
    *,
    alpha_erode_px: int = 0,
    alpha_feather_px: int = 0,
) -> Image.Image:
    """Refine ``raw_alpha_u8`` and multiply it with ``image``'s existing alpha."""
    rgba_src = image.convert("RGBA")
    matte = raw_alpha_u8
    if matte.shape[1] != rgba_src.width or matte.shape[0] != rgba_src.height:
        matte = cv2.resize(matte, (rgba_src.width, rgba_src.height), interpolation=cv2.INTER_LINEAR)
    refined = _refine_alpha(matte, erode_px=alpha_erode_px, feather_px=alpha_feather_px)
    existing_alpha = np.asarray(rgba_src.getchannel("A"), dtype=np.float32) / 255.0
    combined_alpha = np.clip(refined.astype(np.float32) * existing_alpha, 0.0, 255.0).astype(np.uint8)
    out_rgba = rgba_src.copy()
    out_rgba.putalpha(Image.fromarray(combined_alpha, mode="L"))
    return out_rgba


def remove_background_rgba(
    image: Image.Image,
    *,
    model_key: str = "birefnet_general",
    device_pref: str = "auto",
    alpha_erode_px: int = 0,
    alpha_feather_px: int = 0,
) -> Image.Image:
    """
    Remove background from ``image`` using a locally cached AI model.
    Strictly blocks if the selected model is missing from the local HF cache.
    """
    raw_alpha_u8 = compute_raw_bg_alpha(
        image,
        model_key=model_key,
        device_pref=device_pref,
    )
    return apply_alpha_matte_rgba(
        image,
        raw_alpha_u8,
        alpha_erode_px=alpha_erode_px,
        alpha_feather_px=alpha_feather_px,
    )


def smart_crop_and_fit_canvas(
    image: Image.Image,
    *,
    auto_crop: bool = True,
    alpha_threshold: int = 10,
    canvas_width: int = 1000,
    canvas_height: int = 1000,
    fill_ratio_pct: int = 80,
    alignment: str = "center",
    bg_mode: str = "solid",
    bg_color_hex: str = "#FFFFFF",
    bg_image_path: str = "",
) -> Image.Image:
    """
    Trim empty transparent margins with ``getbbox()``, proportionally scale the subject
    using ``ImageOps.contain(..., LANCZOS)``, and composite onto transparent/solid/custom bg.
    """
    subject = image.convert("RGBA")

    if auto_crop:
        thr = max(0, min(254, int(alpha_threshold)))
        alpha = subject.getchannel("A")
        if thr > 0:
            alpha = alpha.point(lambda p, t=thr: p if p > t else 0)
        bbox = alpha.getbbox()
        if bbox is not None:
            subject = subject.crop(bbox)

    cw = max(16, int(canvas_width))
    ch = max(16, int(canvas_height))
    ratio = max(10, min(100, int(fill_ratio_pct))) / 100.0
    target_w = max(1, round(cw * ratio))
    target_h = max(1, round(ch * ratio))

    fitted = ImageOps.contain(subject, (target_w, target_h), method=Image.Resampling.LANCZOS)

    align = str(alignment or "center").strip().lower()
    offset_x = (cw - fitted.width) // 2
    pad_y = max(0, (ch - target_h) // 2)
    if align == "top":
        offset_y = max(0, min(ch - fitted.height, pad_y))
    elif align == "bottom":
        offset_y = max(0, ch - fitted.height - pad_y)
    else:
        offset_y = (ch - fitted.height) // 2

    mode = str(bg_mode or "solid").strip().lower()
    if mode == "transparent":
        base_canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    elif mode == "image":
        bg_path = Path(str(bg_image_path or "").strip())
        if not bg_path.is_file():
            raise ValueError(f"Özel arka plan görseli bulunamadı: {bg_image_path}")
        with Image.open(bg_path) as bg_im:
            base_canvas = ImageOps.fit(
                bg_im.convert("RGBA"),
                (cw, ch),
                method=Image.Resampling.LANCZOS,
            )
    else:
        hex_str = str(bg_color_hex or "#FFFFFF").strip()
        try:
            rgb = ImageColor.getrgb(hex_str)
            if len(rgb) == 4:
                rgba_fill = (rgb[0], rgb[1], rgb[2], rgb[3])
            else:
                rgba_fill = (rgb[0], rgb[1], rgb[2], 255)
        except ValueError:
            rgba_fill = (255, 255, 255, 255)
        base_canvas = Image.new("RGBA", (cw, ch), rgba_fill)

    fg_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    fg_layer.paste(fitted, (offset_x, offset_y), fitted)
    return Image.alpha_composite(base_canvas, fg_layer)


def decode_mask_input(
    mask: Image.Image | np.ndarray | bytes | str | Path | None,
    target_size: tuple[int, int],
) -> np.ndarray:
    """Normalize PIL/ndarray/PNG-bytes/file-path mask into a uint8 (H, W) binary array (0/255)."""
    w, h = int(target_size[0]), int(target_size[1])
    if mask is None:
        return np.zeros((h, w), dtype=np.uint8)

    if isinstance(mask, (bytes, bytearray)):
        if not mask:
            return np.zeros((h, w), dtype=np.uint8)
        with Image.open(io.BytesIO(bytes(mask))) as m_im:
            mask_pil = m_im.convert("L")
    elif isinstance(mask, (str, Path)):
        p = Path(mask)
        if not p.is_file():
            return np.zeros((h, w), dtype=np.uint8)
        with Image.open(p) as m_im:
            mask_pil = m_im.convert("L")
    elif isinstance(mask, Image.Image):
        if mask.mode in ("RGBA", "LA") and mask.getextrema()[-1][1] > 0:
            # If user passed transparent overlay image, alpha channel carries strokes
            alpha_ext = mask.getchannel("A")
            arr = np.asarray(alpha_ext, dtype=np.uint8)
            if np.max(arr) > 0 and np.min(arr) == 0:
                mask_pil = alpha_ext
            else:
                mask_pil = mask.convert("L")
        else:
            mask_pil = mask.convert("L")
    elif isinstance(mask, np.ndarray):
        arr = mask
        if arr.ndim == 3:
            if arr.shape[2] == 4:
                arr = arr[:, :, 3] if np.max(arr[:, :, 3]) > 0 else np.max(arr[:, :, :3], axis=2)
            else:
                arr = np.max(arr, axis=2)
        mask_pil = Image.fromarray(np.where(arr > 0, 255, 0).astype(np.uint8), mode="L")
    else:
        return np.zeros((h, w), dtype=np.uint8)

    if mask_pil.size != (w, h):
        mask_pil = mask_pil.resize((w, h), Image.Resampling.NEAREST)
    arr_out = np.asarray(mask_pil, dtype=np.uint8)
    return np.where(arr_out > 0, 255, 0).astype(np.uint8)


def _run_lama_onnx(
    rgb_u8: np.ndarray,
    mask_u8: np.ndarray,
    onnx_path: Path,
    device_pref: str,
) -> np.ndarray:
    providers = resolve_ort_providers(device_pref)
    sess = _get_ort_session(onnx_path, providers)
    inputs = sess.get_inputs()
    if len(inputs) < 2:
        raise RuntimeError("LaMa ONNX modeli en az 2 girdi (image, mask) gerektirir.")
    mask_in = next((inp for inp in inputs if "mask" in str(inp.name).lower()), inputs[1])
    img_in = next((inp for inp in inputs if inp is not mask_in), inputs[0])
    shape = img_in.shape

    orig_h, orig_w = rgb_u8.shape[:2]
    fixed_h = shape[2] if len(shape) >= 4 and isinstance(shape[2], int) and shape[2] > 0 else None
    fixed_w = shape[3] if len(shape) >= 4 and isinstance(shape[3], int) and shape[3] > 0 else None

    if fixed_h and fixed_w:
        work_rgb = cv2.resize(rgb_u8, (fixed_w, fixed_h), interpolation=cv2.INTER_AREA)
        work_mask = cv2.resize(mask_u8, (fixed_w, fixed_h), interpolation=cv2.INTER_NEAREST)
        pad_h = 0
        pad_w = 0
    else:
        pad_h = (8 - (orig_h % 8)) % 8
        pad_w = (8 - (orig_w % 8)) % 8
        work_rgb = cv2.copyMakeBorder(rgb_u8, 0, pad_h, 0, pad_w, cv2.BORDER_REFLECT_101)
        work_mask = cv2.copyMakeBorder(mask_u8, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)

    img_t = np.transpose(work_rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
    mask_t = (work_mask.astype(np.float32) / 255.0)[None, None, ...]
    mask_t = (mask_t > 0).astype(np.float32)

    out = sess.run(None, {img_in.name: img_t, mask_in.name: mask_t})[0]
    out_np = np.transpose(np.asarray(out[0], dtype=np.float32), (1, 2, 0))
    if float(np.max(out_np)) <= 1.5:
        out_np = out_np * 255.0
    out_u8 = np.clip(out_np, 0.0, 255.0).astype(np.uint8)
    if fixed_h and fixed_w:
        out_u8 = cv2.resize(out_u8, (orig_w, orig_h), interpolation=cv2.INTER_CUBIC)
    elif pad_h or pad_w:
        out_u8 = out_u8[:orig_h, :orig_w, :]

    # Replace only masked region cleanly
    alpha = (mask_u8 > 0)[..., None]
    return np.where(alpha, out_u8, rgb_u8).astype(np.uint8)


def _run_lama_torchscript(
    rgb_u8: np.ndarray,
    mask_u8: np.ndarray,
    pt_path: Path,
    model_id: str,
    device_pref: str,
) -> np.ndarray:
    import torch

    explicit = None if device_pref == "auto" else device_pref
    device = pick_torch_device(explicit)
    cache_key = (f"{model_id}::{pt_path.name}", device)
    with _SESSION_LOCK:
        model = _TORCH_MODEL_CACHE.get(cache_key)
        if model is None:
            model = torch.jit.load(str(pt_path), map_location=device)
            model.eval()
            _TORCH_MODEL_CACHE[cache_key] = model

    orig_h, orig_w = rgb_u8.shape[:2]
    pad_h = (8 - (orig_h % 8)) % 8
    pad_w = (8 - (orig_w % 8)) % 8
    work_rgb = cv2.copyMakeBorder(rgb_u8, 0, pad_h, 0, pad_w, cv2.BORDER_REFLECT_101)
    work_mask = cv2.copyMakeBorder(mask_u8, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)

    img_t = torch.from_numpy(np.transpose(work_rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]).to(device)
    mask_t = torch.from_numpy(((work_mask > 0).astype(np.float32))[None, None, ...]).to(device)
    with torch.no_grad():
        pred = model(img_t, mask_t)
    out_np = pred[0].permute(1, 2, 0).detach().float().cpu().numpy()
    if float(np.max(out_np)) <= 1.5:
        out_np = out_np * 255.0
    out_u8 = np.clip(out_np[:orig_h, :orig_w, :], 0.0, 255.0).astype(np.uint8)
    alpha = (mask_u8 > 0)[..., None]
    return np.where(alpha, out_u8, rgb_u8).astype(np.uint8)


def inpaint_image_with_mask(
    image: Image.Image,
    mask: Image.Image | np.ndarray | bytes | str | Path | None,
    *,
    mode: str = "opencv_telea",
    radius: int = 5,
    device_pref: str = "auto",
) -> Image.Image:
    """
    Erase masked text or objects via OpenCV algorithmic inpainting (Mode A)
    or locally cached LaMa AI inpainting (Mode B).
    """
    m_mode = str(mode or "opencv_telea").strip().lower()
    _require_cached_model_meta(list_inpaint_modes(), m_mode)

    has_alpha = image.mode in ("RGBA", "LA", "PA")
    rgba = image.convert("RGBA")
    mask_u8 = decode_mask_input(mask, rgba.size)
    if np.count_nonzero(mask_u8) == 0:
        return image.copy()

    rgb_u8 = np.asarray(rgba.convert("RGB"), dtype=np.uint8)

    if m_mode in ("opencv_telea", "opencv_ns"):
        bgr = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
        flag = cv2.INPAINT_TELEA if m_mode == "opencv_telea" else cv2.INPAINT_NS
        inpainted_bgr = cv2.inpaint(bgr, mask_u8, float(max(1, int(radius))), flag)
        result_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB)
    elif m_mode == "lama_ai":
        lama_id = default_vision_studio_lama_hf_id()
        weights = _find_weight_files(model_cache_dir_for(lama_id))
        if not weights:
            raise RuntimeError(
                f"LaMa AI model ağırlıkları bulunamadı: {lama_id}. "
                "Ayarlar → AI Model Önbelleği bölümünden indirin."
            )
        onnx_weights = sorted(
            (w for w in weights if w.suffix.lower() == ".onnx"),
            key=lambda p: (0 if "fp32" in p.name.lower() else 1, p.name.lower()),
        )
        if onnx_weights:
            result_rgb = _run_lama_onnx(rgb_u8, mask_u8, onnx_weights[0], device_pref)
        else:
            result_rgb = _run_lama_torchscript(rgb_u8, mask_u8, weights[0], lama_id, device_pref)
    else:
        raise ValueError(f"Desteklenmeyen silgi modu: {mode}")

    out_rgb_img = Image.fromarray(result_rgb, mode="RGB")
    if has_alpha:
        out_rgba = out_rgb_img.convert("RGBA")
        out_rgba.putalpha(rgba.getchannel("A"))
        return out_rgba
    return out_rgb_img


def run_studio_pipeline_on_image(
    image: Image.Image,
    params: dict[str, Any],
    *,
    mask: Image.Image | np.ndarray | bytes | str | Path | None = None,
) -> Image.Image:
    """
    Execute enabled Smart Studio stages on ``image``:
    1) Magic Eraser / Inpainting (when enabled & mask is non-empty)
    2) AI Background Removal
    3) Smart Crop, Canvas Sizing, Alignment & Background Replacement
    """
    current = image.copy()
    device_pref = str(params.get("device", "auto") or "auto")

    if bool(params.get("enable_inpaint", False)):
        eff_mask = mask if mask is not None else params.get("mask_png_bytes") or params.get("mask_path")
        if eff_mask is not None:
            current = inpaint_image_with_mask(
                current,
                eff_mask,
                mode=str(params.get("inpaint_mode", "opencv_telea") or "opencv_telea"),
                radius=int(params.get("inpaint_radius", 5) or 5),
                device_pref=device_pref,
            )

    if bool(params.get("enable_bg_remove", True)):
        current = remove_background_rgba(
            current,
            model_key=str(params.get("bg_model_key", "birefnet_general") or "birefnet_general"),
            device_pref=device_pref,
            alpha_erode_px=int(params.get("alpha_erode_px", 0) or 0),
            alpha_feather_px=int(params.get("alpha_feather_px", 0) or 0),
        )

    if bool(params.get("enable_canvas_fit", True)):
        current = smart_crop_and_fit_canvas(
            current,
            auto_crop=bool(params.get("auto_crop", True)),
            alpha_threshold=int(params.get("alpha_threshold", 10) or 10),
            canvas_width=int(params.get("canvas_width", 1000) or 1000),
            canvas_height=int(params.get("canvas_height", 1000) or 1000),
            fill_ratio_pct=int(params.get("fill_ratio_pct", 80) or 80),
            alignment=str(params.get("alignment", "center") or "center"),
            bg_mode=str(params.get("bg_mode", "solid") or "solid"),
            bg_color_hex=str(params.get("bg_color_hex", "#FFFFFF") or "#FFFFFF"),
            bg_image_path=str(params.get("bg_image_path", "") or ""),
        )

    return current
