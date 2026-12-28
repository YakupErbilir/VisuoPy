"""Runtime helpers for IQE pre-clean and tiled inference."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

def apply_preclean(pil_img: Image.Image, *, strength: float) -> Image.Image:
    """Light JPEG/artifact cleanup before model inference."""
    s = max(0.0, min(1.0, float(strength)))
    if s <= 0.0:
        return pil_img.copy()
    # Median removes block/noise spikes; a tiny blur softens JPEG blocks.
    out = pil_img.filter(ImageFilter.MedianFilter(size=3))
    blur_r = 0.15 + (s * 0.85)
    out = out.filter(ImageFilter.GaussianBlur(radius=blur_r))
    return out

def _edge_ramp(length: int, feather: int) -> np.ndarray:
    if feather <= 0:
        return np.ones((length,), dtype=np.float32)
    f = min(feather, max(1, length // 2))
    ramp = np.ones((length,), dtype=np.float32)
    if f > 0:
        up = np.linspace(1.0 / (f + 1), 1.0, f, dtype=np.float32)
        ramp[:f] = np.minimum(ramp[:f], up)
        ramp[-f:] = np.minimum(ramp[-f:], up[::-1])
    return ramp

def _tile_weight(
    out_h: int,
    out_w: int,
    *,
    feather: int,
    at_left: bool,
    at_top: bool,
    at_right: bool,
    at_bottom: bool,
) -> np.ndarray:
    wx = _edge_ramp(out_w, feather)
    wy = _edge_ramp(out_h, feather)
    if at_left:
        wx[:feather] = 1.0
    if at_right:
        wx[-feather:] = 1.0
    if at_top:
        wy[:feather] = 1.0
    if at_bottom:
        wy[-feather:] = 1.0
    return np.outer(wy, wx).astype(np.float32)

def _tile_starts(dim: int, tile: int, stride: int) -> list[int]:
    if dim <= tile:
        return [0]
    starts = list(range(0, dim - tile, stride))
    last = dim - tile
    if not starts or starts[-1] != last:
        starts.append(last)
    return starts


def tiled_enhance(
    pil_img: Image.Image,
    *,
    tile_size: int,
    overlap: int,
    enhancer: Callable[[Image.Image], Image.Image],
) -> Image.Image:
    """Tile with overlap + feather blend to avoid grid seams."""
    w, h = pil_img.size
    t = max(128, int(tile_size))
    ov = max(8, min(int(overlap), t - 16))
    if w <= t and h <= t:
        return enhancer(pil_img)

    stride = max(16, t - ov)
    xs = _tile_starts(w, t, stride)
    ys = _tile_starts(h, t, stride)

    # Probe scale from first tile.
    x0, y0 = xs[0], ys[0]
    c0 = pil_img.crop((x0, y0, min(w, x0 + t), min(h, y0 + t)))
    o0 = enhancer(c0)
    sx = max(1, int(round(o0.size[0] / float(max(1, c0.size[0])))))
    sy = max(1, int(round(o0.size[1] / float(max(1, c0.size[1])))))
    ow, oh = w * sx, h * sy

    acc = np.zeros((oh, ow, 3), dtype=np.float32)
    wsum = np.zeros((oh, ow), dtype=np.float32)
    feather = max(2, int((ov * sx) * 0.5))

    for yy in ys:
        for xx in xs:
            x1, y1 = min(w, xx + t), min(h, yy + t)
            if xx == x0 and yy == y0:
                out = o0
            else:
                crop = pil_img.crop((xx, yy, x1, y1))
                out = enhancer(crop)
            arr = np.asarray(out.convert("RGB"), dtype=np.float32)
            h2, w2 = arr.shape[:2]
            ox0, oy0 = xx * sx, yy * sy
            ox1, oy1 = min(ow, ox0 + w2), min(oh, oy0 + h2)
            arr = arr[: oy1 - oy0, : ox1 - ox0, :]
            mask = _tile_weight(
                oy1 - oy0,
                ox1 - ox0,
                feather=feather,
                at_left=xx == 0,
                at_top=yy == 0,
                at_right=x1 >= w,
                at_bottom=y1 >= h,
            )
            acc[oy0:oy1, ox0:ox1, :] += arr * mask[..., None]
            wsum[oy0:oy1, ox0:ox1] += mask

    wsum = np.maximum(wsum, 1e-6)
    out_arr = np.rint(acc / wsum[..., None]).clip(0.0, 255.0).astype(np.uint8)
    return Image.fromarray(out_arr, mode="RGB")

