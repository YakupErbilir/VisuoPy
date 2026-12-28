"""Pure Hugging Face model cache path resolution helpers (zero Qt / application deps)."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from utils.config_manager import resolve_hf_cache_dir


def _safe_hf_models_suffix(model_id: str) -> str:
    return (model_id or "").strip().replace("/", "--")


@lru_cache(maxsize=128)
def _bundled_hf_repo_cache_dir(model_id: str) -> Path | None:
    """
    PyInstaller: ``--add-data models;models`` → ``sys._MEIPASS/models/models--<repo>/``.
    Used for read-only inference when the user HF cache is empty or offline.
    """
    if not getattr(sys, "frozen", False):
        return None
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return None
    suffix = _safe_hf_models_suffix(model_id)
    if not suffix:
        return None
    root = Path(str(meipass)) / "models" / f"models--{suffix}"
    if not root.is_dir():
        return None
    try:
        if not any(p.is_file() for p in root.rglob("*")):
            return None
    except OSError:
        return None
    return root


def writable_hf_model_cache_dir(
    model_id: str,
    *,
    cache_dir: Path | None = None,
) -> Path:
    """
    User-writable Hugging Face hub repo directory (standard ``models--*`` layout).
    Always use this for deletes / ensuring download targets — never the PyInstaller bundle.
    """
    base = cache_dir or resolve_hf_cache_dir()
    return base / f"models--{_safe_hf_models_suffix(model_id)}"


def model_cache_dir_for(
    model_id: str,
    cache_dir: Path | None = None,
) -> Path:
    """
    Resolved repo folder for *reading* (IQE providers, UI \"cached?\" checks).

    When ``cache_dir`` is omitted and the app is frozen, a non-empty bundled tree under
    ``_MEIPASS/models/models--…`` wins so shipped checkpoints work without setting
    ``HF_HUB_CACHE``. Downloads still use :func:`writable_hf_model_cache_dir` /
    Hugging Face defaults (user cache).
    """
    if cache_dir is not None:
        return cache_dir / f"models--{_safe_hf_models_suffix(model_id)}"
    bundled = _bundled_hf_repo_cache_dir(model_id)
    if bundled is not None:
        return bundled
    base = resolve_hf_cache_dir()
    return base / f"models--{_safe_hf_models_suffix(model_id)}"
