"""SwinIR provider (TorchScript, then BasicSR ``SwinIR`` + compatible ``.pth``, then PIL)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter

_logger = logging.getLogger(__name__)

from domain.use_cases.image_quality_enhancer.providers.base import (
    IqeProviderBase,
    IqeProviderSpec,
)
from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
    load_swinir_bundle_from_path,
)
from domain.use_cases.vision_semantic.device_util import pick_torch_device

class SwinIrProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir: Path):
        super().__init__(spec, model_cache_dir)
        self._jit_bundle: tuple[Any, Any, str] | None = None
        self._swin_bundle: tuple[Any, Any, str, int] | None = None
        self._torch_probe_done = False

    def _find_checkpoint(self) -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(
            self.model_cache_dir.rglob("*.pt")
        )

        def rank_swinir(p: Path) -> tuple[int, int, int]:
            n = p.name.lower()
            if "005_colordn" in n:
                if "noise25" in n:
                    return (0, 0, len(str(p)))
                if "noise15" in n:
                    return (0, 1, len(str(p)))
                return (0, 2, len(str(p)))
            if "006_colorcar" in n:
                return (1, 0, len(str(p)))
            if any(t in n for t in ("swinir", "real_sr", "deblur")):
                return (2, 0, len(str(p)))
            return (3, 0, len(str(p)))

        candidates.sort(key=rank_swinir)
        return candidates[0] if candidates else None

    def _probe_torch(self) -> None:
        if self._torch_probe_done:
            return
        self._torch_probe_done = True
        ckpt = self._find_checkpoint()
        if ckpt is None:
            return
        try:
            import torch
        except Exception:
            return
        device = pick_torch_device(None)
        try:
            model = torch.jit.load(str(ckpt), map_location=device)
            model.to(device=device, dtype=torch.float32)
            model.eval()
            self._jit_bundle = (torch, model, device)
            return
        except Exception as e:
            _logger.debug("SwinIR TorchScript load failed for %s: %s", ckpt, e)
        sb = load_swinir_bundle_from_path(ckpt)
        if sb is not None:
            self._swin_bundle = sb

    def _enhance_with_torch(self, pil_img: Image.Image) -> Image.Image | None:
        self._probe_torch()
        if self._swin_bundle is not None:
            return self._enhance_with_swinir_bundle(pil_img)
        bundle = self._jit_bundle
        if bundle is None:
            return None
        torch, model, device = bundle
        try:
            import numpy as np
        except Exception:
            return None
        try:
            arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
            ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
            h, w = int(ten.shape[2]), int(ten.shape[3])
            with torch.no_grad():
                out = model(ten)
            if not hasattr(out, "shape"):
                return None
            out = out.clamp(0, 1)[:, :, :h, :w]
            out_arr = (
                out.squeeze(0)
                .permute(1, 2, 0)
                .detach()
                .cpu()
                .numpy()
            )
            out_arr = (out_arr * 255.0).round().astype(np.uint8)
            self._set_runtime(backend="torchscript", device=device, note="swinir scripted")
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def _enhance_with_swinir_bundle(self, pil_img: Image.Image) -> Image.Image | None:
        bundle = self._swin_bundle
        if bundle is None:
            return None
        torch, model, device, win = bundle
        try:
            import numpy as np
        except Exception:
            return None
        try:
            arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
            ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
            h, w = int(ten.shape[2]), int(ten.shape[3])
            pad_h = (win - h % win) % win
            pad_w = (win - w % win) % win
            if pad_h or pad_w:
                ten = torch.nn.functional.pad(ten, (0, pad_w, 0, pad_h), mode="reflect")
            with torch.no_grad():
                out = model(ten).clamp(0, 1)
            out = out[:, :, :h, :w]
            out_arr = (
                out.squeeze(0)
                .permute(1, 2, 0)
                .detach()
                .cpu()
                .numpy()
            )
            out_arr = (out_arr * 255.0).round().astype(np.uint8)
            self._set_runtime(
                backend="torch",
                device=device,
                note="swinir BasicSR checkpoint (color denoise / CAR)",
            )
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("SwinIrProvider.enhance expects PIL.Image.Image")
        torch_out = self._enhance_with_torch(pil_img)
        if torch_out is not None:
            return torch_out
        strength = max(0.0, min(1.0, float(params.get("deblur_strength", 0.35) or 0.35)))
        radius = 1.4 + (strength * 1.2)
        percent = int(110 + (strength * 220))
        out = pil_img.filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=2))
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note="swinir torch path unavailable; PIL sharpen used",
        )
        return ImageEnhance.Sharpness(out).enhance(1.03 + (strength * 0.1))

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="swinir",
        task="deblur",
        model_id=model_id,
        label="SwinIR",
    )
