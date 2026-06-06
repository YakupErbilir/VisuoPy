"""
Derin JSON-serialize edilebilir ağaç (``json.dump`` öncesi); Qt yok.

**Tercih edilen import (yeni kod):** ``from utils.json_safe import json_safe_deep``
veya ``from utils import json_safe_deep`` (paket ``__init__``).

``preset_params_to_json_safe`` aynı fonksiyondur (eski ad); ``utils.config_manager``
üzerinden de re-export edilir — geriye dönük import yolları için.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

__all__ = ("json_safe_deep", "preset_params_to_json_safe")

def json_safe_deep(obj: Any) -> Any:
    """
    Preset, senaryo, profil ve ana ``app_config`` gövdelerini ``json.dump`` ile
    yazılabilir yapıya dönüştürür (derin kopya).
    ``Enum``, ``set``, ``Path`` gibi tipleri normalize eder; çağıranın dict'ini değiştirmez.
    """
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, Enum):
        return obj.name.lower()
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): json_safe_deep(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe_deep(x) for x in obj]
    if isinstance(obj, set):
        items = [json_safe_deep(x) for x in obj]
        try:
            return sorted(items)
        except TypeError:
            return items
    raise TypeError(
        f"json_safe_deep: desteklenmeyen tip {type(obj).__name__!r}"
    )

# Eski ad (İterasyon 68–71); ``config_manager`` ile uyum için aynı nesne.
preset_params_to_json_safe = json_safe_deep
