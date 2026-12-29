"""SCUNet provider (tries real Torch inference, falls back safely)."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter

from domain.use_cases.image_quality_enhancer.providers.base import (
    IqeProviderBase,
    IqeProviderSpec,
)
from domain.use_cases.vision_semantic.device_util import pick_torch_device

class ScuNetProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir: Path):
        super().__init__(spec, model_cache_dir)
        self._torch_bundle: tuple[Any, Any, str, str] | None = None
        self._torch_probe_done = False
        self._runtime_err = ""

    def _find_checkpoint(self) -> Path | None:
        if not self.model_cache_dir.exists():
            return None
        candidates = list(self.model_cache_dir.rglob("*.pth")) + list(self.model_cache_dir.rglob("*.pt"))
        candidates.sort(
            key=lambda p: (
                0 if any(tok in p.name.lower() for tok in ("scunet", "real", "denoise")) else 1,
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
            self._runtime_err = "scunet checkpoint missing"
            self._torch_bundle = None
            return None
        try:
            import torch
        except Exception as e:
            self._runtime_err = f"torch import failed: {e}"
            self._torch_bundle = None
            return None
        model = None
        try:
            from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
                ensure_basicsr_torchvision_shim,
            )

            ensure_basicsr_torchvision_shim()
            # basicsr class names differ by version; probe conservatively.
            _SCUNet = getattr(importlib.import_module("basicsr.archs.scunet_arch"), "SCUNet")

            model = _SCUNet(in_nc=3, config=[4] * 7, dim=64)
        except Exception:
            try:
                _SCUNet = getattr(importlib.import_module("basicsr.archs.scunet_arch"), "SCUNet")

                model = _SCUNet(in_nc=3, dim=64)
            except Exception as e:
                # Fallback: load official SCUNet checkpoint via spandrel (no basicsr needed)
                try:
                    import spandrel  # type: ignore[import-not-found]

                    device = pick_torch_device(None)
                    desc = spandrel.ModelLoader(device=device).load_from_file(ckpt)
                    sp_model = desc.model.to(device=device, dtype=torch.float32)
                    sp_model.eval()
                    self._torch_bundle = (torch, sp_model, str(ckpt), device)
                    return self._torch_bundle
                except Exception as sp_e:
                    self._runtime_err = f"SCUNet import/build failed: {e} | spandrel: {sp_e}"
                    self._torch_bundle = None
                    return None
        try:
            device = pick_torch_device(None)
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
            self._torch_bundle = (torch, model, str(ckpt), device)
            return self._torch_bundle
        except Exception as e:
            self._runtime_err = f"SCUNet load failed: {e}"
            self._torch_bundle = None
            return None

    def _enhance_with_torch(self, pil_img: Image.Image) -> Image.Image | None:
        bundle = self._build_torch_bundle()
        if bundle is None:
            return None
        torch, model, _ckpt, device = bundle
        try:
            import numpy as np
        except Exception as e:
            self._runtime_err = f"numpy import failed: {e}"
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
            out_arr = out.squeeze(0).permute(1, 2, 0).detach().cpu().numpy()
            out_arr = (out_arr * 255.0).round().astype(np.uint8)
            self._set_runtime(backend="torch", device=device, note="scunet checkpoint")
            return Image.fromarray(out_arr, mode="RGB")
        except Exception as e:
            self._runtime_err = f"SCUNet inference failed: {e}"
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("ScuNetProvider.enhance expects PIL.Image.Image")
        torch_out = self._enhance_with_torch(pil_img)
        if torch_out is not None:
            return torch_out
        strength = max(0.0, min(1.0, float(params.get("denoise_strength", 0.35) or 0.35)))
        # Slightly sharper denoise profile than Restormer baseline.
        radius = 0.2 + (strength * 1.4)
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note=(
                "SCUNet torch path unavailable; PIL blur+unsharp used"
                + (f" | {self._runtime_err}" if self._runtime_err else "")
            ),
        )
        out = pil_img.filter(ImageFilter.GaussianBlur(radius=radius))
        return out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=115, threshold=2))

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="scunet",
        task="denoise",
        model_id=model_id,
        label="SCUNet",
    )
