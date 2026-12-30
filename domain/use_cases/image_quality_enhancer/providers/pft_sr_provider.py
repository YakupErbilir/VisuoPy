"""PFT-SR provider with native runtime + safe fallbacks."""

from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter

from domain.use_cases.image_quality_enhancer.providers.base import (
    IqeProviderBase,
    IqeProviderSpec,
)
from domain.use_cases.vision_semantic.device_util import pick_torch_device

class PftSrProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir):
        super().__init__(spec, model_cache_dir)
        self._runtime_model: Any | None = None
        self._runtime_device = "cpu"
        self._runtime_error = ""
        self._probe_done = False
        self._native_model: Any | None = None
        self._native_device = "cpu"
        self._native_probe_done = False

    @staticmethod
    def _variant_from_checkpoint_name(name: str) -> tuple[str, int]:
        n = str(name or "").lower()
        is_light = "light" in n
        if "x4" in n:
            scale = 4
        elif "x3" in n:
            scale = 3
        else:
            scale = 2
        return ("light" if is_light else "full"), scale

    def _find_checkpoint(self, factor: int) -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(self.model_cache_dir.rglob("*.pt"))
        if not candidates:
            return None
        x_tok = f"x{max(2, min(4, int(factor or 2)))}"
        candidates.sort(
            key=lambda p: (
                0 if x_tok in p.name.lower() else 1,
                0 if "pft" in p.name.lower() else 1,
                0 if "light" in p.name.lower() else 1,
                len(str(p)),
            )
        )
        return candidates[0]

    def _pft_cfg(self, variant: str, scale: int) -> dict[str, Any]:
        if variant == "light":
            return {
                "upscale": scale,
                "in_chans": 3,
                "img_size": 64,
                "embed_dim": 52,
                "depths": [2, 4, 6, 6, 6],
                "num_heads": 4,
                "num_topk": [
                    1024,
                    1024,
                    256,
                    256,
                    256,
                    256,
                    128,
                    128,
                    128,
                    128,
                    128,
                    128,
                    64,
                    64,
                    64,
                    64,
                    64,
                    64,
                    32,
                    32,
                    32,
                    32,
                    32,
                    32,
                ],
                "window_size": 32,
                "convffn_kernel_size": 7,
                "img_range": 1.0,
                "mlp_ratio": 1,
                "upsampler": "pixelshuffledirect",
                "resi_connection": "1conv",
                "use_checkpoint": False,
            }
        return {
            "upscale": scale,
            "in_chans": 3,
            "img_size": 64,
            "embed_dim": 240,
            "depths": [4, 4, 4, 6, 6, 6],
            "num_heads": 6,
            "num_topk": [
                1024,
                1024,
                1024,
                1024,
                256,
                256,
                256,
                256,
                128,
                128,
                128,
                128,
                64,
                64,
                64,
                64,
                64,
                64,
                32,
                32,
                32,
                32,
                32,
                32,
                16,
                16,
                16,
                16,
                16,
                16,
            ],
            "window_size": 32,
            "convffn_kernel_size": 7,
            "img_range": 1.0,
            "mlp_ratio": 2,
            "upsampler": "pixelshuffle",
            "resi_connection": "1conv",
            "use_checkpoint": False,
        }

    def _load_native_model(self, factor: int) -> tuple[Any, Any, int, str] | None:
        if self._native_probe_done:
            if self._native_model is None:
                return None
            return self._native_model
        self._native_probe_done = True
        ckpt = self._find_checkpoint(factor)
        if ckpt is None:
            self._native_model = None
            self._runtime_error = "native checkpoint not found"
            return None
        variant, scale = self._variant_from_checkpoint_name(ckpt.name)
        try:
            import torch
        except Exception as e:
            self._native_model = None
            self._runtime_error = f"native torch unavailable: {e}"
            return None
        try:
            from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
                ensure_basicsr_torchvision_shim,
            )

            ensure_basicsr_torchvision_shim()
            # Official PFT-SR exposes `basicsr.archs.pft_arch.PFT` when runtime is installed.
            PFT = getattr(importlib.import_module("basicsr.archs.pft_arch"), "PFT")
        except Exception as e:
            self._native_model = None
            self._runtime_error = f"native PFT import failed: {e}"
            return None
        try:
            cfg = self._pft_cfg(variant, scale)
            model = PFT(**cfg)
            self._native_device = pick_torch_device(None)
            state = torch.load(str(ckpt), map_location=self._native_device)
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
            model.to(device=self._native_device, dtype=torch.float32)
            model.eval()
            self._native_model = (torch, model, scale, variant)
            return self._native_model
        except Exception as e:
            self._native_model = None
            self._runtime_error = f"native model load failed: {e}"
            return None

    def _enhance_with_native(self, pil_img: Image.Image, factor: int) -> Image.Image | None:
        bundle = self._load_native_model(factor)
        if bundle is None:
            return None
        torch, model, native_scale, variant = bundle
        try:
            import numpy as np
        except Exception as e:
            self._runtime_error = f"native numpy unavailable: {e}"
            return None
        try:
            arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
            ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(self._native_device)
            h, w = int(ten.shape[2]), int(ten.shape[3])
            win = 32
            pad_h = (win - h % win) % win
            pad_w = (win - w % win) % win
            if pad_h or pad_w:
                ten = torch.nn.functional.pad(ten, (0, pad_w, 0, pad_h), mode="reflect")
            with torch.no_grad():
                out = model(ten).clamp(0, 1)
            out_h = h * native_scale
            out_w = w * native_scale
            out = out[:, :, :out_h, :out_w]
            out_arr = out.squeeze(0).permute(1, 2, 0).detach().cpu().numpy()
            out_arr = (out_arr * 255.0).round().astype(np.uint8)
            out_img = Image.fromarray(out_arr, mode="RGB")
            if factor != native_scale:
                tw = max(1, pil_img.width * factor)
                th = max(1, pil_img.height * factor)
                out_img = out_img.resize((tw, th), Image.Resampling.LANCZOS)
            self._set_runtime(
                backend="torch_native",
                device=self._native_device,
                note=f"PFT-SR native ({variant}, ckpt={native_scale}x -> out={factor}x)",
            )
            return out_img
        except Exception as e:
            self._runtime_error = f"native inference failed: {e}"
            return None

    def _load_proxy_model(self) -> Any | None:
        if self._probe_done:
            return self._runtime_model
        self._probe_done = True
        try:
            from aura_sr import AuraSR
            from safetensors.torch import load_file as load_safetensors
            import torch

            from utils.hf_offline_first import snapshot_download_offline_first
        except Exception as e:
            self._runtime_error = f"proxy deps missing: {e}"
            self._runtime_model = None
            return None
        dev = pick_torch_device(None)
        self._runtime_device = dev
        # NOTE: official PFT-SR checkpoints require dedicated PFT architecture + custom ops.
        # Until that runtime is integrated, use AuraSR-v2 as high-quality SR proxy.
        proxy_model_id = "fal/AuraSR-v2"
        try:
            hf_model_path = Path(
                snapshot_download_offline_first(
                    proxy_model_id, component_label="PFT-SR_proxy_AuraSR-v2"
                )
            )
            config = json.loads((hf_model_path / "config.json").read_text(encoding="utf-8"))
            model = AuraSR(config, device=dev)
            st_path = hf_model_path / "model.safetensors"
            ckpt_path = hf_model_path / "model.ckpt"
            if st_path.is_file():
                checkpoint = load_safetensors(st_path)
            elif ckpt_path.is_file():
                checkpoint = torch.load(ckpt_path, map_location=dev)
            else:
                raise FileNotFoundError("AuraSR proxy checkpoint missing")
            model.upsampler.load_state_dict(checkpoint, strict=True)
            self._runtime_model = model
            logging.getLogger("visuopy.hf").info(
                "IQE model runtime: provider=pft_sr_proxy model_id=%s torch_device=%s",
                proxy_model_id,
                dev,
            )
            return self._runtime_model
        except Exception as e:
            self._runtime_error = f"proxy load failed: {e}"
            self._runtime_model = None
            return None

    def _enhance_with_proxy(self, pil_img: Image.Image, *, factor: int) -> Image.Image | None:
        model = self._load_proxy_model()
        if model is None:
            return None
        try:
            out4 = model.upscale_4x_overlapped(pil_img)
            if factor <= 1:
                return pil_img.copy()
            if factor == 4:
                self._set_runtime(
                    backend="aura_sr_proxy",
                    device=self._runtime_device,
                    note="PFT-SR proxy via AuraSR 4x",
                )
                return out4
            tw = max(1, pil_img.width * factor)
            th = max(1, pil_img.height * factor)
            outx = out4.resize((tw, th), Image.Resampling.LANCZOS)
            self._set_runtime(
                backend="aura_sr_proxy",
                device=self._runtime_device,
                note=f"PFT-SR proxy via AuraSR 4x->downscale_to_{factor}x",
            )
            return outx
        except Exception as e:
            self._runtime_error = f"proxy upscale failed: {e}"
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("PftSrProvider.enhance expects PIL.Image.Image")
        factor = max(1, int(params.get("upscale_factor", 2) or 2))
        native_out = self._enhance_with_native(pil_img, factor=factor)
        if native_out is not None:
            return native_out
        proxy_out = self._enhance_with_proxy(pil_img, factor=factor)
        if proxy_out is not None:
            return proxy_out
        w, h = pil_img.size
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note=(
                "PFT-SR runtime backend not wired yet; PIL+Unsharp used"
                + (f" | {self._runtime_error}" if self._runtime_error else "")
            ),
        )
        out = pil_img.resize((w * factor, h * factor), Image.Resampling.LANCZOS)
        out = out.filter(ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=2))
        return ImageEnhance.Contrast(out).enhance(1.04)

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="pft_sr",
        task="super_resolution",
        model_id=model_id,
        label="PFT-SR",
    )
