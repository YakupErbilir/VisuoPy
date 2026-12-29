"""
Model cache helpers for Torch/Hugging Face models.

``resolve_hf_cache_dir`` canonical implementation lives in ``utils.config_manager``
and is imported here for the service API (Settings, preload).
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable

from domain.use_cases.model_cache_paths import (
    _bundled_hf_repo_cache_dir,
    _safe_hf_models_suffix,
    model_cache_dir_for,
    writable_hf_model_cache_dir,
)
from domain.use_cases.model_catalog import (
    get_direct_url_for_model_id,
    get_download_spec_for_model_id,
    list_model_catalog,
)
from utils.hf_offline_first import snapshot_download_offline_first
from utils.config_manager import (
    default_detection_mode,
    default_vision_deepgaze_hf_id,
    default_vision_depth_anything_hf_id,
    default_vision_dinov2_hf_id,
    default_vision_emotic_hf_id,
    default_vision_florence2_hf_id,
    default_vision_grounding_dino_hf_id,
    default_vision_iqe_aurasr_hf_id,
    default_vision_iqe_fftformer_hf_id,
    default_vision_iqe_pftsr_hf_id,
    default_vision_iqe_restormer_hf_id,
    default_vision_iqe_scunet_hf_id,
    default_vision_iqe_swinir_hf_id,
    default_vision_memorability_hf_id,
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
    seen: set[str] = set()
    out: list[str] = []
    for entry in list_model_catalog():
        if entry.model_id and entry.model_id not in seen:
            seen.add(entry.model_id)
            out.append(entry.model_id)
    return out

def vision_hf_metric_model_map() -> dict[str, str]:
    florence_id = default_vision_florence2_hf_id()
    return {
        "emotion_emotic": default_vision_emotic_hf_id(),
        "emotion_perceptclip": default_vision_perceptclip_hf_id(),
        "scene_siglip": default_vision_siglip_hf_id(),
        "caption_florence2": florence_id,
        "ocr_florence2": florence_id,
        "spatial_florence2": florence_id,
        "caption_blip": florence_id,
        "spatial_grounding_dino": default_vision_grounding_dino_hf_id(),
        "depth_anything_v2": default_vision_depth_anything_hf_id(),
        "similarity_dinov2": default_vision_dinov2_hf_id(),
        "saliency_deepgaze": default_vision_deepgaze_hf_id(),
        "memorability_perceptclip": default_vision_memorability_hf_id(),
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
        try:
            from huggingface_hub.utils.tqdm import disable_progress_bars
        except ImportError:
            from huggingface_hub.utils import disable_progress_bars

        # EXE (windowed) mode can provide no stderr/stdout stream.
        # Disable HF progress bars to avoid tqdm writing to None.
        # Disable hf_xet on Windows where Xet transfers can stall at 0 B.
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        try:
            import sys as _sys

            _hh_const = _sys.modules.get("huggingface_hub.constants")
            if _hh_const is not None and hasattr(_hh_const, "HF_HUB_DISABLE_XET"):
                setattr(_hh_const, "HF_HUB_DISABLE_XET", True)
        except Exception:
            pass
        disable_progress_bars()
        cache_root = resolve_hf_cache_dir()

        def _download_direct_url(
            repo_id: str, url: str, filename: str
        ) -> str:
            import urllib.request

            if not url.startswith("https://"):
                raise ValueError(f"Direct model URL must use HTTPS: {url}")
            safe_name = Path(filename).name
            model_dir = writable_hf_model_cache_dir(repo_id, cache_dir=cache_root)
            snap_dir = model_dir / "snapshots" / "main"
            snap_dir.mkdir(parents=True, exist_ok=True)
            dest = snap_dir / safe_name
            tmp_dest = snap_dir / f"{safe_name}.tmp"
            req = urllib.request.Request(
                url, headers={"User-Agent": "VisuoPy/1.0"}
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    with open(tmp_dest, "wb") as out_f:
                        while True:
                            chunk = resp.read(1024 * 256)
                            if not chunk:
                                break
                            out_f.write(chunk)
                if tmp_dest.stat().st_size <= 1024:
                    raise RuntimeError(
                        f"Downloaded artifact too small ({tmp_dest.stat().st_size} bytes)"
                    )
                tmp_dest.replace(dest)
            except Exception:
                if tmp_dest.exists():
                    try:
                        tmp_dest.unlink()
                    except OSError:
                        pass
                raise
            return str(snap_dir)

        def _download_deepgaze_iie(repo_id: str) -> str:
            import urllib.request

            import torch

            from domain.use_cases.vision_semantic.deepgaze_saliency import (
                ensure_boltons_compat_shim,
            )

            model_dir = writable_hf_model_cache_dir(repo_id, cache_dir=cache_root)
            snap_dir = model_dir / "snapshots" / "main"
            snap_dir.mkdir(parents=True, exist_ok=True)

            cb_url = (
                "https://github.com/matthias-k/DeepGaze/releases/download/"
                "v1.0.0/centerbias_mit1003.npy"
            )
            cb_dest = snap_dir / "centerbias_mit1003.npy"
            if not cb_dest.is_file() or cb_dest.stat().st_size <= 1024:
                cb_tmp = snap_dir / "centerbias_mit1003.npy.tmp"
                req = urllib.request.Request(cb_url, headers={"User-Agent": "VisuoPy/1.0"})
                try:
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        with open(cb_tmp, "wb") as out_f:
                            while True:
                                chunk = resp.read(1024 * 256)
                                if not chunk:
                                    break
                                out_f.write(chunk)
                    cb_tmp.replace(cb_dest)
                except Exception:
                    if cb_tmp.exists():
                        try:
                            cb_tmp.unlink()
                        except OSError:
                            pass
                    raise

            ensure_boltons_compat_shim()
            prev_hub_dir = torch.hub.get_dir()
            try:
                torch.hub.set_dir(str(snap_dir))
                torch.hub.load(
                    "matthias-k/DeepGaze",
                    "DeepGazeIIE",
                    pretrained=True,
                    trust_repo=True,
                )
            finally:
                torch.hub.set_dir(prev_hub_dir)
            return str(snap_dir)

        def _downloader(repo_id: str) -> str:
            spec = get_download_spec_for_model_id(repo_id)
            if spec is not None and spec.get("download_kind") == "deepgaze_iie":
                return _download_deepgaze_iie(repo_id)
            direct = get_direct_url_for_model_id(repo_id)
            if direct is not None:
                direct_url, direct_filename = direct
                return _download_direct_url(repo_id, direct_url, direct_filename)
            try:
                return str(
                    snapshot_download(
                        repo_id=repo_id,
                        cache_dir=str(cache_root),
                        local_files_only=False,
                    )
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

