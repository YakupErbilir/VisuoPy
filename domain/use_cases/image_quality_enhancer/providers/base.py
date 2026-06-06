"""Base contracts for IQE providers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

@dataclass(frozen=True)
class IqeProviderSpec:
    key: str
    task: str
    model_id: str
    label: str

class IqeProviderBase:
    def __init__(self, spec: IqeProviderSpec, model_cache_dir: Path):
        self._spec = spec
        self._model_cache_dir = model_cache_dir
        self._runtime_backend = "unknown"
        self._runtime_device = "unknown"
        self._runtime_note = ""

    @property
    def spec(self) -> IqeProviderSpec:
        return self._spec

    @property
    def model_id(self) -> str:
        return self._spec.model_id

    @property
    def model_cache_dir(self) -> Path:
        return self._model_cache_dir

    def is_available(self) -> bool:
        return self._model_cache_dir.exists()

    def _set_runtime(self, *, backend: str, device: str, note: str = "") -> None:
        self._runtime_backend = str(backend or "unknown")
        self._runtime_device = str(device or "unknown")
        self._runtime_note = str(note or "")

    def runtime_info(self) -> dict[str, str]:
        return {
            "backend": self._runtime_backend,
            "device": self._runtime_device,
            "note": self._runtime_note,
        }

    def enhance(self, pil_img: Any, params: dict[str, Any]) -> Any:
        raise NotImplementedError
