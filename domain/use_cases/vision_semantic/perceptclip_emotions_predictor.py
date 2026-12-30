"""
PerceptCLIP–Emotions (EmoSet): CLIP ViT-L/14 + LoRA + MLP head from Hugging Face.

Weights and ``modeling.py`` live on the Hub repo (default ``PerceptCLIP/PerceptCLIP_Emotions``).
Valence/arousal are **heuristic** blends from class probabilities (Russell-style anchors), like
``EmoticPredictor`` — not a native regression head.

Requires: ``torch``, ``transformers``, ``peft``, ``huggingface_hub``.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Any

import numpy as np

# EmoSet / PerceptCLIP card order (8 logits)
PERCEPTCLIP_EMOTION_LABELS: tuple[str, ...] = (
    "amusement",
    "awe",
    "contentment",
    "excitement",
    "anger",
    "disgust",
    "fear",
    "sadness",
)

_CLIP_PRETRAINED_ID = "openai/clip-vit-large-patch14"

# Rough (V, A) in [-1, 1] for perceptual emotion names
_CLASS_VA: dict[str, tuple[float, float]] = {
    "amusement": (0.72, 0.55),
    "awe": (0.35, 0.62),
    "contentment": (0.78, 0.18),
    "excitement": (0.68, 0.85),
    "anger": (-0.72, 0.78),
    "disgust": (-0.62, 0.48),
    "fear": (-0.68, 0.82),
    "sadness": (-0.75, 0.28),
}

@dataclass
class PerceptclipEmotionsResult:
    dominant_label: str
    dominant_score: float
    valence: float
    arousal: float
    label_probs: dict[str, float]

def _normalize_state_dict_keys(raw: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in raw.items():
        nk = k[7:] if k.startswith("module.") else k
        out[nk] = v
    return out

class PerceptclipEmotionsPredictor:
    """
    Loads ``modeling.clip_lora_model`` from the Hub repo and ``perceptCLIP_Emotions.pth``.
    """

    def __init__(self, repo_id: str, device: str) -> None:
        try:
            import torch  # noqa: F401
        except Exception as e:  # pragma: no cover
            raise RuntimeError("torch is required for PerceptCLIP") from e

        try:
            import peft  # noqa: F401  # required by Hub modeling.clip_lora_model
        except Exception as e:  # pragma: no cover
            raise ImportError(
                "peft is required for PerceptCLIP Emotions. "
                "Install with: pip install peft"
            ) from e

        import logging

        import torch
        from transformers import CLIPImageProcessor

        from utils.hf_offline_first import (
            hf_hub_download_offline_first,
            transformers_from_pretrained,
        )

        self._device = device
        self._repo_id = (repo_id or "").strip() or "PerceptCLIP/PerceptCLIP_Emotions"

        mpy = hf_hub_download_offline_first(
            self._repo_id, "modeling.py", component_label="perceptclip_modeling"
        )
        wpath = hf_hub_download_offline_first(
            self._repo_id,
            "perceptCLIP_Emotions.pth",
            component_label="perceptclip_weights",
        )

        spec = importlib.util.spec_from_file_location(
            "visuopy_perceptclip_emotions_modeling", mpy
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("Could not load PerceptCLIP modeling.py from Hub")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ctor = getattr(mod, "clip_lora_model", None)
        if ctor is None:
            raise RuntimeError("modeling.py has no clip_lora_model")

        self._processor = transformers_from_pretrained(
            CLIPImageProcessor,
            _CLIP_PRETRAINED_ID,
            component_label="CLIPImageProcessor",
        )
        self._model = ctor().to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=perceptclip repo=%s torch_device=%s",
            self._repo_id,
            device,
        )
        state = torch.load(wpath, map_location=device, weights_only=True)
        if not isinstance(state, dict):
            raise RuntimeError("Unexpected checkpoint format for perceptCLIP_Emotions.pth")
        state = _normalize_state_dict_keys(state)
        self._model.load_state_dict(state, strict=False)

    def predict(self, pil_rgb: Any) -> PerceptclipEmotionsResult:
        import torch

        batch = self._processor(images=pil_rgb, return_tensors="pt")
        pixel = batch["pixel_values"].to(self._device)
        with torch.inference_mode():
            logits = self._model(pixel)
            probs_t = torch.softmax(logits, dim=-1)[0]
        probs = probs_t.detach().cpu().numpy().astype(np.float64)
        n = min(len(probs), len(PERCEPTCLIP_EMOTION_LABELS))
        label_probs: dict[str, float] = {}
        for i in range(n):
            label_probs[PERCEPTCLIP_EMOTION_LABELS[i]] = float(probs[i])
        idx = int(np.argmax(probs[:n])) if n else 0
        dominant = PERCEPTCLIP_EMOTION_LABELS[idx] if idx < len(
            PERCEPTCLIP_EMOTION_LABELS
        ) else f"class_{idx}"
        score = float(probs[idx]) if n else 0.0

        v = a = 0.0
        for i in range(n):
            name = PERCEPTCLIP_EMOTION_LABELS[i]
            vi, ai = _CLASS_VA.get(name, (0.0, 0.35))
            v += float(probs[i]) * vi
            a += float(probs[i]) * ai
        v = max(-1.0, min(1.0, v))
        a = max(-1.0, min(1.0, a))

        return PerceptclipEmotionsResult(
            dominant_label=dominant,
            dominant_score=score,
            valence=float(v),
            arousal=float(a),
            label_probs=label_probs,
        )
