"""SigLIP / SigLIP 2 zero-shot scoring & affective dimensions estimator."""

from __future__ import annotations

from typing import Any

import numpy as np

# Analyzer defaults (English prompts — SigLIP / SigLIP 2 trained on English captions)
DEFAULT_SCENE_SIGLIP_LABELS: tuple[str, ...] = (
    "a photo of a person",
    "a photo of an animal",
    "a photo of an object",
    "a photo of a landscape",
)

# Bipolar affective anchor prompts used to estimate continuous scene V/A/D.
_AFFECT_VALENCE_POS: tuple[str, ...] = (
    "a pleasant, joyful, positive image",
    "a warm, happy, comforting scene",
)
_AFFECT_VALENCE_NEG: tuple[str, ...] = (
    "an unpleasant, distressing, negative image",
    "a frightening, painful, disturbing scene",
)
_AFFECT_AROUSAL_HIGH: tuple[str, ...] = (
    "an intense, exciting, alarming, high-energy image",
    "a dramatic, shocking, stimulating scene",
)
_AFFECT_AROUSAL_LOW: tuple[str, ...] = (
    "a calm, peaceful, quiet, still image",
    "a serene, relaxing, low-energy scene",
)
_AFFECT_DOMINANCE_HIGH: tuple[str, ...] = (
    "a powerful, commanding, dominant, in-control scene",
)
_AFFECT_DOMINANCE_LOW: tuple[str, ...] = (
    "a vulnerable, helpless, fragile, submissive scene",
)

# Analyzer (özel SigLIP) + AI sınıflandırma: tek çağrıdaki metin etiket üst sınırı
MAX_SIGLIP_ZERO_SHOT_LABELS = 50


def compute_affective_dimensions_from_probs(probs: np.ndarray) -> dict[str, float]:
    """Compute bounded Valence [-1, 1], Arousal [0, 1], Dominance [0, 1] from 10 bipolar sigmoid scores."""
    arr = np.asarray(probs, dtype=np.float64).reshape(-1)
    if arr.size < 10:
        raise ValueError(f"Expected 10 affective prompt probabilities, got {arr.size}")
    v_pos = float(np.mean(arr[0:2]))
    v_neg = float(np.mean(arr[2:4]))
    a_high = float(np.mean(arr[4:6]))
    a_low = float(np.mean(arr[6:8]))
    d_high = float(arr[8])
    d_low = float(arr[9])

    valence = (v_pos - v_neg) / max(1e-6, v_pos + v_neg)
    arousal = a_high / max(1e-6, a_high + a_low)
    dominance = d_high / max(1e-6, d_high + d_low)

    return {
        "valence": round(float(max(-1.0, min(1.0, valence))), 6),
        "arousal": round(float(max(0.0, min(1.0, arousal))), 6),
        "dominance": round(float(max(0.0, min(1.0, dominance))), 6),
    }


class SiglipScorer:
    """Image–text similarity via SigLIP / SigLIP 2; ``score_labels`` uses calibrated sigmoid."""

    def __init__(self, model_id: str, device: str) -> None:
        import logging

        from transformers import AutoModel, AutoProcessor  # lazy

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor: Any = transformers_from_pretrained(
            AutoProcessor, model_id, component_label="SiglipProcessor"
        )
        self._model: Any = transformers_from_pretrained(
            AutoModel, model_id, component_label="SiglipModel"
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=siglip2 model=%s torch_device=%s",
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

    def score_affective_dimensions(self, pil_rgb: Any) -> dict[str, float]:
        """Estimate continuous scene Valence [-1, 1], Arousal [0, 1], and Dominance [0, 1]."""
        prompts = list(
            _AFFECT_VALENCE_POS
            + _AFFECT_VALENCE_NEG
            + _AFFECT_AROUSAL_HIGH
            + _AFFECT_AROUSAL_LOW
            + _AFFECT_DOMINANCE_HIGH
            + _AFFECT_DOMINANCE_LOW
        )
        probs = self.score_labels(pil_rgb, prompts)
        return compute_affective_dimensions_from_probs(probs)
