"""AuraSR provider (safe PIL runtime baseline)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from PIL import Image

from domain.use_cases.image_quality_enhancer.providers.base import (
    IqeProviderBase,
    IqeProviderSpec,
)
from domain.use_cases.vision_semantic.device_util import pick_torch_device

class AuraSrProvider(IqeProviderBase):
    def __init__(self, spec: IqeProviderSpec, model_cache_dir):
        super().__init__(spec, model_cache_dir)
        self._runtime_model: Any | None = None
        self._runtime_device = "cpu"
        self._runtime_error = ""
        self._probe_done = False

    def _load_runtime_model(self) -> Any | None:
        if self._probe_done:
            return self._runtime_model
        self._probe_done = True
        try:
            from aura_sr import AuraSR
        except Exception as e:
            self._runtime_error = f"import aura_sr failed: {e}"
            self._runtime_model = None
            return None
        dev = pick_torch_device(None)
        self._runtime_device = dev
        try:
            # aura-sr v0.0.4 `from_pretrained` has no device arg and defaults to CUDA.
            # To support CPU-only torch builds, load checkpoint/config manually.
            from safetensors.torch import load_file as load_safetensors
            import torch

            from utils.hf_offline_first import snapshot_download_offline_first

            hf_model_path = Path(
                snapshot_download_offline_first(
                    self.model_id, component_label="AuraSR"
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
                raise FileNotFoundError("AuraSR checkpoint not found (model.safetensors/model.ckpt)")
            model.upsampler.load_state_dict(checkpoint, strict=True)
            model.upsampler.to(device=dev, dtype=torch.float32)
            model.upsampler.eval()
            self._runtime_model = model
            logging.getLogger("visuopy.hf").info(
                "IQE model runtime: provider=aura_sr model_id=%s torch_device=%s",
                self.model_id,
                dev,
            )
            return self._runtime_model
        except Exception as e:
            self._runtime_error = f"AuraSR load failed: {e}"
            self._runtime_model = None
            return None

    def _enhance_with_aura(self, pil_img: Image.Image, *, factor: int) -> Image.Image | None:
        model = self._load_runtime_model()
        if model is None:
            return None
        try:
            out = pil_img
            # AuraSR is native 4x. For 2x/3x requests we still run 4x and downscale.
            # This preserves model quality while honoring UI factor.
            out4 = model.upscale_4x_overlapped(out)
            if factor <= 1:
                return out.copy()
            if factor == 4:
                self._set_runtime(backend="aura_sr", device=self._runtime_device, note="upscale_4x_overlapped")
                return out4
            tw = max(1, pil_img.width * factor)
            th = max(1, pil_img.height * factor)
            outx = out4.resize((tw, th), Image.Resampling.LANCZOS)
            self._set_runtime(
                backend="aura_sr",
                device=self._runtime_device,
                note=f"upscale_4x_overlapped->downscale_to_{factor}x",
            )
            return outx
        except Exception as e:
            self._runtime_error = f"aura upscale failed: {e}"
            return None

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        if not isinstance(pil_img, Image.Image):
            raise TypeError("AuraSrProvider.enhance expects PIL.Image.Image")
        factor = max(1, int(params.get("upscale_factor", 2) or 2))
        aura_out = self._enhance_with_aura(pil_img, factor=factor)
        if aura_out is not None:
            return aura_out
        if factor <= 1:
            self._set_runtime(backend="pil_fallback", device="cpu", note="upscale_factor<=1")
            return pil_img.copy()
        w, h = pil_img.size
        self._set_runtime(
            backend="pil_fallback",
            device="cpu",
            note=(
                "aura-sr runtime unavailable; PIL Lanczos used"
                + (f" | {self._runtime_error}" if self._runtime_error else "")
            ),
        )
        return pil_img.resize((w * factor, h * factor), Image.Resampling.LANCZOS)

def build_spec(model_id: str) -> IqeProviderSpec:
    return IqeProviderSpec(
        key="aura_sr",
        task="super_resolution",
        model_id=model_id,
        label="AuraSR",
    )
