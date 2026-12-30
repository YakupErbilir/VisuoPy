"""Florence-2 unified vision analyzer: captioning, OCR, and spatial localization."""

from __future__ import annotations

import logging
from typing import Any


def parse_florence2_spatial_result(
    parsed: dict[str, Any],
    task_token: str,
) -> list[dict[str, Any]]:
    """Normalize Florence-2 ``<OD>`` / ``<DENSE_REGION_CAPTION>`` parsed dict into detections."""
    payload = parsed.get(task_token)
    if not isinstance(payload, dict):
        return []
    bboxes = payload.get("bboxes") or []
    labels = payload.get("labels") or []
    out: list[dict[str, Any]] = []
    for i, box in enumerate(bboxes):
        if not isinstance(box, (list, tuple)) or len(box) < 4:
            continue
        raw_lbl = labels[i] if i < len(labels) else "region"
        label = str(raw_lbl).strip() or "region"
        out.append(
            {
                "bbox": [float(box[0]), float(box[1]), float(box[2]), float(box[3])],
                "class_name": label,
                "confidence": 1.0,
            }
        )
    return out


def parse_florence2_ocr_result(parsed: dict[str, Any]) -> dict[str, Any]:
    """Normalize Florence-2 ``<OCR_WITH_REGION>`` parsed dict into summary + regions."""
    payload = parsed.get("<OCR_WITH_REGION>")
    if not isinstance(payload, dict):
        return {"has_text": False, "count": 0, "texts": [], "regions": []}
    quads = payload.get("quad_boxes") or []
    labels = payload.get("labels") or []
    texts: list[str] = []
    regions: list[dict[str, Any]] = []
    for i, raw_lbl in enumerate(labels):
        txt = str(raw_lbl).replace("</s>", "").replace("<s>", "").strip()
        if not txt:
            continue
        texts.append(txt)
        bbox: list[float] | None = None
        if i < len(quads) and isinstance(quads[i], (list, tuple)) and len(quads[i]) >= 8:
            xs = [float(quads[i][j]) for j in (0, 2, 4, 6)]
            ys = [float(quads[i][j]) for j in (1, 3, 5, 7)]
            bbox = [min(xs), min(ys), max(xs), max(ys)]
        regions.append({"text": txt, "bbox": bbox})
    return {
        "has_text": len(texts) > 0,
        "count": len(texts),
        "texts": texts,
        "regions": regions,
    }


class Florence2Analyzer:
    """Single shared Florence-2 model serving caption, OCR, and coordinate-plane tasks."""

    def __init__(self, model_id: str, device: str) -> None:
        import torch
        from transformers import AutoProcessor, Florence2ForConditionalGeneration

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._dtype = torch.float16 if device == "cuda" else torch.float32

        self._processor: Any = transformers_from_pretrained(
            AutoProcessor,
            model_id,
            component_label="Florence2Processor",
        )
        self._model: Any
        try:
            self._model = transformers_from_pretrained(
                Florence2ForConditionalGeneration,
                model_id,
                component_label="Florence2ForConditionalGeneration",
            )
        except ValueError:
            from transformers import AutoModelForCausalLM

            self._model = transformers_from_pretrained(
                AutoModelForCausalLM,
                model_id,
                component_label="Florence2Remote",
                trust_remote_code=True,
            )
        self._model.to(device=device, dtype=self._dtype)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=florence2 model=%s torch_device=%s dtype=%s",
            model_id,
            device,
            self._dtype,
        )

    def _run_task(
        self,
        pil_rgb: Any,
        task_token: str,
        *,
        max_new_tokens: int = 512,
        num_beams: int = 3,
    ) -> dict[str, Any]:
        import torch

        rgb = pil_rgb.convert("RGB")
        inputs = self._processor(text=task_token, images=rgb, return_tensors="pt")
        moved: dict[str, Any] = {}
        for k, v in inputs.items():
            if hasattr(v, "to"):
                if k == "pixel_values":
                    moved[k] = v.to(device=self._device, dtype=self._dtype)
                else:
                    moved[k] = v.to(device=self._device)
            else:
                moved[k] = v

        with torch.inference_mode():
            generated_ids = self._model.generate(
                input_ids=moved["input_ids"],
                pixel_values=moved["pixel_values"],
                max_new_tokens=max_new_tokens,
                num_beams=num_beams,
            )
        generated_text = self._processor.batch_decode(
            generated_ids, skip_special_tokens=False
        )[0]
        parsed = self._processor.post_process_generation(
            generated_text,
            task=task_token,
            image_size=(rgb.width, rgb.height),
        )
        return parsed if isinstance(parsed, dict) else {}

    def caption(
        self,
        pil_rgb: Any,
        *,
        detailed: bool = True,
        max_new_tokens: int = 128,
    ) -> str:
        task_token = "<MORE_DETAILED_CAPTION>" if detailed else "<CAPTION>"
        parsed = self._run_task(
            pil_rgb, task_token, max_new_tokens=max_new_tokens, num_beams=3
        )
        text = parsed.get(task_token, "")
        return str(text or "").strip()

    def detect_ocr(self, pil_rgb: Any) -> dict[str, Any]:
        parsed = self._run_task(
            pil_rgb, "<OCR_WITH_REGION>", max_new_tokens=512, num_beams=3
        )
        return parse_florence2_ocr_result(parsed)

    def detect_spatial(
        self,
        pil_rgb: Any,
        *,
        mode: str = "od",
    ) -> list[dict[str, Any]]:
        norm = (mode or "od").strip().lower()
        task_token = "<DENSE_REGION_CAPTION>" if norm == "dense_region" else "<OD>"
        parsed = self._run_task(
            pil_rgb, task_token, max_new_tokens=512, num_beams=3
        )
        return parse_florence2_spatial_result(parsed, task_token)
