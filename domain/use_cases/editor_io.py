from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np

_logger = logging.getLogger(__name__)

_ALLOWED_SAVE = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"})

def decode_bgr_from_path(
    path: Path, *, apply_exif_orientation: bool = False
) -> np.ndarray | None:
    """
    Load image from disk as BGR uint8, or None on failure.

    ``apply_exif_orientation=True`` applies EXIF orientation (typical phone JPEGs)
    before decoding to an array — **Analyzer** uses this so classification matches
    how users see the image. OpenCV ``imdecode`` alone ignores EXIF. Editor and
    other callers keep the default ``False`` for legacy pixel-identical behavior.
    """
    if apply_exif_orientation:
        try:
            from PIL import Image, ImageOps

            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im)
                if im.mode != "RGB":
                    im = im.convert("RGB")
                rgb = np.asarray(im)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception as e:
            _logger.debug("PIL decode fallback failed for %s: %s", path, e)
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    return cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)

_LOSSY_EXTS = frozenset({".jpg", ".jpeg"})

def encode_sf_lossless_to_path(bgr: np.ndarray, out_path: Path) -> bool:
    """
    Save BGR image in lossless PNG format (SF batch output).

    Lossy formats (.jpg/.jpeg) are silently replaced with .png to preserve
    precise high-frequency data.  Other lossless extensions (.tiff, .bmp,
    .webp) are kept as-is.

    Returns True on success, False on failure.
    """
    suffix = out_path.suffix.lower()
    if suffix in _LOSSY_EXTS:
        out_path = out_path.with_suffix(".png")
        suffix = ".png"
    retval, buf = cv2.imencode(suffix if suffix in _ALLOWED_SAVE else ".png", bgr)
    if not retval:
        return False
    try:
        buf.tofile(str(out_path))
        return True
    except OSError:
        return False

def encode_bgr_to_path(bgr: np.ndarray, out_path: Path) -> bool:
    """
    Encode BGR array to disk using extension hint (matches legacy editor batch behavior).
    Unsupported suffix falls back to PNG encoding while keeping the requested path.
    """
    ext_choice = out_path.suffix.lower()
    if ext_choice not in _ALLOWED_SAVE:
        ext_choice = ".png"
    retval, buf = cv2.imencode(ext_choice, bgr)
    if not retval:
        return False
    try:
        buf.tofile(str(out_path))
        
        return True
    except OSError:
        return False
