"""
Editor pipeline IO boundary (UI-agnostic — zero Qt dependencies).

Keeps filesystem decode/encode and preview byte serialization behind a small
application-facing API so any frontend (PySide6, FastAPI/Tauri, Electron,
Flutter) can consume previews directly.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from domain.use_cases.editor_io import decode_bgr_from_path, encode_bgr_to_path


def bgr_to_rgb_bytes(bgr: np.ndarray) -> tuple[bytes, int, int, int]:
    """
    Convert BGR ``uint8`` (H, W, 3) to contiguous RGB bytes.

    Returns ``(rgb_bytes, width, height, bytes_per_line)``.
    """
    rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    h, w, ch = rgb.shape
    bytes_per_line = ch * w
    return rgb.tobytes(), w, h, bytes_per_line


def bgr_to_preview_bytes(bgr: np.ndarray, ext: str = ".png") -> bytes:
    """Encode BGR image to PNG/WebP/JPEG bytes suitable for HTTP/IPC sidecar transport."""
    suffix = ext if ext.startswith(".") else f".{ext}"
    ok, buf = cv2.imencode(suffix, bgr)
    if not ok:
        raise ValueError(f"Failed to encode preview image as {suffix}")
    return buf.tobytes()


class EditorImageBridge:
    """UI-agnostic load/save/preview helpers for editor pipelines."""

    @staticmethod
    def load_bgr(path: Path) -> np.ndarray | None:
        return decode_bgr_from_path(path)

    @staticmethod
    def save_bgr(bgr: np.ndarray, out_path: Path) -> bool:
        return encode_bgr_to_path(bgr, out_path)

    @staticmethod
    def to_rgb_bytes(bgr: np.ndarray) -> tuple[bytes, int, int, int]:
        """Same as :func:`bgr_to_rgb_bytes`."""
        return bgr_to_rgb_bytes(bgr)

    @staticmethod
    def to_preview_bytes(bgr: np.ndarray, ext: str = ".png") -> bytes:
        """Same as :func:`bgr_to_preview_bytes`."""
        return bgr_to_preview_bytes(bgr, ext=ext)
