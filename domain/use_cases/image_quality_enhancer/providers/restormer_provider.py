"""Restormer provider (tries real Torch inference, falls back safely)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter

from domain.use_cases.image_quality_enhancer.providers.base import (
    IqeProviderBase,
    IqeProviderSpec,
)
from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
    load_restormer_bundle_from_path,
)

class RestormerProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir: Path):
        super().__init__(spec, model_cache_dir)
        self._torch_bundle: tuple[Any, Any, str, str] | None = None
        self._torch_probe_done = False

    def _find_checkpoint(self) -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(self.model_cache_dir.rglob("*.pt"))
        # Prefer denoise-like file names if present.
        candidates.sort(
            key=lambda p: (
                0 if "real_denoising" in p.name.lower()
                else 1 if "gaussian_color_denoising_blind" in p.name.lower()
                else 2 if "gaussian_color" in p.name.lower()
                else 3 if ("denoise" in p.name.lower() and "gray" not in p.name.lower())
                else 5 if "gray" in p.name.lower()
                else 4,
                len(str(p)),
            )
        )
        return candidates[0] if candidates else None

    def _build_torch_bundle(self) -> tuple[Any, Any, str, str] | None:
        if self._torch_probe_done:
            return self._torch_bundle
        self._torch_probe_done = True
        ckpt = self._find_checkpoint()
        if ckpt is None:
            self._torch_bundle = None
            return None
        bundle = load_restormer_bundle_from_path(ckpt)
        if bundle is None:
            self._torch_bundle = None
            return None
        torch, model, device = bundle
        self._torch_bundle = (torch, model, str(ckpt), device)
        return self._torch_bundle

    def _enhance_with_torch(self, pil_img: Image.Image) -> Image.Image | None:
        bundle = self._build_torch_bundle()
        if bundle is None:
            return None
        torch, model, _ckpt, device = bundle
        try:
            import numpy as np
        except Exception:
            return None
        try:
            arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
            ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
            h, w = int(ten.shape[2]), int(ten.shape[3])
            pad_h = (8 - h % 8) % 8
            pad_w = (8 - w % 8) % 8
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
            self._set_runtime(backend="torch", device=device, note="restormer checkpoint")
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("RestormerProvider.enhance expects PIL.Image.Image")
        torch_out = self._enhance_with_torch(pil_img)
        if torch_out is not None:
            return torch_out
        strength = max(0.0, min(1.0, float(params.get("denoise_strength", 0.35) or 0.35)))
        radius = 0.3 + (strength * 1.7)
        out = pil_img.filter(ImageFilter.MedianFilter(size=3))
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note="restormer torch path unavailable; PIL median+gaussian used",
        )
        return out.filter(ImageFilter.GaussianBlur(radius=radius))

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="restormer",
        task="denoise",
        model_id=model_id,
        label="Restormer",
    )
