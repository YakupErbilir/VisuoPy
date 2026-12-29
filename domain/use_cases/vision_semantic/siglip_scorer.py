"""SigLIP zero-shot style scoring; reusable with arbitrary text labels (AI panel)."""

from __future__ import annotations

from typing import Any

import numpy as np

# Analyzer defaults (English prompts — SigLIP trained on English captions)
DEFAULT_SCENE_SIGLIP_LABELS: tuple[str, ...] = (
    "a photo of a person",
    "a photo of an animal",
    "a photo of an object",
    "a photo of a landscape",
)

# Analyzer (özel SigLIP) + AI sınıflandırma: tek softmax çağrısındaki metin etiket üst sınırı
MAX_SIGLIP_ZERO_SHOT_LABELS = 50

class SiglipScorer:
    """Image–text similarity via SigLIP; ``score_labels`` works with any prompt list."""

    def __init__(self, model_id: str, device: str) -> None:
        import logging

        from transformers import SiglipModel, SiglipProcessor  # lazy

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor = transformers_from_pretrained(
            SiglipProcessor, model_id, component_label="SiglipProcessor"
        )
        self._model = transformers_from_pretrained(
            SiglipModel, model_id, component_label="SiglipModel"
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("YERB.hf").info(
            "Vision model runtime: kind=siglip model=%s torch_device=%s",
            model_id,
            device,
        )

    @property
    def device(self) -> str:
        return self._device

    def score_labels(self, pil_rgb: Any, text_labels: list[str]) -> np.ndarray:
        """Return calibrated SigLIP sigmoid probabilities over ``text_labels`` (Zhai et al., 2023)."""
        import torch

        if not text_labels:
            return np.zeros(0, dtype=np.float32)
        inputs = self._processor(
            text=list(text_labels),
            images=pil_rgb,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        )
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            out = self._model(**inputs)
            logits = out.logits_per_image
            probs = torch.sigmoid(logits)[0].detach().cpu().numpy().astype(np.float32)
        return probs

    def score_labels_closed_set(self, pil_rgb: Any, text_labels: list[str]) -> np.ndarray:
        """Return softmax probabilities over a closed-set choice of ``text_labels``."""
        import torch

        if not text_labels:
            return np.zeros(0, dtype=np.float32)
        inputs = self._processor(
            text=list(text_labels),
            images=pil_rgb,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        )
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            out = self._model(**inputs)
            logits = out.logits_per_image
            probs = torch.softmax(logits, dim=-1)[0].detach().cpu().numpy().astype(np.float32)
        return probs
