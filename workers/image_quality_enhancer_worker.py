"""Image Quality Enhancer worker (registry-based multi-model runtime)."""

from __future__ import annotations

import traceback
from pathlib import Path
import time
from typing import Any

from PySide6.QtCore import QObject, Signal

from domain.use_cases.image_quality_enhancer.pipeline_runtime import (
    apply_preclean,
    tiled_enhance,
)
from domain.use_cases.image_quality_enhancer.provider_registry import create_provider
from domain.use_cases.vision_semantic.device_util import torch_runtime_summary
from domain.use_cases.worker_fs import list_supported_image_files

class ImageQualityEnhancerWorker(QObject):
    progress = Signal(int)
    log_message = Signal(str, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, params: dict[str, Any]):
        super().__init__()
        self._params = params
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            self.finished.emit(self._process())
        except Exception:
            self.error.emit(traceback.format_exc())
            self.finished.emit({"ok": False, "processed": 0, "errors": 1, "total": 0})

    def _process(self) -> dict[str, Any]:
        from PIL import Image

        input_dir = Path(str(self._params.get("input_dir", "")).strip())
        input_file_raw = str(self._params.get("input_file", "") or "").strip()
        input_file = Path(input_file_raw) if input_file_raw else None
        output_dir = Path(str(self._params.get("output_dir", "")).strip())
        task = str(self._params.get("task", "super_resolution")).strip().lower()
        operation_mode = str(self._params.get("operation_mode", "copy")).strip().lower()
        model_key = str(self._params.get("model_key", "aura_sr")).strip().lower()
        dry_run = bool(self._params.get("dry_run", False))
        upscale_factor = max(1, int(self._params.get("upscale_factor", 2) or 2))
        denoise_strength = max(0.0, min(1.0, float(self._params.get("denoise_strength", 0.35) or 0.35)))
        deblur_strength = max(0.0, min(1.0, float(self._params.get("deblur_strength", 0.35) or 0.35)))
        preclean_enabled = bool(self._params.get("preclean_enabled", True))
        preclean_strength = max(
            0.0,
            min(1.0, float(self._params.get("preclean_strength", 0.25) or 0.25)),
        )
        tile_enabled = bool(self._params.get("tile_enabled", True))
        tile_size = max(128, int(self._params.get("tile_size", 768) or 768))
        tile_overlap = max(8, int(self._params.get("tile_overlap", 64) or 64))
        is_aura_sr = task == "super_resolution" and model_key == "aura_sr"

        if not input_dir.is_dir():
            raise ValueError(f"Input folder not found: {input_dir}")
        if operation_mode not in {"copy", "move"}:
            raise ValueError(f"Unsupported operation_mode: {operation_mode}")
        if task not in {"super_resolution", "denoise", "deblur"}:
            raise ValueError(f"Unsupported task: {task}")
        provider = create_provider(model_key)
        if task != provider.spec.task:
            raise ValueError(
                f"Model/task mismatch: task={task}, model={model_key}, expected={provider.spec.task}"
            )
        model_id = provider.model_id
        if not provider.is_available():
            msg = (
                f"Model cache missing for {model_id}. "
                "Preload from Settings > HF cache, then retry."
            )
            self.log_message.emit(msg, "warn")
            return {
                "ok": False,
                "processed": 0,
                "errors": 0,
                "total": 0,
                "cache_missing": True,
                "model_key": model_key,
                "model": model_id,
            }

        if input_file is not None:
            if not input_file.is_file():
                raise ValueError(f"Input file not found: {input_file}")
            files = [input_file]
        else:
            files = list_supported_image_files(input_dir)
        total = len(files)
        if total == 0:
            self.log_message.emit("No supported image files found.", "warn")
            return {"ok": True, "processed": 0, "errors": 0, "total": 0, "dry_run": dry_run}

        output_dir.mkdir(parents=True, exist_ok=True)
        processed = 0
        errors = 0
        self.log_message.emit(
            f"IQE started: task={task}, model={model_id}, dry_run={dry_run}",
            "info",
        )
        torch_rt = torch_runtime_summary()
        self.log_message.emit(
            "IQE device policy: "
            f"gpu_if_available_else_cpu -> selected={torch_rt.get('selected_device', torch_rt.get('device', 'cpu'))} "
            f"(torch={torch_rt.get('torch_version', 'unknown')}, "
            f"cuda_available={torch_rt.get('cuda_available', 'false')}, "
            f"cuda_version={torch_rt.get('cuda_version', 'none')}, "
            f"reason={torch_rt.get('reason', 'n/a')})",
            "info",
        )
        for i, src in enumerate(files, start=1):
            if self._cancel:
                self.log_message.emit("IQE cancelled by user.", "warn")
                break
            try:
                dst = output_dir / src.name
                if dry_run:
                    processed += 1
                else:
                    self.log_message.emit(
                        f"IQE processing ({i}/{total}): {src.name}",
                        "info",
                    )
                    self.progress.emit(max(1, int(((i - 1) / total) * 100)))
                    with Image.open(src) as img:
                        out = img.convert("RGB") if img.mode in {"P", "RGBA"} else img.copy()
                        effective_preclean = preclean_enabled
                        if is_aura_sr and preclean_enabled:
                            # AuraSR already contains its own degradation-aware behavior.
                            # Extra pre-cleaning tends to over-smooth details.
                            effective_preclean = False
                            self.log_message.emit(
                                "IQE note: pre-clean auto-disabled for AuraSR (to preserve detail).",
                                "warn",
                            )
                        if effective_preclean:
                            out = apply_preclean(out, strength=preclean_strength)
                        run_params = {
                            "upscale_factor": upscale_factor,
                            "denoise_strength": denoise_strength,
                            "deblur_strength": deblur_strength,
                        }
                        t0 = time.perf_counter()
                        effective_tiling = tile_enabled
                        if is_aura_sr and tile_enabled:
                            # AuraSR internally handles tiled upscale; external tiling may
                            # compound interpolation and degrade quality.
                            effective_tiling = False
                            self.log_message.emit(
                                "IQE note: external tiling auto-disabled for AuraSR (internal tiling active).",
                                "warn",
                            )
                        if effective_tiling:
                            out = tiled_enhance(
                                out,
                                tile_size=tile_size,
                                overlap=tile_overlap,
                                enhancer=lambda p: provider.enhance(p, run_params),
                            )
                        else:
                            out = provider.enhance(out, run_params)
                        if hasattr(provider, "runtime_info"):
                            rt = provider.runtime_info()
                            self.log_message.emit(
                                "IQE runtime: "
                                f"{provider.spec.label} -> {rt.get('backend', 'unknown')} "
                                f"on {rt.get('device', 'unknown')}"
                                + (f" ({rt.get('note')})" if rt.get("note") else ""),
                                "info",
                            )
                        self.log_message.emit(
                            "IQE preprocess: "
                            f"preclean={'on' if effective_preclean else 'off'} "
                            f"(s={preclean_strength:.2f}), "
                            f"tiling={'on' if effective_tiling else 'off'} "
                            f"(tile={tile_size}, overlap={tile_overlap})",
                            "info",
                        )
                        self.log_message.emit(
                            f"IQE timing: {src.name} -> {time.perf_counter() - t0:.2f}s",
                            "info",
                        )
                        out.save(dst)
                    if operation_mode == "move":
                        try:
                            src.unlink()
                        except OSError:
                            pass
                    processed += 1
            except Exception as e:
                errors += 1
                self.log_message.emit(f"IQE error on {src.name}: {e}", "err")
            pct = int(i / total * 100)
            self.progress.emit(pct)

        ok = errors == 0 and not self._cancel
        return {
            "ok": ok,
            "processed": processed,
            "errors": errors,
            "total": total,
            "dry_run": dry_run,
            "task": task,
            "model_key": model_key,
            "model": model_id,
        }
