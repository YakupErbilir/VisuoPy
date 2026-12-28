"""
PIL-based resize pipeline for ResizeWorker (orientation → target size → fit or stretch).

No Qt / filesystem; caller handles open/save and logging.
"""

from __future__ import annotations

from PIL import Image, ImageOps

_FORMAT_TO_EXT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "BMP": ".bmp",
    "TIFF": ".tiff",
    "WEBP": ".webp",
}

def clean_resize_format(fmt: str | None) -> str:
    """Normalize UI format string to PIL `format=` name (e.g. JPEG, TIFF)."""
    if not fmt:
        return "JPEG"
    s = fmt.strip().upper().lstrip(".")
    if s == "JPG":
        return "JPEG"
    if s == "TIF":
        return "TIFF"
    return s

def extension_for_output_format(fmt_clean: str) -> str:
    """File extension for saved image when using `fmt_clean` as PIL format."""
    return _FORMAT_TO_EXT.get(fmt_clean, ".jpg")

def transform_and_resize_pil(
    img: Image.Image,
    *,
    vert_to_hor: bool,
    hor_to_vert: bool,
    rotate_deg: float,
    size_mode: str,
    width: int,
    height: int,
    ratio: float,
    resize_method: str,
) -> tuple[Image.Image, int, int]:
    """
    Apply auto-orient rotations, optional user rotation, then resize or crop-to-fit.

    Returns ``(output_image, target_w, target_h)`` matching existing ResizeWorker behavior.
    """
    iw, ih = img.size

    if vert_to_hor and ih > iw:
        img = img.rotate(90, expand=True)
        iw, ih = img.size
    if hor_to_vert and iw > ih:
        img = img.rotate(270, expand=True)
        iw, ih = img.size
    if rotate_deg and rotate_deg != 0:
        img = img.rotate(rotate_deg, expand=True)
        iw, ih = img.size

    if size_mode == "ratio":
        target_w = max(1, int(round(iw * ratio / 100.0)))
        target_h = max(1, int(round(ih * ratio / 100.0)))
    else:
        target_w = max(1, int(width))
        target_h = max(1, int(height))

    resample = Image.Resampling.LANCZOS
    if resize_method == "crop":
        img_out = ImageOps.fit(img, (target_w, target_h), resample)
    else:
        img_out = img.resize((target_w, target_h), resample)

    return img_out, target_w, target_h

def should_convert_to_rgb_for_jpeg(img_mode: str, fmt_clean: str) -> bool:
    """JPEG output cannot represent alpha/palette modes; match worker pre-save convert."""
    return fmt_clean == "JPEG" and img_mode in ("RGBA", "P", "LA")


def ensure_saveable_mode(img: Image.Image, fmt_clean: str) -> Image.Image:
    """Convert image to a mode the target format can save, flattening alpha onto white for opaque formats."""
    mode = img.mode
    has_transparency = mode in ("RGBA", "LA", "PA") or (
        mode == "P" and "transparency" in img.info
    )
    if fmt_clean in ("JPEG", "BMP"):
        if has_transparency:
            rgba = img.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.split()[3])
            return flat
        if mode in ("P", "CMYK", "YCbCr"):
            return img.convert("RGB")
    elif fmt_clean == "PNG":
        if mode in ("CMYK", "YCbCr"):
            return img.convert("RGB")
    elif fmt_clean == "WEBP":
        if mode in ("P", "CMYK", "YCbCr"):
            return img.convert("RGB")
    return img
