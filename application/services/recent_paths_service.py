"""
Son kullanılan klasör yolları — yalnızca settings okuma/yazma; iş mantığı yok.
"""
from __future__ import annotations

import os
from typing import Callable

from .settings_service import get_settings, save_settings
from .profile_service import get_active_user, get_profile_defaults

MAX_RECENT = 12

def get_recent_folders() -> list[str]:
    raw = get_settings().get("recent_folders")
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for x in raw:
        if isinstance(x, str):
            p = x.strip()
            if p and os.path.isdir(p) and p not in out:
                out.append(os.path.normpath(p))
        if len(out) >= MAX_RECENT:
            break
    return out

def _context_key(profile_key: str | None = None, tool_key: str | None = None) -> str:
    pk = (profile_key or get_active_user() or "default").strip().lower()
    tk = (tool_key or "global").strip().lower()
    return f"{pk}::{tk}"

def get_recent_folders_for_context(profile_key: str | None = None, tool_key: str | None = None) -> list[str]:
    s = dict(get_settings())
    by_ctx = s.get("recent_folders_by_context")
    key = _context_key(profile_key, tool_key)
    out: list[str] = []
    if isinstance(by_ctx, dict):
        raw = by_ctx.get(key, [])
        if isinstance(raw, list):
            for x in raw:
                if isinstance(x, str) and os.path.isdir(x):
                    p = os.path.normpath(x)
                    if p not in out:
                        out.append(p)
                if len(out) >= MAX_RECENT:
                    break
    # Profile varsayılanlarını başa yakın taşı
    defaults = get_profile_defaults(profile_key or get_active_user())
    for p in (
        defaults.get("default_input_folder", ""),
        defaults.get("default_output_folder", ""),
    ):
        if isinstance(p, str) and p and os.path.isdir(p):
            q = os.path.normpath(p)
            if q in out:
                out.remove(q)
            out.insert(0, q)
    for p in get_recent_folders():
        if p not in out:
            out.append(p)
        if len(out) >= MAX_RECENT:
            break
    return out[:MAX_RECENT]

def remember_folder(path: str | None) -> None:
    """Geçerli bir dizin yolunu listenin başına alır (dedup)."""
    if not path or not isinstance(path, str):
        return
    p = os.path.normpath(path.strip())
    if not p or not os.path.isdir(p):
        return
    s = dict(get_settings())
    raw = s.get("recent_folders")
    prev: list[str] = []
    if isinstance(raw, list):
        for x in raw:
            if isinstance(x, str):
                q = os.path.normpath(x.strip())
                if q and q != p and os.path.isdir(q):
                    prev.append(q)
    merged = [p] + prev[: MAX_RECENT - 1]
    s["recent_folders"] = merged[:MAX_RECENT]
    save_settings(s)

def remember_folder_context(path: str | None, profile_key: str | None = None, tool_key: str | None = None) -> None:
    if not path or not isinstance(path, str):
        return
    p = os.path.normpath(path.strip())
    if not p or not os.path.isdir(p):
        return
    s = dict(get_settings())
    by_ctx = s.get("recent_folders_by_context")
    if not isinstance(by_ctx, dict):
        by_ctx = {}
    key = _context_key(profile_key, tool_key)
    prev = by_ctx.get(key, [])
    cleaned: list[str] = []
    if isinstance(prev, list):
        for x in prev:
            if isinstance(x, str):
                q = os.path.normpath(x.strip())
                if q and q != p and os.path.isdir(q):
                    cleaned.append(q)
    by_ctx[key] = [p] + cleaned[: MAX_RECENT - 1]
    s["recent_folders_by_context"] = by_ctx
    save_settings(s)
    remember_folder(p)

def remember_workflow_folders(input_dir: str, output_dir: str) -> None:
    """Senaryo çalıştırma gibi akışlarda girdi ve çıktı yollarını kaydet."""
    remember_folder(input_dir)
    remember_folder(output_dir)
