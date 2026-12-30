"""
Hugging Face / Transformers: offline-first load policy.

1) Try ``local_files_only=True`` (or snapshot ``local_files_only``) so a warm
   cache never triggers network I/O.
2) On cache-miss class of errors, retry once with online access.
3) Distinguish local miss vs other failures in logs.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any, TypeVar

from utils.config_manager import resolve_hf_cache_dir

T = TypeVar("T")

_HF_LOG = logging.getLogger("visuopy.hf")


def _materialized_nosymlink_dir(repo_id: str) -> Path | None:
    """Return Windows no-symlink materialized fallback directory when populated."""
    safe = (repo_id or "").strip().replace("/", "--")
    if not safe:
        return None
    cand = resolve_hf_cache_dir() / "_materialized_nosymlink" / safe
    if not cand.is_dir():
        return None
    try:
        if any(cand.iterdir()):
            return cand
    except OSError:
        return None
    return None

def _sync_hf_hub_offline_flag(enabled: bool) -> None:
    """Keep huggingface_hub's module-level HF_HUB_OFFLINE constant in sync if loaded."""
    constants_mod = sys.modules.get("huggingface_hub.constants")
    if constants_mod is not None and hasattr(constants_mod, "HF_HUB_OFFLINE"):
        setattr(constants_mod, "HF_HUB_OFFLINE", enabled)


def enforce_offline_mode() -> None:
    """
    Inference sırasında HF / transformers'ın ağa çıkmasını tamamen engeller.
    Model zaten cache'deyse hiç HTTP isteği gönderilmez.
    Preload gibi kasıtlı indirme işlemlerinden önce lift_offline_mode() çağırılmalı.
    """
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    _sync_hf_hub_offline_flag(True)
    _HF_LOG.debug("HF offline mode: ON")

