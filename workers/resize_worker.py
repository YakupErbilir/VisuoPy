"""
Resize worker: PIL pipeline delegated to `domain.use_cases.resize_ops`.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Signal

from utils.translations import tr
from domain.use_cases.resize_ops import (
    clean_resize_format,
    extension_for_output_format,
    should_convert_to_rgb_for_jpeg,
    transform_and_resize_pil,
)

from .file_mode import FileMode

class ResizeWorker(QObject):
    log = Signal(str, str)
    progress = Signal(int, int)
    finished = Signal(int, int)
    error = Signal(str)

    def __init__(self, params: dict):
        super().__init__()
        self._p = params
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self._process()
        except Exception:
            # Always emit finished on fatal errors so UI/thread lifecycle
            # does not remain stuck in "running" state.
            self.error.emit(traceback.format_exc())
            self.finished.emit(0, 1)

    def _process(self):
        p = self._p
        input_path = p["input_path"]
        output_dir = p["output_dir"]
        mode = p["mode"]
        size_mode = p["size_mode"]
        width = p["width"]
        height = p["height"]
        ratio = p["ratio"]
        vert_to_hor = p["vert_to_hor"]
        hor_to_vert = p["hor_to_vert"]
        rotate_deg = p["rotate_deg"]
        resize_method = p["resize_method"]
        fmt = p["format"]
        quality = p["quality"]

        os.makedirs(output_dir, exist_ok=True)

        supported = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
        if mode == FileMode.SINGLE:
            src = Path(input_path)
            files = [src.name] if src.suffix.lower() in supported else []
            base_dir = str(src.parent)
        else:
            base_dir = input_path
            files = [
                f
                for f in os.listdir(base_dir)
                if f.lower().endswith(supported)
            ]

        total = len(files)
        success = 0
        fail = 0
        self.log.emit(f"{total} dosya işlenecek", "info")
        self.progress.emit(0, total)

        fmt_clean = clean_resize_format(fmt)

        for idx, filename in enumerate(files, 1):
            if self._cancel:
                self.log.emit(tr("log_cancelled"), "warn")
                break
            img_path = os.path.join(base_dir, filename)
            try:
                with Image.open(img_path) as img:
                    if should_convert_to_rgb_for_jpeg(img.mode, fmt_clean):
                        img = img.convert("RGB")

                    img_out, target_w, target_h = transform_and_resize_pil(
                        img,
                        vert_to_hor=vert_to_hor,
                        hor_to_vert=hor_to_vert,
                        rotate_deg=rotate_deg,
                        size_mode=size_mode,
                        width=width,
                        height=height,
                        ratio=ratio,
                        resize_method=resize_method,
                    )

                    stem = Path(filename).stem
                    out_name = stem + extension_for_output_format(fmt_clean)
                    out_path = os.path.join(output_dir, out_name)
                    save_kw = {"quality": quality} if fmt_clean in ("JPEG", "WEBP") else {}
                    img_out.save(out_path, format=fmt_clean, **save_kw)
                    self.log.emit(
                        tr("resizer_success").format(
                            filename=filename,
                            out_name=out_name,
                            w=target_w,
                            h=target_h,
                        ),
                        "ok",
                    )
                    success += 1

            except Exception as e:
                self.log.emit(
                    tr("resizer_error").format(filename=filename, error=e), "err"
                )
                fail += 1

            self.progress.emit(idx, total)

        self.finished.emit(success, fail)
