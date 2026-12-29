"""FFTFormer provider (TorchScript, then Restormer-compatible ``.pth``, then PIL)."""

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
from domain.use_cases.vision_semantic.device_util import pick_torch_device

class FftFormerProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir: Path):
        super().__init__(spec, model_cache_dir)
        self._torch_model: Any | None = None
        self._restormer_bundle: tuple[Any, Any, str] | None = None
        self._torch_device = "cpu"
        self._torch_probe_done = False

    def _find_checkpoint(self) -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(
            self.model_cache_dir.rglob("*.pt")
        )

        def rank_deblur(p: Path) -> tuple[int, int]:
            n = p.name.lower()
            if "single_image_defocus" in n:
                return (0, len(str(p)))
            if "motion" in n:
                return (1, len(str(p)))
            if "deblur" in n and "dual_pixel" not in n:
                return (2, len(str(p)))
            if "derain" in n:
                return (3, len(str(p)))
            if "dual_pixel" in n:
                return (4, len(str(p)))
            if any(
                tok in n for tok in ("denoise", "gaussian", "real_denoising")
            ):
                return (6, len(str(p)))
            return (5, len(str(p)))

        candidates.sort(key=rank_deblur)
        return candidates[0] if candidates else None

    def _probe_torch_model(self) -> None:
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
        try:
            self._torch_device = pick_torch_device(None)
            scripted = torch.jit.load(str(ckpt), map_location=self._torch_device)
            scripted.to(device=self._torch_device, dtype=torch.float32)
            scripted.eval()
            self._torch_model = scripted
            return
        except Exception:
            self._torch_model = None
        rb = load_restormer_bundle_from_path(ckpt)
        if rb is not None:
            torch, model, device = rb
            self._restormer_bundle = (torch, model, device)
            self._torch_device = device

    def _enhance_with_torch(self, pil_img: Image.Image) -> Image.Image | None:
        self._probe_torch_model()
        if self._restormer_bundle is not None:
            return self._enhance_with_restormer_bundle(pil_img)
        model = self._torch_model
        if model is None:
            return None
        try:
            import numpy as np
            import torch
        except Exception:
            return None
        try:
            arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
            ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(self._torch_device)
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
            self._set_runtime(backend="torchscript", device=self._torch_device, note="fftformer scripted")
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def _enhance_with_restormer_bundle(self, pil_img: Image.Image) -> Image.Image | None:
        bundle = self._restormer_bundle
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
            self._set_runtime(
                backend="torch",
                device=device,
                note="fftformer slot: Restormer checkpoint (no TorchScript)",
            )
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("FftFormerProvider.enhance expects PIL.Image.Image")
        torch_out = self._enhance_with_torch(pil_img)
        if torch_out is not None:
            return torch_out
        strength = max(0.0, min(1.0, float(params.get("deblur_strength", 0.35) or 0.35)))
        percent = int(100 + (strength * 250))
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note="fftformer torch unavailable; PIL unsharp used",
        )
        return pil_img.filter(ImageFilter.UnsharpMask(radius=2.2, percent=percent, threshold=2))

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="fftformer",
        task="deblur",
        model_id=model_id,
        label="FFTFormer",
    )