def lift_offline_mode() -> None:
    """
    Kasıtlı model indirme (preload) işlemi öncesinde offline kısıtı kaldırır.
    İndirme tamamlandıktan sonra tekrar enforce_offline_mode() çağırılmalı.
    """
    for key in ("TRANSFORMERS_OFFLINE", "HF_HUB_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ.pop(key, None)
    _sync_hf_hub_offline_flag(False)
    _HF_LOG.debug("HF offline mode: LIFTED for download")

def should_retry_hf_online(exc: BaseException) -> bool:
    """
    Return True if the exception typically means "not in local cache" and a
    hub download may fix it. False for auth, rate limit, or invalid repo.
    """
    try:
        from huggingface_hub import errors as hf_errors

        for cls_name in ("LocalEntryNotFoundError", "LocalEntryNotFound"):
            err_cls = getattr(hf_errors, cls_name, None)
            if err_cls is not None and isinstance(exc, err_cls):
                return True
    except ImportError:
        pass
    # Newer hub / transformers may wrap or use OSError
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in (2, 20):
        return True
    msg = (str(exc) or "").lower()
    if (
        "local entry not found" in msg
        or "cannot find the requested files" in msg
        or "cannot find an appropriate cached snapshot folder" in msg
    ):
        return True
    if "no such file" in msg and "snapshot" in msg:
        return True
    return False

def transformers_from_pretrained(
    cls: type[T],
    pretrained_model_name_or_path: str,
    *,
    component_label: str = "",
    **kwargs: Any,
) -> T:
    """
    Call ``cls.from_pretrained`` with local cache first, then one online attempt.
    """
    label = component_label or getattr(cls, "__name__", "from_pretrained")
    nosym_dir = _materialized_nosymlink_dir(pretrained_model_name_or_path)
    if nosym_dir is not None:
        try:
            m = cls.from_pretrained(str(nosym_dir), local_files_only=True, **kwargs)
            _HF_LOG.info(
                "HF transformers nosymlink local load ok: model=%s path=%s component=%s",
                pretrained_model_name_or_path,
                nosym_dir,
                label,
            )
            return m
        except Exception as e:
            _HF_LOG.warning(
                "HF transformers nosymlink load failed for %s (%s); falling back to standard cache",
                pretrained_model_name_or_path,
                e,
            )
    try:
        m = cls.from_pretrained(
            pretrained_model_name_or_path, local_files_only=True, **kwargs
        )
        _HF_LOG.info(
            "HF transformers local load ok: model=%s component=%s",
            pretrained_model_name_or_path,
            label,
        )
        return m
    except Exception as e:
        if not should_retry_hf_online(e):
            _HF_LOG.error(
                "HF transformers local load failed (not a cache miss): model=%s component=%s: %s",
                pretrained_model_name_or_path,
                label,
                e,
            )
            raise
        _HF_LOG.warning(
            "HF transformers cache miss → online: model=%s component=%s reason=%s: %s",
            pretrained_model_name_or_path,
            label,
            type(e).__name__,
            e,
        )
        return cls.from_pretrained(
            pretrained_model_name_or_path, local_files_only=False, **kwargs
        )

def hf_hub_download_offline_first(
    repo_id: str,
    filename: str,
    *,
    component_label: str = "",
    **kwargs: Any,
) -> str:
    from huggingface_hub import hf_hub_download

    label = component_label or filename
    nosym_dir = _materialized_nosymlink_dir(repo_id)
    if nosym_dir is not None:
        local_file = nosym_dir / filename
        if local_file.is_file():
            _HF_LOG.info(
                "HF hf_hub_download nosymlink hit: repo=%s file=%s (%s)",
                repo_id,
                filename,
                label,
            )
            return str(local_file)
    try:
        p = hf_hub_download(
            repo_id=repo_id, filename=filename, local_files_only=True, **kwargs
        )
        _HF_LOG.info(
            "HF hf_hub_download local hit: repo=%s file=%s (%s)",
            repo_id,
            filename,
            label,
        )
        return p
    except Exception as e:
        if not should_retry_hf_online(e):
            _HF_LOG.error(
                "HF hf_hub_download local failed (not cache miss): repo=%s file=%s: %s",
                repo_id,
                filename,
                e,
            )
            raise
        _HF_LOG.warning(
            "HF hf_hub_download cache miss → online: repo=%s file=%s (%s) %s: %s",
            repo_id,
            filename,
            label,
            type(e).__name__,
            e,
        )
        return hf_hub_download(
            repo_id=repo_id, filename=filename, local_files_only=False, **kwargs
        )

def snapshot_download_offline_first(
    repo_id: str,
    *,
    cache_dir: Path | str | None = None,
    component_label: str = "",
    **kwargs: Any,
) -> str:
    """
    Resolve a repo snapshot path: try local cache only, then one full download.
    """
    from huggingface_hub import snapshot_download

    root = cache_dir if cache_dir is not None else resolve_hf_cache_dir()
    root_s = str(root)
    label = component_label or "snapshot"

    try:
        p = snapshot_download(
            repo_id=repo_id,
            local_files_only=True,
            cache_dir=root_s,
            **kwargs,
        )
    except TypeError:
        # Very old hub: no ``local_files_only`` — single online-capable call.
        _HF_LOG.warning(
            "HF snapshot: hub API has no local_files_only; using online snapshot_download %s",
            repo_id,
        )
        return str(snapshot_download(repo_id=repo_id, cache_dir=root_s, **kwargs))
    except Exception as e:
        if not should_retry_hf_online(e):
            _HF_LOG.error(
                "HF snapshot local failed (not cache miss): repo=%s: %s", repo_id, e
            )
            raise
        _HF_LOG.warning(
            "HF snapshot cache miss → online: repo=%s (%s) %s: %s",
            repo_id,
            label,
            type(e).__name__,
            e,
        )
        return str(
            snapshot_download(
                repo_id=repo_id,
                cache_dir=root_s,
                local_files_only=False,
                **kwargs,
            )
        )

    _HF_LOG.info(
        "HF snapshot local hit: repo=%s (%s) path=%s",
        repo_id,
        label,
        p,
    )
    return str(p)
