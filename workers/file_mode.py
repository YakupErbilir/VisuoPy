"""Shared single-file vs batch folder mode for workers (Qt-free enum)."""

from __future__ import annotations

from enum import Enum, auto
from typing import Any

class FileMode(Enum):
    BATCH = auto()
    SINGLE = auto()

def file_mode_to_json(mode: FileMode) -> str:
    """JSON-safe value for presets, profile ``presets``, and scenario step ``params``."""
    return "batch" if mode == FileMode.BATCH else "single"

def parse_file_mode(value: Any, *, default: FileMode = FileMode.BATCH) -> FileMode:
    """Restore ``FileMode`` from saved JSON (``\"batch\"`` / ``\"single\"``), UI ints (0/1), or enum."""
    if value is None:
        return default
    if isinstance(value, FileMode):
        return value
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return FileMode.BATCH if value == 0 else FileMode.SINGLE
    if isinstance(value, str):
        s = value.strip().lower()
        if s.isdigit():
            return parse_file_mode(int(s), default=default)
        if s in ("batch", "folder", "multi"):
            return FileMode.BATCH
        if s in ("single", "file", "one"):
            return FileMode.SINGLE
    return default
