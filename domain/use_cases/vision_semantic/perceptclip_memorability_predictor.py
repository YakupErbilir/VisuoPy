"""PerceptCLIP–Memorability predictor (CLIP ViT-L/14 + LoRA + MLP head on LaMem)."""

from __future__ import annotations

import importlib.util
import logging
from typing import Any

_CLIP_PRETRAINED_ID = "openai/clip-vit-large-patch14"


def normalize_memorability_score(raw_value: float) -> tuple[float, str]:
    """Clamp predicted memorability score to ``[0, 1]`` and assign tier label."""
    score = max(0.0, min(1.0, float(raw_value)))
    if score < 0.55:
        tier = "low"
    elif score > 0.75:
        tier = "high"
    else:
        tier = "medium"
    return (round(score, 6), tier)


class PerceptclipMemorabilityPredictor:
    """Loads ``modeling.clip_lora_model`` and ``perceptCLIP_Memorability.pth`` from HF Hub."""

    def __init__(self, repo_id: str, device: str) -> None:
        try:
            import torch  # noqa: F401
        except Exception as e:  # pragma: no cover
            raise RuntimeError("torch is required for PerceptCLIP Memorability") from e

        try:
            import peft  # noqa: F401
        except Exception as e:  # pragma: no cover
            raise ImportError(
                "peft is required for PerceptCLIP Memorability. "
                "Install with: pip install peft"
            ) from e

        import torch
        from transformers import CLIPImageProcessor

        from utils.hf_offline_first import (
            hf_hub_download_offline_first,
            transformers_from_pretrained,
        )

        self._device = device
        self._repo_id = (repo_id or "").strip() or "PerceptCLIP/PerceptCLIP_Memorability"

        mpy = hf_hub_download_offline_first(
            self._repo_id, "modeling.py", component_label="perceptclip_mem_modeling"
        )
        wpath = hf_hub_download_offline_first(
            self._repo_id,
            "perceptCLIP_Memorability.pth",
            component_label="perceptclip_mem_weights",
        )

        spec = importlib.util.spec_from_file_location(
            "visuopy_perceptclip_memorability_modeling", mpy
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("Could not load PerceptCLIP Memorability modeling.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ctor = getattr(mod, "clip_lora_model", None)
        if ctor is None:
            raise RuntimeError("PerceptCLIP Memorability modeling.py has no clip_lora_model")

        self._processor: Any = transformers_from_pretrained(
            CLIPImageProcessor,
            _CLIP_PRETRAINED_ID,
            component_label="CLIPImageProcessor",
        )
        self._model: Any = ctor().to(device)
        self._model.eval()
        state = torch.load(wpath, map_location=device, weights_only=True)
        if isinstance(state, dict):
            cleaned = {
                (k[7:] if k.startswith("module.") else k): v
                for k, v in state.items()
            }
            self._model.load_state_dict(cleaned, strict=False)
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=perceptclip_memorability repo=%s torch_device=%s",
            self._repo_id,
            device,
        )

    def predict(self, pil_rgb: Any) -> tuple[float, str]:
        import torch

        batch = self._processor(images=pil_rgb.convert("RGB"), return_tensors="pt")
        pixel = batch["pixel_values"].to(self._device)
        with torch.inference_mode():
            out = self._model(pixel)
            raw = float(out.reshape(-1)[0].detach().float().cpu().item())
        return normalize_memorability_score(raw)
