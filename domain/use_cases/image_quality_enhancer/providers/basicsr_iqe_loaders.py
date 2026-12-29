"""Shared BasicSR checkpoint loading for IQE providers (Restormer, SwinIR)."""

from __future__ import annotations

import importlib
import logging
import re
from pathlib import Path
from typing import Any

_logger = logging.getLogger(__name__)

from utils.torchvision_basicsr_shim import register_torchvision_basicsr_shim

from domain.use_cases.vision_semantic.device_util import pick_torch_device

_shim_registered = False

def ensure_basicsr_torchvision_shim() -> None:
    """Register BasicSR↔torchvision compatibility before any ``basicsr`` import (pulls torch/sympy)."""
    global _shim_registered
    if _shim_registered:
        return
    register_torchvision_basicsr_shim()
    _shim_registered = True

def import_restormer_class():
    ensure_basicsr_torchvision_shim()
    try:
        mod = importlib.import_module("basicsr.archs.restormer_arch")
        return getattr(mod, "Restormer")
    except Exception as e:
        _logger.debug("Restormer import path 1 failed: %s", e)
    try:
        mod = importlib.import_module("basicsr.models.archs.restormer_arch")
        return getattr(mod, "Restormer")
    except Exception as e:
        _logger.debug("Restormer import path 2 failed: %s", e)
        return None

def import_swinir_class():
    ensure_basicsr_torchvision_shim()
    try:
        mod = importlib.import_module("basicsr.archs.swinir_arch")
        return getattr(mod, "SwinIR")
    except Exception as e:
        _logger.debug("SwinIR import path 1 failed: %s", e)
    try:
        mod = importlib.import_module("basicsr.models.archs.swinir_arch")
        return getattr(mod, "SwinIR")
    except Exception as e:
        _logger.debug("SwinIR import path 2 failed: %s", e)
        return None

def dual_pixel_task_from_filename(name: str) -> bool:
    return "dual_pixel" in name.lower()

def load_restormer_bundle_from_path(ckpt: Path) -> tuple[Any, Any, str] | None:
    """
    Build Restormer (BasicSR if present, else self-contained pure-PyTorch arch)
    and load ``.pth`` / ``.pt`` state dict (params / params_ema / state_dict / flat).
    Auto-detects ``BiasFree`` vs ``WithBias`` LayerNorm and input channels.
    """
    Restormer = import_restormer_class()
    if Restormer is None:
        try:
            from domain.use_cases.image_quality_enhancer.providers.restormer_arch_minimal import (
                Restormer as MinimalRestormer,
            )

            Restormer = MinimalRestormer
        except Exception as e:
            _logger.debug("Minimal Restormer import failed: %s", e)
            return None
    try:
        import torch
    except Exception:
        return None
    try:
        device = pick_torch_device(None)
        try:
            state = torch.load(str(ckpt), map_location=device, weights_only=False)
        except TypeError:
            state = torch.load(str(ckpt), map_location=device)
        if isinstance(state, dict):
            if "params" in state and isinstance(state["params"], dict):
                state = state["params"]
            elif "params_ema" in state and isinstance(state["params_ema"], dict):
                state = state["params_ema"]
            elif "state_dict" in state and isinstance(state["state_dict"], dict):
                state = state["state_dict"]
        cleaned: dict[str, Any] = {}
        if isinstance(state, dict):
            for k, v in state.items():
                nk = str(k)
                if nk.startswith("module."):
                    nk = nk[7:]
                cleaned[nk] = v
        ln_type = "WithBias" if any("norm1.body.bias" in k for k in cleaned) else "BiasFree"
        patch_w = cleaned.get("patch_embed.proj.weight")
        out_w = cleaned.get("output.weight")
        in_ch = int(patch_w.shape[1]) if patch_w is not None and hasattr(patch_w, "shape") else 3
        out_ch = int(out_w.shape[0]) if out_w is not None and hasattr(out_w, "shape") else 3
        dp = (in_ch == 6) or dual_pixel_task_from_filename(ckpt.name)
        model = Restormer(
            inp_channels=in_ch,
            out_channels=out_ch,
            dim=48,
            num_blocks=[4, 6, 6, 8],
            num_refinement_blocks=4,
            heads=[1, 2, 4, 8],
            ffn_expansion_factor=2.66,
            bias=False,
            LayerNorm_type=ln_type,
            dual_pixel_task=dp,
        )
        if cleaned:
            try:
                model.load_state_dict(cleaned, strict=True)
            except Exception as strict_exc:
                _logger.debug("Restormer strict load failed (%s); retrying strict=False", strict_exc)
                model.load_state_dict(cleaned, strict=False)
        model.to(device=device, dtype=torch.float32)
        model.eval()
        return (torch, model, device)
    except Exception as e:
        _logger.debug("Restormer bundle load failed for %s: %s", ckpt, e)
        return None

