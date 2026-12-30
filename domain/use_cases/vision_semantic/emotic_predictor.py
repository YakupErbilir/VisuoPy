"""Facial emotion & continuous Valence/Arousal predictor.

Primary backend (default catalog entry ``sb-ai-lab/EmotiEffLib-enet-b0-8-va-mtl``):
  HSEmotion / EmotiEffLib multi-task EfficientNet-B0 ONNX trained on AffectNet.
  Produces 8 discrete AffectNet emotions AND direct continuous neural Valence
  and Arousal regression outputs in [-1, 1] (``va_source="neural_mtl"``).

Fallback backend (when ``VISUOPY_EMOTIC_MODEL`` overrides to a HF ViT checkpoint):
  Transformers ``AutoModelForImageClassification`` with Warriner et al. (2013)
  ANEW lookup blend (``va_source="anew_lookup"``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from domain.use_cases.model_cache_paths import model_cache_dir_for

HSEMOTION_AFFECTNET8_LABELS: tuple[str, ...] = (
    "Anger",
    "Contempt",
    "Disgust",
    "Fear",
    "Happiness",
    "Neutral",
    "Sadness",
    "Surprise",
)

_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass
class EmoticResult:
    dominant_label: str
    dominant_score: float
    valence: float
    arousal: float
    label_probs: dict[str, float]
    va_source: str = "anew_lookup"


# Empirical (V, A) estimates from Warriner et al. (2013) ANEW norms (fallback only).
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


def parse_hsemotion_mtl_output(raw_vec: np.ndarray) -> EmoticResult:
    """Parse raw 10-element ``enet_b0_8_va_mtl`` output into AffectNet-8 + V/A."""
    vec = np.asarray(raw_vec, dtype=np.float64).reshape(-1)
    if vec.size < 10:
        raise ValueError(
            f"Expected at least 10 outputs from enet_b0_8_va_mtl, got {vec.size}"
        )
    logits = vec[:8]
    shifted = logits - float(np.max(logits))
    exp_l = np.exp(shifted)
    probs = exp_l / float(np.sum(exp_l))

    idx = int(np.argmax(probs))
    label_probs = {
        HSEMOTION_AFFECTNET8_LABELS[i]: float(probs[i])
        for i in range(8)
    }
    valence = float(max(-1.0, min(1.0, vec[8])))
    arousal = float(max(-1.0, min(1.0, vec[9])))
    return EmoticResult(
        dominant_label=HSEMOTION_AFFECTNET8_LABELS[idx],
        dominant_score=float(probs[idx]),
        valence=valence,
        arousal=arousal,
        label_probs=label_probs,
        va_source="neural_mtl",
    )


def _find_onnx_artifact(model_id: str) -> Path | None:
    try:
        cache_dir = model_cache_dir_for(model_id)
    except Exception:
        return None
    if not cache_dir.is_dir():
        return None
    candidates = [
        p
        for p in cache_dir.rglob("*.onnx")
        if p.is_file() and p.stat().st_size > 1024
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: (0 if "va_mtl" in p.name.lower() else 1, len(str(p))))
    return candidates[0]


def _load_haar_cascade() -> Any | None:
    try:
        path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"  # type: ignore[attr-defined]
        if path.is_file():
            cc = cv2.CascadeClassifier(str(path))
            if not cc.empty():
                return cc
    except Exception:
        pass
    return None


class EmoticPredictor:
    def __init__(self, model_id: str, device: str) -> None:
        self._device = device
        self._model_id = model_id
        self._onnx_session: Any | None = None
        self._onnx_input_name: str = ""
        self._face_cascade: Any | None = None
        self._processor: Any | None = None
        self._model: Any | None = None
        self._id2label: dict[int, str] = {}

        onnx_path = _find_onnx_artifact(model_id)
        if onnx_path is not None:
            self._init_onnx(onnx_path, device)
            return

        # Fallback: standard Hugging Face image-classification checkpoint.
        self._init_transformers(model_id, device)

    def _init_onnx(self, onnx_path: Path, device: str) -> None:
        import onnxruntime as ort

        avail = set(ort.get_available_providers())
        providers: list[str] = []
        if device == "cuda" and "CUDAExecutionProvider" in avail:
            providers.append("CUDAExecutionProvider")
        providers.append("CPUExecutionProvider")
        try:
            sess = ort.InferenceSession(str(onnx_path), providers=providers)
        except Exception:
            sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self._onnx_session = sess
        self._onnx_input_name = sess.get_inputs()[0].name
        self._face_cascade = _load_haar_cascade()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=hsemotion_onnx model=%s path=%s providers=%s",
            self._model_id,
            onnx_path.name,
            sess.get_providers(),
        )

    def _init_transformers(self, model_id: str, device: str) -> None:
        from transformers import AutoImageProcessor, AutoModelForImageClassification

        from utils.hf_offline_first import transformers_from_pretrained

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
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=emotic_hf model=%s torch_device=%s",
            model_id,
            device,
        )
        raw = dict(self._model.config.id2label)
        for k, v in raw.items():
            try:
                self._id2label[int(k)] = str(v)
            except (TypeError, ValueError):
                try:
                    self._id2label[int(str(k).strip())] = str(v)
                except Exception:
                    continue

    def _crop_primary_face_rgb(self, rgb_np: np.ndarray) -> np.ndarray:
        if self._face_cascade is None:
            return rgb_np
        h, w = rgb_np.shape[:2]
        gray = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2GRAY)
        try:
            faces = self._face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=4,
                minSize=(max(24, w // 12), max(24, h // 12)),
            )
        except Exception:
            return rgb_np
        if faces is None or len(faces) == 0:
            return rgb_np
        x, y, fw, fh = max(faces, key=lambda b: int(b[2]) * int(b[3]))
        pad_x = int(round(fw * 0.15))
        pad_y = int(round(fh * 0.15))
        x1 = max(0, int(x) - pad_x)
        y1 = max(0, int(y) - pad_y)
        x2 = min(w, int(x + fw) + pad_x)
        y2 = min(h, int(y + fh) + pad_y)
        if x2 <= x1 or y2 <= y1:
            return rgb_np
        return rgb_np[y1:y2, x1:x2]

    def _predict_onnx(self, pil_rgb: Any) -> EmoticResult:
        assert self._onnx_session is not None
        rgb_np = np.asarray(pil_rgb.convert("RGB"), dtype=np.uint8)
        crop = self._crop_primary_face_rgb(rgb_np)
        resized = cv2.resize(crop, (224, 224), interpolation=cv2.INTER_LINEAR)
        arr = resized.astype(np.float32) / 255.0
        norm = (arr - _IMAGENET_MEAN) / _IMAGENET_STD
        chw = np.transpose(norm, (2, 0, 1))[None, ...].astype(np.float32)
        outputs = self._onnx_session.run(None, {self._onnx_input_name: chw})
        return parse_hsemotion_mtl_output(outputs[0][0])

    def predict(self, pil_rgb: Any) -> EmoticResult:
        if self._onnx_session is not None:
            return self._predict_onnx(pil_rgb)

        import torch

        assert self._processor is not None and self._model is not None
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
            va_source="anew_lookup",
        )
