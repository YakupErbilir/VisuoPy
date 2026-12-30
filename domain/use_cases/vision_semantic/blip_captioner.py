"""BLIP image captioning."""

from __future__ import annotations

from typing import Any

class BlipCaptioner:
    def __init__(self, model_id: str, device: str) -> None:
        import logging

        from transformers import BlipForConditionalGeneration, BlipProcessor  # lazy

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor = transformers_from_pretrained(
            BlipProcessor, model_id, component_label="BlipProcessor"
        )
        self._model = transformers_from_pretrained(
            BlipForConditionalGeneration,
            model_id,
            component_label="BlipForConditionalGeneration",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=blip model=%s torch_device=%s",
            model_id,
            device,
        )

    def caption(self, pil_rgb: Any, *, max_new_tokens: int = 64) -> str:
        import torch

        inputs = self._processor(pil_rgb, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            ids = self._model.generate(**inputs, max_new_tokens=max_new_tokens)
        text = self._processor.decode(ids[0], skip_special_tokens=True)
        return (text or "").strip()
