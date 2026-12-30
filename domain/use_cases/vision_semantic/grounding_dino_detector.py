"""Grounding DINO open-vocabulary text-prompted object detector."""

from __future__ import annotations

import inspect
import logging
from typing import Any

DEFAULT_GROUNDING_QUERIES: tuple[str, ...] = (
    "person",
    "face",
    "animal",
    "object",
    "text",
)


def format_grounding_prompt(queries: list[str] | tuple[str, ...] | None) -> str:
    """Format arbitrary labels into Grounding DINO period-separated prompt string."""
    cleaned: list[str] = []
    seen: set[str] = set()
    source = queries if queries else DEFAULT_GROUNDING_QUERIES
    for q in source:
        s = str(q).strip().lower().strip(".")
        if s and s not in seen:
            seen.add(s)
            cleaned.append(s)
    if not cleaned:
        cleaned = list(DEFAULT_GROUNDING_QUERIES)
    return ". ".join(cleaned) + "."


class GroundingDinoDetector:
    """Open-vocabulary object localization returning bounding boxes + confidence."""

    def __init__(self, model_id: str, device: str) -> None:
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor: Any = transformers_from_pretrained(
            AutoProcessor,
            model_id,
            component_label="GroundingDinoProcessor",
        )
        self._model: Any = transformers_from_pretrained(
            AutoModelForZeroShotObjectDetection,
            model_id,
            component_label="GroundingDinoForZeroShotObjectDetection",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=grounding_dino model=%s torch_device=%s",
            model_id,
            device,
        )

    def detect(
        self,
        pil_rgb: Any,
        *,
        queries: list[str] | tuple[str, ...] | None = None,
        box_threshold: float = 0.30,
        text_threshold: float = 0.25,
    ) -> list[dict[str, Any]]:
        import torch

        rgb = pil_rgb.convert("RGB")
        prompt = format_grounding_prompt(queries)
        inputs = self._processor(images=rgb, text=prompt, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            outputs = self._model(**inputs)

        post_fn = self._processor.post_process_grounded_object_detection
        sig_params = inspect.signature(post_fn).parameters
        kwargs: dict[str, Any] = {
            "target_sizes": [(rgb.height, rgb.width)],
            "text_threshold": float(text_threshold),
        }
        if "box_threshold" in sig_params:
            kwargs["box_threshold"] = float(box_threshold)
        else:
            kwargs["threshold"] = float(box_threshold)
        if "input_ids" in sig_params and "input_ids" in inputs:
            kwargs["input_ids"] = inputs["input_ids"]

        result = post_fn(outputs, **kwargs)[0]
        boxes = result.get("boxes", [])
        scores = result.get("scores", [])
        labels = result.get("text_labels") or result.get("labels") or []

        out: list[dict[str, Any]] = []
        for idx, (box, score) in enumerate(zip(boxes, scores)):
            x1, y1, x2, y2 = [float(v) for v in box.tolist()]
            raw_lbl = labels[idx] if idx < len(labels) else "object"
            label = str(raw_lbl).strip() or "object"
            out.append(
                {
                    "bbox": [x1, y1, x2, y2],
                    "confidence": round(float(score), 4),
                    "class_name": label,
                }
            )
        return out
