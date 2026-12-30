"""Hugging Face RT-DETR / RT-DETRv2 object detector wrapper."""

from __future__ import annotations

from typing import Any


class RTDetrDetector:
    """Supports both RT-DETRv2 (default) and legacy RT-DETR checkpoints via AutoModel."""

    def __init__(self, model_id: str, device: str) -> None:
        import logging

        from transformers import AutoImageProcessor, AutoModelForObjectDetection

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor: Any = transformers_from_pretrained(
            AutoImageProcessor,
            model_id,
            component_label="RTDetrProcessor",
        )
        self._model: Any = transformers_from_pretrained(
            AutoModelForObjectDetection,
            model_id,
            component_label="RTDetrForObjectDetection",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=rtdetr_v2 model=%s torch_device=%s",
            model_id,
            device,
        )
        raw = getattr(self._model.config, "id2label", None) or {}
        self._id2label: dict[int, str] = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                try:
                    self._id2label[int(k)] = str(v)
                except (TypeError, ValueError):
                    continue

    def detect(
        self,
        bgr: Any,
        *,
        image_h: int,
        image_w: int,
        threshold: float = 0.35,
    ) -> list[dict[str, Any]]:
        import cv2
        import torch

        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        inputs = self._processor(images=rgb, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            outputs = self._model(**inputs)
        target_sizes = torch.tensor([[image_h, image_w]], device=self._device)
        processed = self._processor.post_process_object_detection(
            outputs, target_sizes=target_sizes, threshold=threshold
        )[0]
        out: list[dict[str, Any]] = []
        for score, label, box in zip(
            processed["scores"], processed["labels"], processed["boxes"]
        ):
            x1, y1, x2, y2 = [int(v) for v in box.tolist()]
            lid = int(label)
            cname = self._id2label.get(lid, str(lid))
            out.append(
                {
                    "bbox": [x1, y1, x2, y2],
                    "confidence": round(float(score), 4),
                    "class_id": lid,
                    "class_name": cname,
                }
            )
        return out
