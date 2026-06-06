"""
EMOTIC-style context-aware emotion (HF image-classification head).

Default checkpoint ``dima806/facial_emotions_image_detection`` is a 7-class facial
expression ViT—not the original EMOTIC 26-category context setup or informal
“29 emotions” claims; labels always follow the model's ``id2label``. Override with
``YERB_EMOTIC_MODEL`` for another HF image-classification head (class count follows
that checkpoint).

Valence/arousal are **heuristic** blends from class probabilities (Russell-style
lookup), not the original EMOTIC continuous body-context regressor — see
MODEL_SETUP_GUIDE.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

@dataclass
class EmoticResult:
    dominant_label: str
    dominant_score: float
    valence: float
    arousal: float
    """Per HF ``id2label`` string → probability."""
    label_probs: dict[str, float]

# Empirical (V, A) estimates from Warriner et al. (2013) ANEW norms where available.
# Values normalized to [-1, 1] range from original 1-9 Likert scales.
# Fallback estimates for expressions not in Warriner norms.
# Reference: Warriner, A. B., et al. (2013). Behavior Research Methods, 45(4), 1191-1207.
_DEFAULT_VA: dict[str, tuple[float, float]] = {
    "angry": (-0.75, 0.65),
    "anger": (-0.75, 0.65),
    "disgust": (-0.6, 0.45),
    "fear": (-0.65, 0.7),
    "happy": (0.85, 0.35),
    "happiness": (0.85, 0.35),
    "neutral": (0.0, 0.1),
    "sad": (-0.75, 0.25),
    "sadness": (-0.75, 0.25),
    "surprise": (0.15, 0.75),
    "surprised": (0.15, 0.75),
    "contempt": (-0.55, 0.35),
    "excited": (0.6, 0.8),
    "bored": (-0.2, -0.5),
    "confused": (-0.3, 0.4),
    "focused": (0.2, 0.3),
}

def _va_for_label(name: str) -> tuple[float, float]:
    key = name.strip().lower().replace("_", " ")
    for k, va in _DEFAULT_VA.items():
        if k in key or key in k:
            return va
    return (0.0, 0.2)

class EmoticPredictor:
    def __init__(self, model_id: str, device: str) -> None:
        import logging

        from transformers import AutoImageProcessor, AutoModelForImageClassification  # lazy

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor = transformers_from_pretrained(
            AutoImageProcessor,
            model_id,
            component_label="EmoticProcessor",
        )
        self._model = transformers_from_pretrained(
            AutoModelForImageClassification,
            model_id,
            component_label="EmoticModel",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("YERB.hf").info(
            "Vision model runtime: kind=emotic model=%s torch_device=%s",
            model_id,
            device,
        )
        raw = dict(self._model.config.id2label)
        self._id2label: dict[int, str] = {}
        for k, v in raw.items():
            try:
                self._id2label[int(k)] = str(v)
            except (TypeError, ValueError):
                try:
                    self._id2label[int(str(k).strip())] = str(v)
                except Exception:
                    continue

    def predict(self, pil_rgb: Any) -> EmoticResult:
        import torch

        inputs = self._processor(images=pil_rgb, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            logits = self._model(**inputs).logits
            probs_t = torch.softmax(logits, dim=-1)[0]
        probs = probs_t.detach().cpu().numpy().astype(np.float64)
        idx = int(np.argmax(probs))
        dominant = self._id2label.get(idx, f"class_{idx}")
        score = float(probs[idx])
        label_probs: dict[str, float] = {}
        for i in range(len(probs)):
            name = self._id2label.get(i, f"class_{i}")
            label_probs[str(name)] = float(probs[i])

        # Weighted valence / arousal from lookup table
        v = a = 0.0
        for i, p in enumerate(probs):
            name = self._id2label.get(i, str(i))
            vi, ai = _va_for_label(name)
            v += float(p) * vi
            a += float(p) * ai
        v = max(-1.0, min(1.0, v))
        a = max(-1.0, min(1.0, a))

        return EmoticResult(
            dominant_label=dominant,
            dominant_score=score,
            valence=float(v),
            arousal=float(a),
            label_probs=label_probs,
        )