def swinir_kwargs_from_filename(filename: str) -> dict[str, Any] | None:
    """
    Map official SwinIR weight names (see ``deepinv/swinir``) to BasicSR ``SwinIR`` kwargs.
    Returns None for SR upscale checkpoints (wrong I/O shape for same-size denoise/CAR path).
    """
    lower = filename.lower()
    if any(
        tok in lower
        for tok in (
            "001_classical",
            "002_lightweight",
            "003_realsr",
        )
    ):
        return None
    if "004_graydn" in lower:
        return None
    m = re.search(r"_s(\d+)w(\d+)_", lower)
    if not m:
        return None
    tile_s = int(m.group(1))
    win = int(m.group(2))
    if "005_colordn" in lower or "colordn" in lower:
        return {
            "img_size": tile_s,
            "patch_size": 1,
            "in_chans": 3,
            "embed_dim": 60,
            "depths": (6, 6, 6, 6, 6, 6),
            "num_heads": (6, 6, 6, 6, 6, 6),
            "window_size": win,
            "mlp_ratio": 2.0,
            "upscale": 1,
            "img_range": 1.0,
            "upsampler": "",
            "resi_connection": "1conv",
        }
    if "006_colorcar" in lower or ("006_car" in lower and "color" in lower):
        return {
            "img_size": tile_s,
            "patch_size": 1,
            "in_chans": 3,
            "embed_dim": 60,
            "depths": (6, 6, 6, 6, 6, 6),
            "num_heads": (6, 6, 6, 6, 6, 6),
            "window_size": win,
            "mlp_ratio": 2.0,
            "upscale": 1,
            "img_range": 1.0,
            "upsampler": "",
            "resi_connection": "1conv",
        }
    return None

def load_swinir_bundle_from_path(ckpt: Path) -> tuple[Any, Any, str, int] | None:
    """Returns ``(torch, model, device, window_size)`` for padding."""
    kwargs = swinir_kwargs_from_filename(ckpt.name)
    win = int(kwargs.get("window_size", 8)) if kwargs else 8
    try:
        import torch
    except Exception:
        return None
    device = pick_torch_device(None)

    SwinIR = import_swinir_class()
    if SwinIR is not None and kwargs is not None:
        try:
            model = SwinIR(**kwargs)
            state = torch.load(str(ckpt), map_location=device)
            if isinstance(state, dict):
                if "params_ema" in state and isinstance(state["params_ema"], dict):
                    state = state["params_ema"]
                elif "state_dict" in state and isinstance(state["state_dict"], dict):
                    state = state["state_dict"]
            if isinstance(state, dict):
                cleaned: dict[str, Any] = {}
                for k, v in state.items():
                    nk = str(k)
                    if nk.startswith("module."):
                        nk = nk[7:]
                    cleaned[nk] = v
                model.load_state_dict(cleaned, strict=False)
            model.to(device=device, dtype=torch.float32)
            model.eval()
            return (torch, model, device, win)
        except Exception as e:
            _logger.debug("BasicSR SwinIR load failed for %s: %s", ckpt, e)

    # Fallback: load via spandrel (supports official SwinIR checkpoints without basicsr)
    try:
        import spandrel  # type: ignore[import-not-found]

        desc = spandrel.ModelLoader(device=device).load_from_file(ckpt)
        model = desc.model.to(device=device, dtype=torch.float32)
        model.eval()
        return (torch, model, device, win)
    except Exception as e:
        _logger.debug("Spandrel SwinIR load failed for %s: %s", ckpt, e)
        return None
