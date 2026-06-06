"""
Model cache helpers for Torch/Hugging Face models.

``resolve_hf_cache_dir`` canonical implementation lives in ``utils.config_manager``
and is imported here for the service API (Settings, preload).
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable

from utils.hf_offline_first import snapshot_download_offline_first
from utils.config_manager import (
    default_detection_mode,
    default_vision_blip_hf_id,
    default_vision_emotic_hf_id,
    default_vision_iqe_aurasr_hf_id,
    default_vision_iqe_fftformer_hf_id,
    default_vision_iqe_pftsr_hf_id,
    default_vision_iqe_restormer_hf_id,
    default_vision_iqe_scunet_hf_id,
    default_vision_iqe_swinir_hf_id,
    default_vision_perceptclip_hf_id,
    default_vision_rtdetr_hf_id,
    default_vision_siglip_hf_id,
    resolve_hf_cache_dir,
)

def _is_windows_symlink_privilege_error(exc: Exception) -> bool:
    # Windows without Developer Mode/admin may reject symlink creation
    # with WinError 1314 during HF snapshot materialization.
    return bool(getattr(exc, "winerror", None) == 1314)

def vision_hf_model_ids() -> list[str]:
    return [
        default_vision_emotic_hf_id(),
        default_vision_perceptclip_hf_id(),
        default_vision_siglip_hf_id(),
        default_vision_blip_hf_id(),
        default_vision_rtdetr_hf_id(),
        default_vision_iqe_aurasr_hf_id(),
        default_vision_iqe_pftsr_hf_id(),
        default_vision_iqe_restormer_hf_id(),
        default_vision_iqe_scunet_hf_id(),
        default_vision_iqe_fftformer_hf_id(),
        default_vision_iqe_swinir_hf_id(),
    ]

def vision_hf_metric_model_map() -> dict[str, str]:
    return {
        "emotion_emotic": default_vision_emotic_hf_id(),
        "emotion_perceptclip": default_vision_perceptclip_hf_id(),
        "scene_siglip": default_vision_siglip_hf_id(),
        "caption_blip": default_vision_blip_hf_id(),
        "object_detection": default_vision_rtdetr_hf_id(),
    }

def vision_siglip_model_id() -> str:
    return default_vision_siglip_hf_id()

def vision_rtdetr_model_id() -> str:
    return default_vision_rtdetr_hf_id()

def iqe_aurasr_model_id() -> str:
    return default_vision_iqe_aurasr_hf_id()

def iqe_pftsr_model_id() -> str:
    return default_vision_iqe_pftsr_hf_id()

def iqe_restormer_model_id() -> str:
    return default_vision_iqe_restormer_hf_id()

def iqe_scunet_model_id() -> str:
    return default_vision_iqe_scunet_hf_id()

def iqe_fftformer_model_id() -> str:
    return default_vision_iqe_fftformer_hf_id()

def iqe_swinir_model_id() -> str:
    return default_vision_iqe_swinir_hf_id()

def analyzer_default_detection_mode() -> str:
    return default_detection_mode()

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

def writable_hf_model_cache_dir(model_id: str, *, cache_dir: Path | None = None) -> Path:
    """
    User-writable Hugging Face hub repo directory (standard ``models--*`` layout).
    Always use this for deletes / ensuring download targets — never the PyInstaller bundle.
    """
    base = cache_dir or resolve_hf_cache_dir()
    return base / f"models--{_safe_hf_models_suffix(model_id)}"

def model_cache_dir_for(model_id: str, cache_dir: Path | None = None) -> Path:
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

def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total

def format_bytes(n: int) -> str:
    value = float(max(0, n))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{int(value)} B"

def clear_hf_cache_dir(cache_dir: Path) -> tuple[int, int]:
    """
    Return (deleted_files, deleted_dirs).
    """
    if not cache_dir.exists():
        return 0, 0
    deleted_files = 0
    deleted_dirs = 0
    for p in sorted(cache_dir.rglob("*"), reverse=True):
        try:
            if p.is_file():
                p.unlink()
                deleted_files += 1
            elif p.is_dir():
                p.rmdir()
                deleted_dirs += 1
        except OSError:
            pass
    return deleted_files, deleted_dirs

def clear_hf_model_cache(model_id: str, *, cache_dir: Path | None = None) -> tuple[int, int]:
    model_dir = writable_hf_model_cache_dir(model_id, cache_dir=cache_dir)
    if not model_dir.exists():
        return 0, 0
    return clear_hf_cache_dir(model_dir)

def preload_hf_models(
    model_ids: list[str],
    *,
    downloader: Callable[[str], str] | None = None,
) -> tuple[list[str], list[str]]:
    loaded: list[str] = []
    errors: list[str] = []

    if downloader is None:
        from huggingface_hub import snapshot_download
        from huggingface_hub.utils import disable_progress_bars

        # EXE (windowed) mode can provide no stderr/stdout stream.
        # Disable HF progress bars to avoid tqdm writing to None.
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        disable_progress_bars()
        cache_root = resolve_hf_cache_dir()

        def _downloader(repo_id: str) -> str:
            try:
                return snapshot_download_offline_first(
                    repo_id, cache_dir=cache_root, component_label="preload"
                )
            except Exception as e:
                if not _is_windows_symlink_privilege_error(e):
                    raise
                # Fallback path for non-privileged Windows accounts:
                # materialize files without symlink usage.
                safe = repo_id.replace("/", "--")
                local_dir = cache_root / "_materialized_nosymlink" / safe
                local_dir.mkdir(parents=True, exist_ok=True)
                try:
                    return str(
                        snapshot_download(
                            repo_id=repo_id,
                            cache_dir=str(cache_root),
                            local_dir=str(local_dir),
                            local_dir_use_symlinks=False,
                        )
                    )
                except TypeError:
                    # Compatibility fallback for hub versions where
                    # ``local_dir_use_symlinks`` is unavailable.
                    return str(
                        snapshot_download(
                            repo_id=repo_id,
                            cache_dir=str(cache_root),
                            local_dir=str(local_dir),
                        )
                    )

        downloader = _downloader

    for mid in model_ids:
        model_id = (mid or "").strip()
        if not model_id:
            continue
        try:
            downloader(model_id)
            loaded.append(model_id)
        except Exception as e:
            errors.append(f"{model_id}: {e}")
    return loaded, errors

def hf_model_cache_statuses(
    model_ids: list[str],
    *,
    cache_dir: Path | None = None,
) -> list[dict[str, str | int | bool]]:
    out: list[dict[str, str | int | bool]] = []
    for mid in model_ids:
        model_id = (mid or "").strip()
        if not model_id:
            continue
        if cache_dir is None:
            mdir = model_cache_dir_for(model_id)
        else:
            mdir = model_cache_dir_for(model_id, cache_dir)
        exists = mdir.exists()
        size = dir_size_bytes(mdir) if exists else 0
        latest_ts = 0.0
        if exists:
            for p in mdir.rglob("*"):
                try:
                    ts = p.stat().st_mtime
                    if ts > latest_ts:
                        latest_ts = ts
                except OSError:
                    pass
            if latest_ts <= 0:
                try:
                    latest_ts = mdir.stat().st_mtime
                except OSError:
                    latest_ts = 0.0
        updated = (
            datetime.fromtimestamp(latest_ts).strftime("%Y-%m-%d %H:%M:%S")
            if latest_ts > 0
            else "-"
        )
        out.append(
            {
                "model_id": model_id,
                "exists": exists,
                "size_bytes": size,
                "size_human": format_bytes(size),
                "path": str(mdir),
                "updated_at": updated,
            }
        )
    return out

