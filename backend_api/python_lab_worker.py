"""Isolated subprocess worker for Python Lab scripts.

Executed strictly as a child process:
    python -m backend_api.python_lab_worker <spec_json_path>

Emits newline-delimited JSON events to ``event_file`` so the parent FastAPI
JobManager can stream stdout, stderr, progress, images, and tables in real time
while supporting safe process-level cancellation and timeouts.
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any

# Force headless Matplotlib backend before any pyplot import
os.environ["MPLBACKEND"] = "Agg"

import cv2
import numpy as np
import pandas as pd
from PIL import Image

from application.services.editor_job import bgr_to_preview_bytes
from backend_api.batch_runners import _apply_editor_transforms_to_bgr, list_supported_image_files
from domain.smart_studio.studio_engine import (
    inpaint_image_with_mask,
    remove_background_rgba,
    smart_crop_and_fit_canvas,
)
from domain.use_cases.analyzer_metrics import compute_numpy_metrics, itti_koch_saliency_numpy, saliency_row_from_map
from domain.use_cases.editor_io import decode_bgr_from_path, encode_bgr_to_path
from domain.use_cases.resize_ops import transform_and_resize_pil

_MAX_IMAGES = 12
_MAX_IMAGE_EDGE = 960
_MAX_TABLE_ROWS = 500
_MAX_STDOUT_CHARS = 120_000


class _EventEmitter:
    def __init__(self, event_file: Path) -> None:
        self._fp = open(event_file, "a", encoding="utf-8", buffering=1)
        self._stdout_chars = 0
        self._image_count = 0
        self.saved_files: list[str] = []

    def emit(self, event_type: str, data: Any) -> None:
        if event_type in ("stdout", "stderr"):
            txt = str(data)
            if self._stdout_chars >= _MAX_STDOUT_CHARS:
                return
            if self._stdout_chars + len(txt) > _MAX_STDOUT_CHARS:
                txt = txt[: _MAX_STDOUT_CHARS - self._stdout_chars] + "\n...[truncated]...\n"
            self._stdout_chars += len(txt)
            data = txt
        line = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        self._fp.write(line + "\n")
        self._fp.flush()

    def can_emit_image(self) -> bool:
        if self._image_count >= _MAX_IMAGES:
            return False
        self._image_count += 1
        return True

    def close(self) -> None:
        try:
            self._fp.close()
        except Exception:
            pass


class _StreamRedirect:
    def __init__(self, emitter: _EventEmitter, event_type: str) -> None:
        self._emitter = emitter
        self._event_type = event_type
        self._buf = ""

    def write(self, text: str) -> int:
        if not text:
            return 0
        self._buf += text
        if "\n" in self._buf:
            lines = self._buf.split("\n")
            self._buf = lines[-1]
            payload = "\n".join(lines[:-1]) + "\n"
            self._emitter.emit(self._event_type, payload)
        return len(text)

    def flush(self) -> None:
        if self._buf:
            self._emitter.emit(self._event_type, self._buf)
            self._buf = ""


def _to_png_data_url_pil(im: Image.Image, max_edge: int = _MAX_IMAGE_EDGE) -> tuple[str, int, int]:
    w, h = im.size
    longest = max(w, h)
    if longest > max_edge and max_edge > 0:
        scale = max_edge / float(longest)
        im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}", int(im.size[0]), int(im.size[1])


def _coerce_bgr(img: Any) -> np.ndarray:
    if isinstance(img, np.ndarray):
        arr = img
        if arr.ndim == 2:
            return cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
        if arr.ndim == 3 and arr.shape[2] == 4:
            return arr[:, :, :3].copy()
        return arr.copy()
    if isinstance(img, Image.Image):
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    raise TypeError(f"Expected numpy.ndarray (BGR) or PIL.Image, got {type(img).__name__}")


def _coerce_pil(img: Any) -> Image.Image:
    if isinstance(img, Image.Image):
        return img
    if isinstance(img, np.ndarray):
        if img.ndim == 2:
            return Image.fromarray(img, mode="L")
        if img.ndim == 3 and img.shape[2] == 4:
            rgba = cv2.cvtColor(img, cv2.COLOR_BGRA2RGBA)
            return Image.fromarray(rgba, mode="RGBA")
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb, mode="RGB")
    raise TypeError(f"Expected PIL.Image or numpy.ndarray, got {type(img).__name__}")


def _sanitize_json_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (bool, str)):
        return v
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        fv = float(v)
        return None if (math.isnan(fv) or math.isinf(fv)) else round(fv, 6)
    return str(v)


def _df_from_any(data: Any) -> pd.DataFrame:
    if isinstance(data, pd.DataFrame):
        return data
    if isinstance(data, list):
        return pd.DataFrame(data)
    if isinstance(data, dict):
        return pd.DataFrame([data])
    raise TypeError(f"Expected pandas.DataFrame, list[dict], or dict, got {type(data).__name__}")


class SuiteContext:
    """Ergonomic Python API injected into user scripts as ``suite``."""

    def __init__(
        self,
        *,
        emitter: _EventEmitter,
        input_dir: Path | None,
        output_dir: Path,
        files: list[Path],
    ) -> None:
        self._emitter = emitter
        self.input_dir = input_dir
        self.output_dir = output_dir
        self.files = files

    def log(self, message: Any) -> None:
        self._emitter.emit("stdout", f"{message}\n")

    def progress(self, current: float, total: float, message: str = "") -> None:
        frac = 0.0 if total <= 0 else max(0.0, min(1.0, float(current) / float(total)))
        self._emitter.emit("progress", {"progress": frac, "message": str(message or "")})

    def load(self, path: str | Path) -> np.ndarray:
        """Load image as OpenCV BGR ndarray with Unicode & EXIF safety."""
        p = Path(path)
        bgr = decode_bgr_from_path(p)
        if bgr is None:
            raise ValueError(f"Could not decode image: {p}")
        return bgr

    def load_pil(self, path: str | Path) -> Image.Image:
        """Load image as PIL.Image (detached in memory)."""
        p = Path(path)
        with Image.open(p) as im:
            im.load()
            return im.copy()

    def save(self, img: Any, filename: str | Path) -> Path:
        """Save BGR ndarray or PIL.Image inside ``output_dir`` (creates subdirs)."""
        rel = Path(filename)
        dst = rel if rel.is_absolute() else (self.output_dir / rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(img, Image.Image):
            fmt = "PNG" if dst.suffix.lower() not in {".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"} else None
            if fmt:
                img.save(dst, format=fmt)
            else:
                img.save(dst)
        else:
            bgr = _coerce_bgr(img)
            ok = encode_bgr_to_path(bgr, dst)
            if not ok:
                raise OSError(f"Failed to encode image: {dst}")
        dst_str = str(dst)
        self._emitter.saved_files.append(dst_str)
        return dst

    def edit(self, img: Any, **kwargs: Any) -> np.ndarray:
        """Apply Editor optical/spatial transforms (e.g., do_lum=True, lum_val=50)."""
        bgr = _coerce_bgr(img)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
        l_star = lab[:, :, 0] * (100.0 / 255.0)
        return _apply_editor_transforms_to_bgr(
            bgr,
            dict(kwargs),
            mean_amp=None,
            global_l_mean=float(np.mean(l_star)),
            global_l_std=float(np.std(l_star)),
        )

    def resize(
        self,
        img: Any,
        width: int = 512,
        height: int = 512,
        *,
        method: str = "crop",
        ratio: float = 100.0,
        size_mode: str = "pixels",
        rotate_deg: float = 0.0,
    ) -> Image.Image:
        """Resize PIL.Image or BGR ndarray using domain resize_ops."""
        pil_im = _coerce_pil(img)
        out_im, _tw, _th = transform_and_resize_pil(
            pil_im,
            vert_to_hor=False,
            hor_to_vert=False,
            rotate_deg=float(rotate_deg),
            size_mode="ratio" if size_mode == "ratio" else "pixels",
            width=int(width),
            height=int(height),
            ratio=float(ratio),
            resize_method="stretch" if method == "stretch" else "crop",
        )
        return out_im

    def analyze(
        self,
        img: Any,
        metrics: list[str] | None = None,
        *,
        image_ppd: float = 30.0,
        path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Compute deterministic optical/frequency/color/attention metrics."""
        bgr = _coerce_bgr(img)
        h, w = bgr.shape[:2]
        _aliases = {
            "luminance": "mean_luminance",
            "blur_metric": "laplacian_var",
            "blur": "laplacian_var",
            "color_means": "rgb_means",
            "saliency": "saliency_itti",
        }
        raw_metrics = (
            metrics
            if metrics is not None
            else [
                "mean_luminance",
                "rms_contrast",
                "sf_slope",
                "laplacian_var",
                "entropy",
                "edge_density",
                "rgb_means",
            ]
        )
        selected = {_aliases.get(str(m), str(m)) for m in raw_metrics}
        numpy_selected = selected - {"saliency_itti"}
        row: dict[str, Any] = {}
        if numpy_selected:
            src_ref = Path(path) if path is not None else Path("<memory.png>")
            row.update(compute_numpy_metrics(numpy_selected, src_ref, bgr))
        if "saliency_itti" in selected:
            smap = itti_koch_saliency_numpy(bgr, image_ppd=float(image_ppd))
            row.update(saliency_row_from_map(smap, h, w))
        return {k: _sanitize_json_val(v) for k, v in row.items()}

    def inpaint(
        self,
        img: Any,
        mask: Any,
        *,
        mode: str = "opencv_telea",
        radius: int = 5,
    ) -> Image.Image:
        """Inpaint masked region via built-in OpenCV Telea/NS or cached LaMa AI."""
        return inpaint_image_with_mask(
            _coerce_pil(img),
            mask,
            mode=mode,
            radius=int(radius),
        )

    def canvas_fit(self, img: Any, **kwargs: Any) -> Image.Image:
        """Auto-crop transparent margins and place subject onto calibrated canvas."""
        return smart_crop_and_fit_canvas(_coerce_pil(img), **kwargs)

    def remove_bg(
        self,
        img: Any,
        *,
        model_key: str = "birefnet_general",
        alpha_erode_px: int = 0,
        alpha_feather_px: int = 0,
    ) -> Image.Image:
        """Remove background using a locally cached Smart Studio AI model."""
        return remove_background_rgba(
            _coerce_pil(img),
            model_key=model_key,
            alpha_erode_px=alpha_erode_px,
            alpha_feather_px=alpha_feather_px,
        )

    def show(self, obj: Any, title: str = "") -> None:
        """Emit an image, ndarray, or Matplotlib Figure/Axes to the UI gallery."""
        if not self._emitter.can_emit_image():
            self.log(f"[warn] Maximum preview image limit ({_MAX_IMAGES}) reached; skipping '{title}'.")
            return
        # Matplotlib Figure or Axes
        if hasattr(obj, "savefig"):
            buf = io.BytesIO()
            obj.savefig(buf, format="png", dpi=130, bbox_inches="tight")
            buf.seek(0)
            with Image.open(buf) as im:
                url, w, h = _to_png_data_url_pil(im.convert("RGBA"))
            self._emitter.emit("image", {"title": str(title), "data_url": url, "width": w, "height": h})
            return
        if hasattr(obj, "get_figure"):
            fig = obj.get_figure()
            if fig is not None and hasattr(fig, "savefig"):
                self.show(fig, title=title)
                return
        if isinstance(obj, np.ndarray):
            bgr = _coerce_bgr(obj)
            raw = bgr_to_preview_bytes(bgr, ".png")
            with Image.open(io.BytesIO(raw)) as im:
                url, w, h = _to_png_data_url_pil(im.convert("RGBA"))
        else:
            url, w, h = _to_png_data_url_pil(_coerce_pil(obj).convert("RGBA"))
        self._emitter.emit("image", {"title": str(title), "data_url": url, "width": w, "height": h})

    def show_table(self, data: Any, title: str = "") -> None:
        """Emit a pandas DataFrame or list of dicts to the UI Table tab."""
        df = _df_from_any(data)
        cols = [str(c) for c in df.columns]
        total_rows = int(len(df))
        head = df.head(_MAX_TABLE_ROWS)
        rows = [[_sanitize_json_val(v) for v in row] for row in head.itertuples(index=False, name=None)]
        self._emitter.emit(
            "table",
            {"title": str(title), "columns": cols, "rows": rows, "total_rows": total_rows},
        )

    def save_table(self, data: Any, filename: str | Path = "results.csv") -> Path:
        """Save DataFrame/list[dict] to CSV or XLSX inside ``output_dir`` and display it."""
        df = _df_from_any(data)
        rel = Path(filename)
        dst = rel if rel.is_absolute() else (self.output_dir / rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.suffix.lower() in {".xlsx", ".xls"}:
            df.to_excel(dst, index=False)
        else:
            df.to_csv(dst, index=False, encoding="utf-8-sig")
        self._emitter.saved_files.append(str(dst))
        self.show_table(df, title=dst.name)
        return dst


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python -m backend_api.python_lab_worker <spec_json_path>", file=sys.stderr)
        return 2

    spec_path = Path(sys.argv[1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    event_file = Path(spec["event_file"])
    emitter = _EventEmitter(event_file)

    raw_in_dir = str(spec.get("input_dir") or "").strip()
    raw_single = str(spec.get("single_file") or "").strip()
    raw_out_dir = str(spec.get("output_dir") or "").strip()
    code = str(spec.get("code") or "")
    user_params = spec.get("params") if isinstance(spec.get("params"), dict) else {}

    input_dir = Path(raw_in_dir) if raw_in_dir else None
    output_dir = Path(raw_out_dir) if raw_out_dir else (Path.cwd() / "python_lab_output")
    output_dir.mkdir(parents=True, exist_ok=True)

    files: list[Path] = []
    current_file: Path | None = None
    if raw_single:
        sf = Path(raw_single)
        if sf.is_file():
            files = [sf]
            current_file = sf
    elif input_dir is not None and input_dir.is_dir():
        files = list_supported_image_files(input_dir)
        if files:
            current_file = files[0]

    suite = SuiteContext(
        emitter=emitter,
        input_dir=input_dir,
        output_dir=output_dir,
        files=files,
    )

    try:
        import matplotlib.pyplot as plt
    except Exception:
        plt = None  # type: ignore[assignment]

    env_globals: dict[str, Any] = {
        "__name__": "__main__",
        "suite": suite,
        "input_dir": input_dir,
        "output_dir": output_dir,
        "files": files,
        "current_file": current_file,
        "params": user_params,
        "Path": Path,
        "math": math,
        "json": json,
        "np": np,
        "cv2": cv2,
        "Image": Image,
        "pd": pd,
        "plt": plt,
    }

    old_out, old_err = sys.stdout, sys.stderr
    out_redir = _StreamRedirect(emitter, "stdout")
    err_redir = _StreamRedirect(emitter, "stderr")
    exit_code = 0

    try:
        sys.stdout = out_redir  # type: ignore[assignment]
        sys.stderr = err_redir  # type: ignore[assignment]
        compiled = compile(code, "<python_lab>", "exec")
        exec(compiled, env_globals)  # noqa: S102
    except BaseException:
        exit_code = 1
        err_redir.write(traceback.format_exc())
    finally:
        out_redir.flush()
        err_redir.flush()
        sys.stdout = old_out
        sys.stderr = old_err
        emitter.emit("summary", {"exit_code": exit_code, "saved_files": emitter.saved_files})
        emitter.close()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
