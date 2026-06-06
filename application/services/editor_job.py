"""
Editor pipeline IO boundary (invoked from EditorWorker thread).

Keeps filesystem decode/encode behind a small application-facing API so workers
depend on domain IO helpers rather than scattering cv2.imdecode/imencode calls.

Preview BGR→QImage lives here (Qt types must not leak into `domain/`).
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PySide6.QtGui import QImage

from domain.use_cases.editor_io import decode_bgr_from_path, encode_bgr_to_path

def bgr_to_preview_qimage(bgr: np.ndarray) -> QImage:
    """
    Convert BGR ``uint8`` (H, W, 3) to ``Format_RGB888`` ``QImage``.

    Uses ``QImage.copy()`` so the buffer is owned by Qt (safe across thread handoff).
    """
    rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    h, w, ch = rgb.shape
    bytes_per_line = ch * w
    return QImage(
        rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888
    ).copy()

class EditorImageBridge:
    """Load/save helpers for the editor preview and batch pipelines."""

    @staticmethod
    def load_bgr(path: Path) -> np.ndarray | None:
        return decode_bgr_from_path(path)

    @staticmethod
    def save_bgr(bgr: np.ndarray, out_path: Path) -> bool:
        return encode_bgr_to_path(bgr, out_path)

    @staticmethod
    def to_preview_qimage(bgr: np.ndarray) -> QImage:
        """Same as :func:`bgr_to_preview_qimage`."""
        return bgr_to_preview_qimage(bgr)
