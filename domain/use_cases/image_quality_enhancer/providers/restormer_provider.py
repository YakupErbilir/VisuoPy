"""Unified Restormer provider supporting both Denoise and Deblur tasks on PyTorch/CUDA."""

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


def _rank_denoise_checkpoint(p: Path) -> tuple[int, int]:
    n = p.name.lower()
    if "real_denoising" in n:
        return (0, len(str(p)))
    if "gaussian_color_denoising_blind" in n:
        return (1, len(str(p)))
    if "gaussian_color" in n:
        return (2, len(str(p)))
    if "denoise" in n and "gray" not in n:
        return (3, len(str(p)))
    if "gray" in n:
        return (5, len(str(p)))
    return (4, len(str(p)))


def _rank_deblur_checkpoint(p: Path) -> tuple[int, int]:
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
    if any(tok in n for tok in ("denoise", "gaussian", "real_denoising")):
        return (6, len(str(p)))
    return (5, len(str(p)))


class RestormerProvider(IqeProviderBase):
    def __init__(
        self,
        spec: IqeProviderSpec,
        model_cache_dir: Path,
        *,
        default_task: str = "denoise",
    ):
        super().__init__(spec, model_cache_dir)
        norm = str(default_task or "denoise").strip().lower()
        self._default_task = norm if norm in ("denoise", "deblur") else "denoise"
        self._torch_bundles: dict[str, tuple[Any, Any, str, str] | None] = {}

    def _find_checkpoint(self, task: str = "denoise") -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(
            self.model_cache_dir.rglob("*.pt")
        )
        if not candidates:
            return None
        rank_fn = _rank_deblur_checkpoint if task == "deblur" else _rank_denoise_checkpoint
        candidates.sort(key=rank_fn)
        return candidates[0]

    def _build_torch_bundle(self, task: str) -> tuple[Any, Any, str, str] | None:
        if task in self._torch_bundles:
            return self._torch_bundles[task]
        ckpt = self._find_checkpoint(task=task)
        if ckpt is None:
            self._torch_bundles[task] = None
            return None
        bundle = load_restormer_bundle_from_path(ckpt)
        if bundle is None:
            self._torch_bundles[task] = None
            return None
        torch, model, device = bundle
        entry = (torch, model, str(ckpt), device)
        self._torch_bundles[task] = entry
        return entry

    def _enhance_with_torch(self, pil_img: Image.Image, task: str) -> Image.Image | None:
        bundle = self._build_torch_bundle(task)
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
            self._set_runtime(
                backend="torch",
                device=device,
                note=f"restormer {task} checkpoint",
            )
            return Image.fromarray(out_arr, mode="RGB")
        except Exception:
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("RestormerProvider.enhance expects PIL.Image.Image")
        raw_task = str(params.get("restormer_task") or self._default_task).strip().lower()
        task = raw_task if raw_task in ("denoise", "deblur") else self._default_task

        torch_out = self._enhance_with_torch(pil_img, task)
        if torch_out is not None:
            return torch_out

        if task == "deblur":
            strength = max(0.0, min(1.0, float(params.get("deblur_strength", 0.4) or 0.4)))
            pct = int(round(60 + strength * 140))
            self._set_runtime(
                backend="pil_fallback",
                device="cpu",
                note="restormer deblur torch path unavailable; PIL unsharp mask used",
            )
            return pil_img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=pct, threshold=2))

        strength = max(0.0, min(1.0, float(params.get("denoise_strength", 0.35) or 0.35)))
        radius = 0.3 + (strength * 1.7)
        out = pil_img.filter(ImageFilter.MedianFilter(size=3))
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note="restormer denoise torch path unavailable; PIL median+gaussian used",
        )
        return out.filter(ImageFilter.GaussianBlur(radius=radius))


def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="restormer",
        task="restore",
        model_id=model_id,
        label="Restormer (Denoise / Deblur)",
    )
