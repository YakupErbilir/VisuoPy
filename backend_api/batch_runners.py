"""Qt-free batch worker runners wrapping VisuoPy pure domain use cases."""

from __future__ import annotations

import base64
import hashlib
import io
import math
import os
import shutil
import string
import subprocess
import sys
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from application.services.editor_job import bgr_to_preview_bytes
from backend_api.job_manager import JobManager
from domain.morph.alpha_blender import get_alpha
from domain.morph.delaunay_triangulator import (
    calculate_delaunay_triangles,
    get_mean_landmarks,
)
from domain.morph.metadata_writer import write_metadata
from domain.morph.morph_engine import MorphEngine, imread_unicode, imwrite_unicode
from domain.smart_studio.studio_engine import (
    apply_alpha_matte_rgba,
    apply_studio_depth_blur,
    compute_raw_bg_alpha,
    compute_studio_depth_map,
    inpaint_image_with_mask,
    run_studio_pipeline_on_image,
    smart_crop_and_fit_canvas,
)
from domain.use_cases.ai_classification_ai import choose_best_label, parse_ai_labels
from domain.use_cases.ai_classification_excel import (
    load_excel_label_map,
    resolve_label_from_excel_map,
)
from domain.use_cases.ai_classification_rules import (
    classify_by_rules,
    parse_rule_lines,
    sanitize_folder_name,
    unique_destination_path,
)
from domain.use_cases.analysis_csv_export import (
    write_scenario_analysis_csv,
    write_scenario_analysis_xlsx,
)
from domain.use_cases.analysis_model_loader import load_analysis_inference_state
from domain.use_cases.analyzer_metrics import (
    compute_numpy_metrics,
    itti_koch_saliency_numpy,
    rtdetr_detections_row,
    saliency_row_from_map,
)
from domain.use_cases.analyzer_vision_semantic import (
    merge_vision_semantic_columns_into_row,
)
from domain.use_cases.editor_batch_pass1 import (
    EditorBatchPass1Acc,
    editor_batch_pass1_add_image,
    editor_batch_pass1_finalize,
    editor_batch_pass1_needs,
)
from domain.use_cases.editor_batch_pass2 import apply_batch_pass2_spatial_lab
from domain.use_cases.editor_io import (
    decode_bgr_from_path,
    encode_bgr_to_path,
    encode_sf_lossless_to_path,
)
from domain.use_cases.editor_pipeline_dispatch import apply_editor_pipeline_step
from domain.use_cases.editor_pipeline_lab import apply_pipeline_sf
from domain.use_cases.editor_postprocess import (
    apply_chromatic_if_enabled,
    apply_lms_opponent_if_enabled,
    apply_science_stack,
    apply_simultaneous_if_enabled,
)
from domain.use_cases.hash_logic import (
    compute_md5_sha256_hex,
    exact_duplicate_match,
    find_phash_near_duplicate,
    phash_similarity_percent,
    register_unique_hashes,
)
from domain.use_cases.image_quality_enhancer.pipeline_runtime import (
    apply_preclean,
    tiled_enhance,
)
from domain.use_cases.image_quality_enhancer.provider_registry import create_provider
from domain.use_cases.model_catalog import get_model_entry
from domain.use_cases.renamer_engine import (
    compute_rename_pairs,
    prepare_renamer_rule_states,
)
from domain.use_cases.resize_ops import (
    clean_resize_format,
    ensure_saveable_mode,
    extension_for_output_format,
    transform_and_resize_pil,
)
from domain.use_cases.scenario_validation import validate_scenario_steps
from domain.use_cases.worker_fs import (
    SUPPORTED_IMAGE_EXTENSIONS,
    list_supported_image_files,
)
from utils.config_manager import (
    check_onnx_classifier_hq,
    check_onnx_model,
    get_models_dir,
)

ANALYZER_AI_METRICS: frozenset[str] = frozenset(
    {
        "scene_siglip",
        "object_detection",
        "emotion_emotic",
        "emotion_perceptclip",
        "caption_blip",
        "caption_florence2",
        "ocr_florence2",
        "spatial_florence2",
        "spatial_grounding_dino",
        "depth_anything_v2",
        "similarity_dinov2",
        "saliency_deepgaze",
        "memorability_perceptclip",
    }
)

ANALYZER_DETERMINISTIC_METRICS: frozenset[str] = frozenset(
    {
        "mean_luminance",
        "rms_contrast",
        "sf_slope",
        "laplacian_var",
        "hue_sat",
        "color_harmony",
        "fft_spectrum",
        "entropy",
        "edge_density",
        "symmetry",
        "color_means",
        "color_variance",
        "noise_estimate",
        "brightness_uniformity",
        "saliency",
        "aspect_ratio",
        "exif",
        "quality_score",
        "dominant_colors",
        "chroma_dist",
        "psnr",
        "texture_analysis",
        "gradient_magnitude",
        "face_count",
    }
)

_RENAMER_REGEX_SEP = "\x00"


# ── Filesystem Inspection ─────────────────────────────────────────────────────


def _json_clean_row_value(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, np.floating):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, dict):
        return {str(k): _json_clean_row_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_clean_row_value(v) for v in obj]
    return str(obj)


def _resolve_input_files(
    params: dict[str, Any],
    *,
    allowed_exts: set[str] | None = None,
) -> list[Path]:
    single = str(params.get("single_file") or "").strip()
    if single:
        p = Path(single)
        if not p.is_file():
            return []
        if allowed_exts is not None and p.suffix.lower() not in allowed_exts:
            return []
        return [p]
    raw_dir = str(params.get("input_dir") or "").strip()
    if not raw_dir:
        return []
    in_dir = Path(raw_dir)
    if not in_dir.is_dir():
        return []
    if allowed_exts is not None:
        return [
            f
            for f in sorted(in_dir.iterdir())
            if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in allowed_exts
        ]
    return list_supported_image_files(in_dir)


def open_path_in_explorer(path_str: str) -> dict[str, Any]:
    raw = (path_str or "").strip()
    if not raw:
        raise ValueError("Path is required")
    p = Path(raw)
    if not p.exists():
        raise FileNotFoundError(f"Path does not exist: {raw}")
    target = p if p.is_dir() else p.parent
    if os.name == "nt":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])
    return {"ok": True, "opened": str(target)}


def inspect_directory(path_str: str) -> dict[str, Any]:
    raw = (path_str or "").strip()
    if not raw:
        return {
            "path": "",
            "exists": False,
            "is_dir": False,
            "is_file": False,
            "image_count": 0,
            "sample_files": [],
        }
    p = Path(raw)
    if not p.exists():
        return {
            "path": str(p),
            "exists": False,
            "is_dir": False,
            "is_file": False,
            "image_count": 0,
            "sample_files": [],
        }
    if p.is_file():
        is_supported = p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        return {
            "path": str(p),
            "exists": True,
            "is_dir": False,
            "is_file": True,
            "image_count": 1 if is_supported else 0,
            "sample_files": [p.name],
        }
    if not p.is_dir():
        return {
            "path": str(p),
            "exists": True,
            "is_dir": False,
            "is_file": False,
            "image_count": 0,
            "sample_files": [],
        }
    files = list_supported_image_files(p)
    return {
        "path": str(p),
        "exists": True,
        "is_dir": True,
        "is_file": False,
        "image_count": len(files),
        "sample_files": [f.name for f in files[:6]],
    }


def _list_system_drives() -> list[str]:
    if os.name == "nt":
        return [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.exists(f"{letter}:\\")]
    return ["/"]


def browse_directory(path_str: str = "") -> dict[str, Any]:
    drives = _list_system_drives()
    raw = (path_str or "").strip()
    target = Path(raw) if raw else Path.home()
    if not target.exists() or not target.is_dir():
        target = Path.home()

    dirs: list[dict[str, str]] = []
    try:
        children = sorted(
            (c for c in target.iterdir() if c.is_dir() and not c.name.startswith(".")),
            key=lambda x: x.name.lower(),
        )
        for d in children[:200]:
            dirs.append({"name": d.name, "path": str(d)})
    except OSError:
        pass

    img_files = list_supported_image_files(target)
    parent = str(target.parent) if target.parent != target else None
    return {
        "path": str(target),
        "parent": parent,
        "drives": drives,
        "dirs": dirs,
        "files": [{"name": f.name, "path": str(f)} for f in img_files[:100]],
        "image_count": len(img_files),
    }


# ── Resizer Runner ────────────────────────────────────────────────────────────


def run_resizer_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    files = _resolve_input_files(params)
    total = len(files)
    if total == 0:
        result = {
            "processed": 0,
            "failed": 0,
            "output_dir": str(out_dir),
            "outputs": [],
            "errors": [],
        }
        if finish_on_done:
            jobs.finish_job(
                job_id,
                status="completed",
                result=result,
                message="No supported images found",
            )
        return result

    fmt_clean = clean_resize_format(str(params.get("format", "PNG")))
    out_ext = extension_for_output_format(fmt_clean)
    quality = int(params.get("quality", 92))
    size_mode = str(params.get("size_mode", "pixels"))
    width = int(params.get("width", 512))
    height = int(params.get("height", 512))
    ratio = float(params.get("ratio", 100.0))
    resize_method = str(params.get("resize_method", "crop"))
    vert_to_hor = bool(params.get("vert_to_hor", False))
    hor_to_vert = bool(params.get("hor_to_vert", False))
    rotate_deg = float(params.get("rotate_deg", 0.0))

    processed = 0
    failed = 0
    outputs: list[str] = []
    errors: list[str] = []

    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": processed,
                "failed": failed,
                "output_dir": str(out_dir),
                "outputs": outputs,
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(
                    job_id,
                    status="cancelled",
                    result=result,
                    message="Resizer cancelled",
                )
            return result

        try:
            with Image.open(src) as im:
                im.load()
                out_im, _tw, _th = transform_and_resize_pil(
                    im,
                    vert_to_hor=vert_to_hor,
                    hor_to_vert=hor_to_vert,
                    rotate_deg=rotate_deg,
                    size_mode=size_mode,
                    width=width,
                    height=height,
                    ratio=ratio,
                    resize_method=resize_method,
                )
                save_im = ensure_saveable_mode(out_im, fmt_clean)
                dst = out_dir / f"{src.stem}{out_ext}"
                save_kwargs: dict[str, Any] = {}
                if fmt_clean in ("JPEG", "WEBP"):
                    save_kwargs["quality"] = max(1, min(100, quality))
                save_im.save(dst, format=fmt_clean, **save_kwargs)
                outputs.append(str(dst))
                processed += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{src.name}: {exc}")

        frac = (idx + 1) / total
        jobs.update_progress(
            job_id,
            progress_offset + frac * progress_scale,
            message=f"Resizing {src.name} ({idx + 1}/{total})",
        )

    result = {
        "processed": processed,
        "failed": failed,
        "output_dir": str(out_dir),
        "outputs": outputs[:200],
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed" if processed > 0 or failed == 0 else "failed",
            result=result,
            error="; ".join(errors[:3]) if processed == 0 and errors else None,
            message=f"Resized {processed}/{total} image(s)",
        )
    return result


# ── Renamer Runner (Two-Phase Collision-Safe) ─────────────────────────────────


def _norm_case(p: Path) -> str:
    return os.path.normcase(str(p.resolve()))


def _load_mapping_csv_or_excel(
    path_str: str,
    *,
    sheet_name: str = "",
    key_col: str = "old_name",
    label_col: str = "new_name",
) -> tuple[dict[str, str], list[str]]:
    p = Path((path_str or "").strip())
    if not p.is_file():
        raise FileNotFoundError(f"Mapping file not found: {p}")
    if p.suffix.lower() == ".csv":
        import pandas as pd

        df = pd.read_csv(p)
        cols = {str(c).strip().lower(): c for c in df.columns}
        k_real = cols.get(key_col.strip().lower())
        l_real = cols.get(label_col.strip().lower())
        if k_real is None or l_real is None:
            raise ValueError(f"Required columns missing: key='{key_col}', label='{label_col}'")
        mapping: dict[str, str] = {}
        warns: list[str] = []
        for _, row in df.iterrows():
            rk = row.get(k_real)
            rl = row.get(l_real)
            if bool(pd.isna(rk)) or bool(pd.isna(rl)):
                continue
            ks = str(rk).strip()
            ls = str(rl).strip()
            if ks and ls:
                if ks.lower() in mapping and mapping[ks.lower()] != ls:
                    warns.append(f"Duplicate key override: {ks}")
                mapping[ks.lower()] = ls
        return mapping, warns
    return load_excel_label_map(str(p), sheet_name=sheet_name, key_col=key_col, label_col=label_col)


def inspect_excel_workbook(path_str: str) -> dict[str, Any]:
    p = Path((path_str or "").strip())
    if not p.is_file():
        raise FileNotFoundError(f"Spreadsheet file not found: {p}")
    import pandas as pd

    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p, nrows=0)
        return {"sheets": ["CSV"], "columns": {"CSV": [str(c) for c in df.columns]}}
    xl = pd.ExcelFile(p)
    sheets = [str(s) for s in xl.sheet_names]
    cols_map: dict[str, list[str]] = {}
    for s in sheets:
        parsed = xl.parse(s, nrows=0)
        if isinstance(parsed, pd.DataFrame):
            cols_map[s] = [str(c) for c in parsed.columns]
        else:
            cols_map[s] = []
    return {"sheets": sheets, "columns": cols_map}


def generate_renamer_excel_template(input_dir: str, output_path: str = "") -> dict[str, Any]:
    in_dir = Path((input_dir or "").strip())
    if not in_dir.is_dir():
        raise FileNotFoundError(f"Input directory does not exist: {input_dir}")
    import pandas as pd

    files = list_supported_image_files(in_dir)
    dst = Path(output_path.strip()) if output_path.strip() else (in_dir / "renamer_template.xlsx")
    dst.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame([{"old_name": f.name, "new_name": f.stem} for f in files])
    df.to_excel(dst, index=False)
    return {"ok": True, "path": str(dst), "rows": len(files)}


def undo_renamer_batch(pairs: list[dict[str, str]]) -> dict[str, Any]:
    to_restore: list[tuple[Path, Path]] = []
    errors: list[str] = []
    for item in pairs:
        old_p = Path(str(item.get("old_path") or ""))
        new_p = Path(str(item.get("new_path") or ""))
        if not new_p.exists():
            errors.append(f"Missing renamed file: {new_p.name}")
            continue
        to_restore.append((new_p, old_p))

    staged: list[tuple[Path, Path, Path]] = []
    for src, dst in to_restore:
        tmp_path = src.parent / f".__visuopy_undo_{uuid.uuid4().hex[:8]}_{src.name}"
        try:
            src.rename(tmp_path)
            staged.append((src, tmp_path, dst))
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")

    restored = 0
    for orig_src, tmp_path, dst in staged:
        try:
            tmp_path.rename(dst)
            restored += 1
        except OSError as exc:
            errors.append(f"{orig_src.name} -> {dst.name}: {exc}")
            try:
                if tmp_path.exists():
                    tmp_path.rename(orig_src)
            except OSError:
                pass
    return {"ok": True, "restored": restored, "errors": errors}


def execute_hash_duplicate_action(
    action: str,
    file_paths: list[str],
    destination_dir: str = "",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("move", "delete"):
        raise ValueError(f"Unsupported hash action: {action}")
    dst_dir: Path | None = None
    if act == "move":
        raw_dst = (destination_dir or "").strip()
        if not raw_dst:
            raise ValueError("Destination folder is required for move action.")
        dst_dir = Path(raw_dst)
        dst_dir.mkdir(parents=True, exist_ok=True)

    acted = 0
    errors: list[str] = []
    for fp in file_paths:
        src = Path((fp or "").strip())
        if not src.is_file():
            errors.append(f"File not found: {fp}")
            continue
        try:
            if act == "delete":
                src.unlink()
            elif dst_dir is not None:
                target = unique_destination_path(dst_dir, src.name)
                shutil.move(str(src), str(target))
            acted += 1
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")
    return {"ok": True, "action": act, "acted": acted, "errors": errors}


def _thumb_data_url(path: Path, size: int = 56) -> str:
    try:
        with Image.open(path) as im:
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=72)
            return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"
    except Exception:  # noqa: BLE001
        return ""


def run_renamer_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    raw_exts = params.get("exts") or list(SUPPORTED_IMAGE_EXTENSIONS)
    allowed_exts = {
        (str(e).strip().lower() if str(e).strip().startswith(".") else f".{str(e).strip().lower()}")
        for e in raw_exts
        if str(e).strip()
    }
    files = _resolve_input_files(params, allowed_exts=allowed_exts)

    mode = str(params.get("mode", "rules") or "rules").strip().lower()
    rules = params.get("rules") or [{"tip": "text", "val": "stim"}, {"tip": "number", "val": "1"}]
    separator = str(params.get("separator", "_"))
    dry_run = bool(params.get("dry_run", True))

    if mode == "excel":
        excel_path = str(params.get("excel_path", "")).strip()
        excel_sheet = str(params.get("excel_sheet_name", "")).strip()
        old_col = str(params.get("excel_old_col", "old_name")).strip() or "old_name"
        new_col = str(params.get("excel_new_col", "new_name")).strip() or "new_name"
        try:
            mapping, _warns = _load_mapping_csv_or_excel(
                excel_path,
                sheet_name=excel_sheet,
                key_col=old_col,
                label_col=new_col,
            )
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc)
            result = {"dry_run": dry_run, "renamed": 0, "skipped": [], "preview": [], "applied_pairs": [], "errors": [err_msg]}
            if finish_on_done:
                jobs.finish_job(job_id, status="failed", result=result, error=err_msg, message=err_msg)
            return result
        pairs: list[tuple[Path, Path]] = []
        for f in files:
            mapped = mapping.get(f.name.lower()) or mapping.get(f.stem.lower())
            if not mapped:
                pairs.append((f, f))
                continue
            cleaned = sanitize_folder_name(mapped)
            if Path(cleaned).suffix:
                target_name = cleaned
            else:
                target_name = f"{cleaned}{f.suffix}"
            pairs.append((f, f.parent / target_name))
    else:
        rule_states, prep_err = prepare_renamer_rule_states(
            list(rules),
            regex_sep=_RENAMER_REGEX_SEP,
        )
        if prep_err is not None or rule_states is None:
            err_msg = prep_err.message_key if prep_err else "Invalid renamer rule"
            result = {"dry_run": dry_run, "renamed": 0, "skipped": [], "preview": [], "applied_pairs": [], "errors": [err_msg]}
            if finish_on_done:
                jobs.finish_job(job_id, status="failed", result=result, error=err_msg, message=err_msg)
            return result

        pairs = compute_rename_pairs(files, rule_states, separator)
    preview = [{"old": a.name, "new": b.name} for a, b in pairs[:500]]

    if dry_run:
        result = {
            "dry_run": True,
            "renamed": 0,
            "skipped": [],
            "preview": preview,
            "applied_pairs": [],
            "errors": [],
        }
        if finish_on_done:
            jobs.finish_job(
                job_id,
                status="completed",
                result=result,
                message=f"Preview ready for {len(pairs)} file(s)",
            )
        return result

    # Two-phase collision-safe rename (supports chains & Windows case-only renames)
    source_keys = {_norm_case(src) for src, _dst in pairs}
    to_move: list[tuple[Path, Path]] = []
    skipped: list[str] = []
    errors: list[str] = []
    claimed_dsts: set[str] = set()

    for src, dst in pairs:
        if src.name == dst.name and _norm_case(src) == _norm_case(dst):
            skipped.append(f"{src.name} (unchanged)")
            continue
        dst_key = _norm_case(dst)
        if dst_key in claimed_dsts:
            skipped.append(f"{src.name} -> {dst.name} (duplicate target)")
            continue
        if dst.exists() and dst_key not in source_keys:
            skipped.append(f"{src.name} -> {dst.name} (target exists)")
            continue
        claimed_dsts.add(dst_key)
        to_move.append((src, dst))

    staged: list[tuple[Path, Path, Path]] = []
    total = max(1, len(to_move) * 2)
    step_done = 0

    for src, dst in to_move:
        if jobs.is_cancelled(job_id):
            # Roll back already staged files
            for orig_src, tmp_path, _orig_dst in reversed(staged):
                try:
                    if tmp_path.exists():
                        tmp_path.rename(orig_src)
                except OSError:
                    pass
            result = {
                "dry_run": False,
                "renamed": 0,
                "skipped": skipped,
                "preview": preview,
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="Renamer cancelled")
            return result

        tmp_name = f".__visuopy_tmp_{uuid.uuid4().hex[:8]}_{src.name}"
        tmp_path = src.parent / tmp_name
        try:
            src.rename(tmp_path)
            staged.append((src, tmp_path, dst))
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")
        step_done += 1
        jobs.update_progress(
            job_id,
            progress_offset + (step_done / total) * progress_scale,
            message=f"Staging {src.name}",
        )

    renamed = 0
    applied_pairs: list[dict[str, str]] = []
    for orig_src, tmp_path, dst in staged:
        try:
            tmp_path.rename(dst)
            renamed += 1
            applied_pairs.append({"old_path": str(orig_src), "new_path": str(dst)})
        except OSError as exc:
            errors.append(f"{orig_src.name} -> {dst.name}: {exc}")
            try:
                if tmp_path.exists():
                    tmp_path.rename(orig_src)
            except OSError:
                pass
        step_done += 1
        jobs.update_progress(
            job_id,
            progress_offset + (step_done / total) * progress_scale,
            message=f"Renaming -> {dst.name}",
        )

    result = {
        "dry_run": False,
        "renamed": renamed,
        "skipped": skipped,
        "preview": preview,
        "applied_pairs": applied_pairs,
        "errors": errors,
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed",
            result=result,
            message=f"Renamed {renamed} file(s), skipped {len(skipped)}",
        )
    return result


# ── Editor Runner ─────────────────────────────────────────────────────────────


def _build_science_params(p: dict[str, Any]) -> dict[str, Any]:
    sci: dict[str, Any] = {}
    if p.get("do_noise"):
        sci["noise"] = {
            "type": p.get("noise_type", "gaussian"),
            "intensity": float(p.get("noise_intensity", 10)),
        }
    if p.get("do_gabor"):
        sci["gabor"] = {
            "theta": float(p.get("gabor_theta", 0)),
            "freq": float(p.get("gabor_freq", 0.15)),
        }
    if p.get("do_dog"):
        sci["dog"] = {
            "sigma1": float(p.get("dog_sigma1", 1.0)),
            "sigma2": float(p.get("dog_sigma2", 2.0)),
        }
    if p.get("do_csf"):
        sci["csf"] = {"peak": float(p.get("csf_peak", 4.0))}
    if p.get("do_weber"):
        sci["weber"] = {"i0": float(p.get("weber_i0", 10.0))}
    if p.get("do_michelson"):
        sci["michelson"] = {"window": int(p.get("michelson_window", 10))}
    return sci


def _normalize_editor_sf_params(params: dict[str, Any]) -> dict[str, Any]:
    norm = dict(params)
    if "sf_cutoff_cpd" not in norm and norm.get("sf_low_cpd") is not None:
        norm["sf_cutoff_cpd"] = float(norm["sf_low_cpd"])
    if "sf_cutoff_high_cpd" not in norm and norm.get("sf_high_cpd") is not None:
        norm["sf_cutoff_high_cpd"] = float(norm["sf_high_cpd"])
    return norm


def _apply_editor_transforms_to_bgr(
    bgr: np.ndarray,
    params: dict[str, Any],
    *,
    mean_amp: np.ndarray | None,
    global_l_mean: float,
    global_l_std: float,
    sf_target_mean: float | None = None,
    sf_target_rms: float | None = None,
) -> np.ndarray:
    use_pipeline = bool(params.get("use_pipeline", False))
    pipeline_steps = params.get("pipeline_steps") or []
    if use_pipeline and isinstance(pipeline_steps, list) and len(pipeline_steps) > 0:
        cur = bgr.copy()
        for step in pipeline_steps:
            if not isinstance(step, dict):
                continue
            ftype = str(step.get("type") or "").strip().lower()
            raw_params = step.get("params")
            fparams: dict[str, Any] = dict(raw_params) if isinstance(raw_params, dict) else {}
            if ftype:
                cur = apply_editor_pipeline_step(cur, ftype, fparams)
        return cur

    norm_params = _normalize_editor_sf_params(params)
    out_bgr = apply_batch_pass2_spatial_lab(
        bgr,
        norm_params,
        mean_amp=mean_amp,
        global_l_mean=global_l_mean,
        global_l_std=global_l_std,
        sf_target_mean=sf_target_mean,
        sf_target_rms=sf_target_rms,
    )
    if norm_params.get("do_blur_sharpen"):
        bs_val = float(norm_params.get("blur_sharpen_val", 0.0) or 0.0)
        if bs_val != 0.0:
            out_bgr = apply_pipeline_sf(out_bgr, {"val": bs_val})
    sci_params = _build_science_params(norm_params)
    if sci_params:
        out_bgr = apply_science_stack(out_bgr, sci_params)
    if norm_params.get("do_chromatic"):
        out_bgr = apply_chromatic_if_enabled(
            out_bgr,
            {"enabled": True, "temp": float(norm_params.get("chrom_temp", 6500))},
        )
    if norm_params.get("do_simultaneous"):
        out_bgr = apply_simultaneous_if_enabled(
            out_bgr,
            {"enabled": True, "radius": int(norm_params.get("sim_radius", 10))},
        )
    if norm_params.get("do_lms"):
        out_bgr = apply_lms_opponent_if_enabled(
            out_bgr,
            {"enabled": True, "channel": int(norm_params.get("lms_channel", 0))},
        )
    return out_bgr


class _LiveThumbThrottler:
    """Rate-limit live batch micro-thumbnails so batch throughput is unaffected."""

    def __init__(self, min_interval_s: float = 0.35) -> None:
        self._min_interval_s = min_interval_s
        self._last_emit = 0.0

    def should_emit(self, idx: int, total: int = 0) -> bool:
        now = time.monotonic()
        if idx == 0 or (total > 0 and idx == total - 1):
            self._last_emit = now
            return True
        if (now - self._last_emit) >= self._min_interval_s:
            self._last_emit = now
            return True
        return False


def _make_live_thumb_data_url(
    image: np.ndarray | Image.Image,
    *,
    max_edge: int = 220,
    quality: int = 58,
) -> str | None:
    """Encode a compact JPEG micro-thumbnail (~4-8 KB) for live blurred batch UI."""
    try:
        if isinstance(image, np.ndarray):
            arr = image
            if arr.ndim == 2:
                bgr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
            elif arr.ndim == 3 and arr.shape[2] == 4:
                bgr = arr[:, :, :3]
            else:
                bgr = arr
            h, w = bgr.shape[:2]
            if h <= 0 or w <= 0:
                return None
            longest = max(h, w)
            if longest > max_edge:
                scale = max_edge / float(longest)
                nw = max(1, int(round(w * scale)))
                nh = max(1, int(round(h * scale)))
                bgr = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
            if not ok:
                return None
            raw = buf.tobytes()
        else:
            im = image.convert("RGB")
            w, h = im.size
            if w <= 0 or h <= 0:
                return None
            longest = max(w, h)
            if longest > max_edge:
                scale = max_edge / float(longest)
                nw = max(1, int(round(w * scale)))
                nh = max(1, int(round(h * scale)))
                im = im.resize((nw, nh), Image.Resampling.BILINEAR)
            out_buf = io.BytesIO()
            im.save(out_buf, format="JPEG", quality=int(quality), optimize=False)
            raw = out_buf.getvalue()
        return f"data:image/jpeg;base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception:
        return None


def run_editor_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    files = _resolve_input_files(params)
    total = len(files)
    if total == 0:
        result = {
            "processed": 0,
            "failed": 0,
            "output_dir": str(out_dir),
            "outputs": [],
            "errors": [],
        }
        if finish_on_done:
            jobs.finish_job(job_id, status="completed", result=result, message="No supported images found")
        return result

    use_pipeline = bool(params.get("use_pipeline", False)) and bool(params.get("pipeline_steps"))
    needs_pass1 = False if use_pipeline else editor_batch_pass1_needs(params)
    mean_amp = None
    global_l_mean = 0.0
    global_l_std = 0.0
    sf_target_mean: float | None = None
    sf_target_rms: float | None = None

    if needs_pass1:
        acc = EditorBatchPass1Acc()
        p1_throttler = _LiveThumbThrottler(0.35)
        for idx, src in enumerate(files):
            if jobs.is_cancelled(job_id):
                result = {"processed": 0, "failed": 0, "output_dir": str(out_dir), "outputs": [], "errors": []}
                if finish_on_done:
                    jobs.finish_job(job_id, status="cancelled", result=result, message="Editor cancelled")
                return result
            bgr = decode_bgr_from_path(src)
            if bgr is not None:
                editor_batch_pass1_add_image(acc, bgr, params)
            extra: dict[str, Any] = {
                "live_file": src.name,
                "live_index": idx + 1,
                "live_total": total,
            }
            if bgr is not None and p1_throttler.should_emit(idx, total):
                thumb = _make_live_thumb_data_url(bgr)
                if thumb:
                    extra["live_thumb"] = thumb
            frac = ((idx + 1) / total) * 0.4
            jobs.update_progress(
                job_id,
                progress_offset + frac * progress_scale,
                message=f"Pass 1 scanning {src.name} ({idx + 1}/{total})",
                extra_result=extra,
            )
        fin = editor_batch_pass1_finalize(acc, params)
        if fin != "no_spectrum":
            mean_amp, global_l_mean, global_l_std = fin
        if params.get("do_sf") and params.get("sf_batch_mode", 0) in (1, 2, 3, 4):
            sf_target_mean, sf_target_rms = acc.sf_phys_stats.finalize()

    use_lossless_sf = (
        not use_pipeline
        and bool(params.get("do_sf"))
        and int(params.get("sf_batch_mode", 0)) in (1, 2, 3, 4)
    )

    processed = 0
    failed = 0
    outputs: list[str] = []
    errors: list[str] = []
    p2_start = 0.4 if needs_pass1 else 0.0
    p2_span = 1.0 - p2_start

    p2_throttler = _LiveThumbThrottler(0.35)
    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": processed,
                "failed": failed,
                "output_dir": str(out_dir),
                "outputs": outputs,
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="Editor cancelled")
            return result

        last_out_bgr: np.ndarray | None = None
        try:
            bgr = decode_bgr_from_path(src)
            if bgr is None:
                raise ValueError("Could not decode image")
            out_bgr = _apply_editor_transforms_to_bgr(
                bgr,
                params,
                mean_amp=mean_amp,
                global_l_mean=global_l_mean,
                global_l_std=global_l_std,
                sf_target_mean=sf_target_mean,
                sf_target_rms=sf_target_rms,
            )
            last_out_bgr = out_bgr

            dst = out_dir / src.name
            ok = encode_sf_lossless_to_path(out_bgr, dst) if use_lossless_sf else encode_bgr_to_path(out_bgr, dst)
            if not ok:
                raise OSError("Failed to encode output image")
            if use_lossless_sf and dst.suffix.lower() in {".jpg", ".jpeg"}:
                dst = dst.with_suffix(".png")
            outputs.append(str(dst))
            processed += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{src.name}: {exc}")

        extra_p2: dict[str, Any] = {
            "live_file": src.name,
            "live_index": idx + 1,
            "live_total": total,
        }
        if last_out_bgr is not None and p2_throttler.should_emit(idx, total):
            thumb = _make_live_thumb_data_url(last_out_bgr)
            if thumb:
                extra_p2["live_thumb"] = thumb

        frac = p2_start + ((idx + 1) / total) * p2_span
        jobs.update_progress(
            job_id,
            progress_offset + frac * progress_scale,
            message=f"Processing {src.name} ({idx + 1}/{total})",
            extra_result=extra_p2,
        )

    result = {
        "processed": processed,
        "failed": failed,
        "output_dir": str(out_dir),
        "outputs": outputs[:200],
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed" if processed > 0 or failed == 0 else "failed",
            result=result,
            error="; ".join(errors[:3]) if processed == 0 and errors else None,
            message=f"Edited {processed}/{total} image(s)",
        )
    return result


# ── Analyzer Runner (Deterministic Metrics + Export) ──────────────────────────


def run_analyzer_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_metrics = params.get("metrics") or [
        "mean_luminance",
        "rms_contrast",
        "sf_slope",
        "laplacian_var",
    ]
    metric_set = {str(m).strip() for m in raw_metrics if str(m).strip()}
    if "caption_blip" in metric_set:
        metric_set.discard("caption_blip")
        metric_set.add("caption_florence2")
    want_saliency = "saliency" in metric_set
    numpy_metrics = metric_set & (ANALYZER_DETERMINISTIC_METRICS - {"saliency"})
    ai_requested = metric_set & ANALYZER_AI_METRICS
    siglip_scene_labels = params.get("siglip_scene_labels")
    florence_spatial_mode = str(params.get("florence_spatial_mode", "od") or "od").strip().lower()
    raw_gd_queries = params.get("grounding_queries")
    grounding_queries = (
        [str(q).strip() for q in raw_gd_queries if str(q).strip()]
        if isinstance(raw_gd_queries, list)
        else None
    )
    grounding_threshold = max(0.05, min(0.95, float(params.get("grounding_threshold", 0.30) or 0.30)))
    save_spatial_overlays = bool(params.get("save_spatial_overlays", True))
    save_visual_maps = bool(params.get("save_visual_maps", True))
    dinov2_cluster_threshold = max(
        0.30, min(0.99, float(params.get("dinov2_cluster_threshold", 0.78) or 0.78))
    )
    export_format = str(params.get("export_format", "both")).strip().lower()
    apply_exif_orientation = bool(params.get("apply_exif_orientation", True))
    max_edge = int(params.get("max_edge", 0) or 0)
    image_ppd = float(params.get("image_ppd", 30.0) or 30.0)
    det_threshold = max(0.01, min(0.99, float(params.get("detection_threshold", 0.35) or 0.35)))

    face_cascade = None
    if "face_count" in numpy_metrics:
        try:
            cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"  # type: ignore[attr-defined]
            if cascade_path.is_file():
                cc = cv2.CascadeClassifier(str(cascade_path))
                if not cc.empty():
                    face_cascade = cc
        except Exception:  # noqa: BLE001
            face_cascade = None

    inference_state = None
    if ai_requested:
        jobs.update_progress(
            job_id,
            progress_offset,
            message="Loading AI analysis models...",
        )
        inference_state, _effects = load_analysis_inference_state(
            ai_requested,
            resolve_onnx_classifier_path=check_onnx_model,
            resolve_onnx_classifier_hq_path=check_onnx_classifier_hq,
            get_models_base_dir=get_models_dir,
        )

    files = _resolve_input_files(params)
    total = len(files)
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    failed = 0
    overlay_dir = out_dir / "spatial_overlays"
    depth_dir = out_dir / "depth_maps"
    saliency_dir = out_dir / "saliency_maps"
    spatial_preview: dict[str, Any] | None = None
    depth_preview: dict[str, Any] | None = None
    saliency_preview: dict[str, Any] | None = None
    overlay_paths: list[str] = []
    dinov2_filenames: list[str] = []
    dinov2_row_indices: list[int] = []
    dinov2_vectors: list[np.ndarray] = []

    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": len(rows),
                "failed": failed,
                "export_paths": [],
                "columns": list(rows[0].keys()) if rows else [],
                "preview_rows": rows[:100],
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="Analyzer cancelled")
            return result

        try:
            bgr = decode_bgr_from_path(src, apply_exif_orientation=apply_exif_orientation)
            if bgr is None:
                raise ValueError("Could not decode image")
            if max_edge > 0:
                bgr = _downscale_bgr(bgr, max_edge=max_edge)
            h, w = bgr.shape[:2]
            row: dict[str, Any] = {
                "Filename": src.name,
                "Width": w,
                "Height": h,
            }
            if numpy_metrics:
                row.update(
                    compute_numpy_metrics(
                        numpy_metrics,
                        src,
                        bgr,
                        face_cascade=face_cascade,
                    )
                )
            itti_smap: np.ndarray | None = None
            if want_saliency:
                itti_smap = itti_koch_saliency_numpy(bgr, image_ppd=image_ppd)
                row.update(saliency_row_from_map(itti_smap, h, w))
            if ai_requested and inference_state is not None:
                from domain.use_cases.spatial_layout import (
                    enrich_detections_with_spatial_metrics,
                    render_spatial_overlay_png,
                )

                aux_maps: dict[str, Any] = {}
                spatial_map = merge_vision_semantic_columns_into_row(
                    row,
                    ai_requested,
                    bgr,
                    emotic=inference_state.emotic_predictor,
                    siglip=inference_state.siglip_scorer,
                    blip=inference_state.blip_captioner,
                    perceptclip=inference_state.perceptclip_predictor,
                    siglip_scene_labels=siglip_scene_labels,
                    grounding_dino=getattr(inference_state, "grounding_dino_detector", None),
                    florence_spatial_mode=florence_spatial_mode,
                    grounding_queries=grounding_queries,
                    grounding_threshold=grounding_threshold,
                    depth_estimator=getattr(inference_state, "depth_estimator", None),
                    deepgaze_predictor=getattr(inference_state, "deepgaze_predictor", None),
                    memorability_predictor=getattr(inference_state, "memorability_predictor", None),
                    itti_saliency_map=itti_smap,
                    aux_out=aux_maps,
                )
                d_map = aux_maps.get("depth_map")
                if d_map is not None:
                    from domain.use_cases.vision_semantic.depth_anything_estimator import (
                        render_depth_colormap_png,
                    )

                    d_png = render_depth_colormap_png(d_map)
                    if save_visual_maps:
                        depth_dir.mkdir(parents=True, exist_ok=True)
                        (depth_dir / f"{src.stem}_depth.png").write_bytes(d_png)
                    if depth_preview is None:
                        depth_preview = {
                            "filename": src.name,
                            "overlay_data_url": "data:image/png;base64,"
                            + base64.b64encode(d_png).decode("ascii"),
                            "mean": row.get("Depth_Mean"),
                            "fg_ratio_pct": row.get("Depth_Foreground_Ratio_Pct"),
                            "center_surround_diff": row.get("Depth_Center_Surround_Diff"),
                        }
                dg_map = aux_maps.get("deepgaze_map")
                if dg_map is not None:
                    from domain.use_cases.vision_semantic.deepgaze_saliency import (
                        render_saliency_overlay_png,
                    )

                    dg_png = render_saliency_overlay_png(bgr, dg_map)
                    if save_visual_maps:
                        saliency_dir.mkdir(parents=True, exist_ok=True)
                        (saliency_dir / f"{src.stem}_deepgaze.png").write_bytes(dg_png)
                    if saliency_preview is None:
                        saliency_preview = {
                            "filename": src.name,
                            "overlay_data_url": "data:image/png;base64,"
                            + base64.b64encode(dg_png).decode("ascii"),
                            "peak_region": row.get("DeepGaze_Peak_Region"),
                            "entropy_bits": row.get("DeepGaze_Entropy_Bits"),
                            "center_mass_pct": row.get("DeepGaze_Center_Mass_Pct"),
                        }
                if (
                    "similarity_dinov2" in ai_requested
                    and getattr(inference_state, "dinov2_embedder", None) is not None
                ):
                    try:
                        pil_rgb = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                        vec = inference_state.dinov2_embedder.embed(pil_rgb)  # type: ignore[union-attr]
                        dinov2_filenames.append(src.name)
                        dinov2_row_indices.append(len(rows))
                        dinov2_vectors.append(vec)
                    except Exception as emb_exc:
                        row["DINOv2_Error"] = str(emb_exc)
                if (
                    "object_detection" in ai_requested
                    and inference_state.rtdetr_detector is not None
                ):
                    dets = inference_state.rtdetr_detector.detect(
                        bgr,
                        image_h=h,
                        image_w=w,
                        threshold=det_threshold,
                    )
                    row.update(rtdetr_detections_row(dets, image_w=w, image_h=h))
                    if dets:
                        spatial_map["rtdetr"] = enrich_detections_with_spatial_metrics(dets, w, h)

                chosen_source = ""
                chosen_items: list[dict[str, Any]] = []
                for cand in ("grounding_dino", "florence2", "rtdetr"):
                    if spatial_map.get(cand):
                        chosen_source = cand
                        chosen_items = spatial_map[cand]
                        break
                if chosen_items:
                    overlay_bytes: bytes | None = None
                    if save_spatial_overlays or spatial_preview is None:
                        overlay_bytes = render_spatial_overlay_png(bgr, chosen_items)
                    if save_spatial_overlays and overlay_bytes is not None:
                        overlay_dir.mkdir(parents=True, exist_ok=True)
                        ov_path = overlay_dir / f"{src.stem}_spatial.png"
                        ov_path.write_bytes(overlay_bytes)
                        overlay_paths.append(str(ov_path))
                    if spatial_preview is None and overlay_bytes is not None:
                        spatial_preview = {
                            "filename": src.name,
                            "image_w": w,
                            "image_h": h,
                            "source": chosen_source,
                            "overlay_data_url": "data:image/png;base64,"
                            + base64.b64encode(overlay_bytes).decode("ascii"),
                            "items": _json_clean_row_value(chosen_items[:25]),
                        }
            rows.append(row)
        except Exception as exc:
            failed += 1
            errors.append(f"{src.name}: {exc}")

        frac = (idx + 1) / max(1, total)
        jobs.update_progress(
            job_id,
            progress_offset + frac * progress_scale,
            message=f"Analyzing {src.name} ({idx + 1}/{total})",
        )

    similarity_summary: dict[str, Any] | None = None
    export_paths: list[str] = []
    if dinov2_vectors:
        from domain.use_cases.vision_semantic.dinov2_embedder import (
            analyze_embedding_batch,
            write_similarity_matrix_csv,
        )

        emb_mat = np.stack(dinov2_vectors, axis=0)
        sim_analysis = analyze_embedding_batch(
            dinov2_filenames,
            emb_mat,
            cluster_threshold=dinov2_cluster_threshold,
        )
        for r_idx, info in zip(dinov2_row_indices, sim_analysis["per_image"]):
            rows[r_idx]["DINOv2_Nearest_Neighbor"] = info["nearest_neighbor"]
            rows[r_idx]["DINOv2_Nearest_Similarity"] = info["nearest_similarity"]
            rows[r_idx]["DINOv2_Mean_Batch_Similarity"] = info["mean_batch_similarity"]
            rows[r_idx]["DINOv2_Cluster_ID"] = info["cluster_id"]
        matrix_csv = write_similarity_matrix_csv(
            out_dir,
            dinov2_filenames,
            sim_analysis["matrix"],
            embeddings=emb_mat,
        )
        export_paths.append(str(matrix_csv))
        similarity_summary = {
            "top_pairs": sim_analysis["top_pairs"],
            "cluster_counts": sim_analysis["cluster_counts"],
            "matrix_csv_path": str(matrix_csv),
            "cluster_threshold": sim_analysis["cluster_threshold"],
        }

    if export_format in ("csv", "both"):
        export_paths.append(str(write_scenario_analysis_csv(out_dir, rows)))
    if export_format in ("xlsx", "both"):
        export_paths.append(str(write_scenario_analysis_xlsx(out_dir, rows)))

    columns = list(rows[0].keys()) if rows else []
    safe_preview_rows = _json_clean_row_value(rows[:100])
    result = {
        "processed": len(rows),
        "failed": failed,
        "output_dir": str(out_dir),
        "export_paths": export_paths,
        "overlay_paths": overlay_paths[:50],
        "spatial_preview": spatial_preview,
        "depth_preview": depth_preview,
        "saliency_preview": saliency_preview,
        "similarity_summary": similarity_summary,
        "columns": columns,
        "preview_rows": safe_preview_rows,
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed",
            result=result,
            message=f"Analyzed {len(rows)}/{total} image(s)",
        )
    return result


# ── Hash & Dedup Runner ───────────────────────────────────────────────────────


def run_hash_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    files = _resolve_input_files(params)
    total = len(files)

    md5_map: dict[str, Path] = {}
    sha_map: dict[str, Path] = {}
    phash_entries: list[tuple[Any, Path]] = []
    duplicates: list[dict[str, Any]] = []
    errors: list[str] = []

    use_phash = bool(params.get("use_phash", False))
    phash_threshold = max(0, min(24, int(params.get("phash_threshold", 6) or 0)))
    imagehash_mod: Any = None
    if use_phash:
        try:
            import imagehash as _ih

            imagehash_mod = _ih
        except Exception as exc:  # noqa: BLE001
            errors.append(f"pHash unavailable: {exc}")
            use_phash = False

    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "scanned": idx,
                "unique_count": len(sha_map),
                "duplicate_count": len(duplicates),
                "duplicates": duplicates,
                "errors": errors,
            }
            jobs.finish_job(job_id, status="cancelled", result=result, message="Hash scan cancelled")
            return result

        try:
            md5_hex, sha_hex = compute_md5_sha256_hex(src)
            is_dup, kind, orig_path = exact_duplicate_match(md5_hex, sha_hex, md5_map, sha_map)
            sim = 100
            if not is_dup and use_phash and imagehash_mod is not None:
                with Image.open(src) as im:
                    ph = imagehash_mod.phash(im.convert("RGB"))
                matched, p_orig, dist = find_phash_near_duplicate(ph, phash_entries, phash_threshold)
                if matched and p_orig is not None:
                    is_dup = True
                    kind = "phash"
                    orig_path = p_orig
                    sim = phash_similarity_percent(dist or 0)
                else:
                    phash_entries.append((ph, src))

            if is_dup and orig_path is not None:
                try:
                    sz = src.stat().st_size
                except OSError:
                    sz = 0
                thumb = _thumb_data_url(src) if len(duplicates) < 80 else ""
                duplicates.append(
                    {
                        "file": src.name,
                        "file_path": str(src),
                        "original": orig_path.name,
                        "original_path": str(orig_path),
                        "kind": kind or "sha256",
                        "similarity": sim,
                        "size_bytes": sz,
                        "thumbnail_data_url": thumb,
                    }
                )
            else:
                register_unique_hashes(md5_map, sha_map, md5_hex, sha_hex, src)
                if use_phash and imagehash_mod is not None and len(phash_entries) == 0:
                    with Image.open(src) as im:
                        phash_entries.append((imagehash_mod.phash(im.convert("RGB")), src))
        except Exception as exc:
            errors.append(f"{src.name}: {exc}")

        jobs.update_progress(
            job_id,
            (idx + 1) / max(1, total),
            message=f"Hashing {src.name} ({idx + 1}/{total})",
        )

    result = {
        "scanned": total,
        "unique_count": len(sha_map),
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "errors": errors[:50],
    }
    jobs.finish_job(
        job_id,
        status="completed",
        result=result,
        message=f"Scanned {total} file(s): {len(duplicates)} duplicate(s)",
    )
    return result


# ── Scenario Runner ───────────────────────────────────────────────────────────


def run_scenario_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    in_dir = Path(str(params["input_dir"]))
    out_dir = Path(str(params["output_dir"]))
    steps = list(params.get("steps") or [])

    report = validate_scenario_steps(steps, in_dir=in_dir, out_dir=out_dir)
    if not report.ok:
        err_msg = "; ".join(report.errors)
        result = {"ok": False, "step_results": [], "errors": report.errors}
        jobs.finish_job(job_id, status="failed", result=result, error=err_msg, message=err_msg)
        return result

    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = out_dir / f".visuopy_scenario_tmp_{uuid.uuid4().hex[:8]}"
    current_in = in_dir
    step_results: list[dict[str, Any]] = []
    step_errors: list[str] = []
    stop_on_error = bool(params.get("stop_on_error", True))
    sanitized = report.sanitized_steps
    total_steps = len(sanitized)

    try:
        for idx, step in enumerate(sanitized):
            if jobs.is_cancelled(job_id):
                jobs.finish_job(
                    job_id,
                    status="cancelled",
                    result={"ok": False, "step_results": step_results, "output_dir": str(out_dir)},
                    message="Scenario cancelled",
                )
                return {"ok": False, "step_results": step_results}

            tool = str(step.get("tool", ""))
            sp = dict(step.get("params") or {})
            is_last = idx == total_steps - 1
            offset = idx / total_steps
            scale = 1.0 / total_steps

            jobs.update_progress(
                job_id,
                offset,
                message=f"Step {idx + 1}/{total_steps}: {tool}",
            )

            try:
                if tool == "analyzer":
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(out_dir)
                    s_res = run_analyzer_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                elif tool == "resizer":
                    step_out = out_dir if is_last else (tmp_root / f"step_{idx}")
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(step_out)
                    s_res = run_resizer_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                    current_in = step_out
                elif tool == "editor":
                    step_out = out_dir if is_last else (tmp_root / f"step_{idx}")
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(step_out)
                    s_res = run_editor_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                    current_in = step_out
                elif tool == "renamer":
                    # Stage into temp dir if current_in is still the original input dir
                    if current_in.resolve() == in_dir.resolve():
                        stage_dir = out_dir if is_last else (tmp_root / f"step_{idx}")
                        stage_dir.mkdir(parents=True, exist_ok=True)
                        for f in list_supported_image_files(current_in):
                            shutil.copy2(f, stage_dir / f.name)
                        target_dir = stage_dir
                    else:
                        target_dir = current_in
                    sp["input_dir"] = str(target_dir)
                    sp["dry_run"] = False
                    s_res = run_renamer_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                    current_in = target_dir
                elif tool == "smart_studio":
                    step_out = out_dir if is_last else (tmp_root / f"step_{idx}")
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(step_out)
                    s_res = run_smart_studio_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                    current_in = step_out
                elif tool == "ai_classification":
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(out_dir)
                    raw_sp = (
                        steps[idx].get("params") or {}
                        if idx < len(steps) and isinstance(steps[idx], dict)
                        else {}
                    )
                    method = str(
                        sp.get("method")
                        or raw_sp.get("method")
                        or raw_sp.get("mode")
                        or "rules"
                    ).strip().lower()
                    sp["mode"] = "rules" if method == "rule" else method
                    if not sp.get("rules_text") and sp.get("rule_lines"):
                        sp["rules_text"] = sp["rule_lines"]
                    s_res = run_ai_classification_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                elif tool == "image_quality_enhancer":
                    step_out = out_dir if is_last else (tmp_root / f"step_{idx}")
                    sp["input_dir"] = str(current_in)
                    sp["output_dir"] = str(step_out)
                    s_res = run_iqe_job(
                        jobs, job_id, sp, progress_offset=offset, progress_scale=scale, finish_on_done=False
                    )
                    current_in = step_out
                else:
                    s_res = {
                        "skipped": True,
                        "reason": f"Headless runner not yet enabled for '{tool}'",
                    }
            except Exception as exc:
                s_res = {"error": str(exc), "failed": 1, "processed": 0}

            step_results.append({"index": idx, "tool": tool, "result": s_res})
            step_failed = bool(s_res.get("error")) or (
                int(s_res.get("failed", 0) or 0) > 0
                and int(s_res.get("processed", 0) or 0) == 0
            )
            if step_failed:
                err_txt = f"Step {idx + 1} ({tool}): {s_res.get('error') or s_res.get('errors') or 'failed'}"
                step_errors.append(err_txt)
                if stop_on_error:
                    fail_result = {
                        "ok": False,
                        "output_dir": str(out_dir),
                        "step_results": step_results,
                        "step_errors": step_errors,
                        "stopped_on_error": True,
                        "warnings": report.warnings,
                    }
                    jobs.finish_job(
                        job_id,
                        status="failed",
                        result=fail_result,
                        error=err_txt,
                        message=err_txt,
                    )
                    return fail_result

        final_result = {
            "ok": len(step_errors) == 0,
            "output_dir": str(out_dir),
            "step_results": step_results,
            "step_errors": step_errors,
            "stopped_on_error": False,
            "warnings": report.warnings,
        }
        jobs.finish_job(
            job_id,
            status="completed",
            result=final_result,
            message=f"Scenario completed ({total_steps} step(s))",
        )
        return final_result
    finally:
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)


# ── Smart Studio Runner ───────────────────────────────────────────────────────


def _decode_mask_data_url(mask_data_url: str | None) -> bytes | None:
    raw = (mask_data_url or "").strip()
    if not raw:
        return None
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        return base64.b64decode(raw)
    except Exception:
        return None


def run_smart_studio_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    files = _resolve_input_files(params)
    total = len(files)
    fmt_clean = clean_resize_format(str(params.get("output_format", "PNG")))
    out_ext = extension_for_output_format(fmt_clean)
    mask_bytes = _decode_mask_data_url(params.get("mask_data_url"))

    processed = 0
    failed = 0
    outputs: list[str] = []
    errors: list[str] = []

    studio_throttler = _LiveThumbThrottler(0.35)
    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": processed,
                "failed": failed,
                "output_dir": str(out_dir),
                "outputs": outputs,
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="Smart Studio cancelled")
            return result

        live_img: Image.Image | None = None
        try:
            with Image.open(src) as im:
                im.load()
                out_im = run_studio_pipeline_on_image(im, params, mask=mask_bytes)
                live_img = out_im
                save_im = ensure_saveable_mode(out_im, fmt_clean)
                dst = out_dir / f"{src.stem}{out_ext}"
                save_im.save(dst, format=fmt_clean)
                outputs.append(str(dst))
                processed += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{src.name}: {exc}")

        extra_studio: dict[str, Any] = {
            "live_file": src.name,
            "live_index": idx + 1,
            "live_total": total,
        }
        if live_img is not None and studio_throttler.should_emit(idx, total):
            thumb = _make_live_thumb_data_url(live_img)
            if thumb:
                extra_studio["live_thumb"] = thumb

        jobs.update_progress(
            job_id,
            progress_offset + ((idx + 1) / max(1, total)) * progress_scale,
            message=f"Smart Studio {src.name} ({idx + 1}/{total})",
            extra_result=extra_studio,
        )

    result = {
        "processed": processed,
        "failed": failed,
        "output_dir": str(out_dir),
        "outputs": outputs[:200],
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed" if processed > 0 or failed == 0 else "failed",
            result=result,
            error="; ".join(errors[:3]) if processed == 0 and errors else None,
            message=f"Smart Studio processed {processed}/{total} image(s)",
        )
    return result


# ── IQE Runner ────────────────────────────────────────────────────────────────


def run_iqe_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    model_key = str(params.get("model_key", "restormer") or "restormer").strip().lower()
    tile_size = int(params.get("tile_size", 512))
    overlap = int(params.get("overlap", 32))
    preclean_strength = float(params.get("preclean_strength", 0.0))
    operation = str(params.get("operation", "copy") or "copy").strip().lower()
    dry_run = bool(params.get("dry_run", False))

    provider = create_provider(model_key)
    files = _resolve_input_files(params)
    total = len(files)
    processed = 0
    failed = 0
    outputs: list[str] = []
    errors: list[str] = []

    iqe_throttler = _LiveThumbThrottler(0.35)
    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": processed,
                "failed": failed,
                "output_dir": str(out_dir),
                "outputs": outputs,
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="IQE cancelled")
            return result

        live_iqe_img: Image.Image | None = None
        try:
            dst = out_dir / f"{src.stem}.png"
            if dry_run:
                if iqe_throttler.should_emit(idx, total):
                    with Image.open(src) as im:
                        live_iqe_img = im.convert("RGB")
                outputs.append(str(dst))
                processed += 1
            else:
                with Image.open(src) as im:
                    rgb = im.convert("RGB")
                    if preclean_strength > 0.0:
                        rgb = apply_preclean(rgb, strength=preclean_strength)
                    if tile_size > 0:
                        enhanced = tiled_enhance(
                            rgb,
                            tile_size=tile_size,
                            overlap=overlap,
                            enhancer=lambda crop: provider.enhance(crop, params),
                        )
                    else:
                        enhanced = provider.enhance(rgb, params)
                    live_iqe_img = enhanced
                    enhanced.save(dst, format="PNG")
                if operation == "move" and dst.resolve() != src.resolve():
                    try:
                        src.unlink()
                    except OSError:
                        pass
                outputs.append(str(dst))
                processed += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{src.name}: {exc}")

        extra_iqe: dict[str, Any] = {
            "live_file": src.name,
            "live_index": idx + 1,
            "live_total": total,
        }
        if live_iqe_img is not None and (dry_run or iqe_throttler.should_emit(idx, total)):
            thumb = _make_live_thumb_data_url(live_iqe_img)
            if thumb:
                extra_iqe["live_thumb"] = thumb

        jobs.update_progress(
            job_id,
            progress_offset + ((idx + 1) / max(1, total)) * progress_scale,
            message=f"Enhancing {src.name} ({idx + 1}/{total})",
            extra_result=extra_iqe,
        )

    result = {
        "processed": processed,
        "failed": failed,
        "model_key": model_key,
        "dry_run": dry_run,
        "operation": operation,
        "output_dir": str(out_dir),
        "runtime": provider.runtime_info(),
        "outputs": outputs[:200],
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed" if processed > 0 or failed == 0 else "failed",
            result=result,
            error="; ".join(errors[:3]) if processed == 0 and errors else None,
            message=f"Enhanced {processed}/{total} image(s)",
        )
    return result


# ── AI Classification Runner ──────────────────────────────────────────────────


def run_ai_classification_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
    *,
    progress_offset: float = 0.0,
    progress_scale: float = 1.0,
    finish_on_done: bool = True,
) -> dict[str, Any]:
    out_dir = Path(str(params["output_dir"]))
    mode = str(params.get("mode", "rules") or "rules").strip().lower()
    fallback = sanitize_folder_name(str(params.get("fallback_label", "unclassified")))
    operation = str(params.get("operation", "copy") or "copy").strip().lower()
    dry_run = bool(params.get("dry_run", False))

    files = _resolve_input_files(params)
    total = len(files)

    rules = parse_rule_lines(str(params.get("rules_text", ""))) if mode == "rules" else []
    excel_map: dict[str, str] = {}
    if mode == "excel":
        excel_path = str(params.get("excel_path", "")).strip()
        excel_sheet = str(params.get("excel_sheet_name", "")).strip()
        key_col = str(params.get("excel_key_col", "filename")).strip() or "filename"
        label_col = str(params.get("excel_label_col", "label")).strip() or "label"
        excel_map, _warns = _load_mapping_csv_or_excel(
            excel_path,
            sheet_name=excel_sheet,
            key_col=key_col,
            label_col=label_col,
        )

    scorer = None
    rtdetr_detector = None
    ai_labels: list[str] = []
    min_conf = float(params.get("min_confidence", 0.0))
    if mode == "ai":
        from domain.use_cases.vision_semantic.device_util import pick_torch_device
        from domain.use_cases.vision_semantic.siglip_scorer import SiglipScorer

        entry = get_model_entry("siglip")
        if entry is None:
            raise ValueError("SigLIP catalog entry missing")
        ai_labels = parse_ai_labels(str(params.get("ai_labels", "")))
        scorer = SiglipScorer(entry.model_id, pick_torch_device())
    elif mode == "rtdetr":
        inf_state, _effects = load_analysis_inference_state(
            {"object_detection"},
            resolve_onnx_classifier_path=check_onnx_model,
            resolve_onnx_classifier_hq_path=check_onnx_classifier_hq,
            get_models_base_dir=get_models_dir,
        )
        rtdetr_detector = inf_state.rtdetr_detector

    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    assignments: list[dict[str, str]] = []
    errors: list[str] = []

    for idx, src in enumerate(files):
        if jobs.is_cancelled(job_id):
            result = {
                "processed": len(assignments),
                "dry_run": dry_run,
                "counts_by_label": counts,
                "assignments": assignments[:200],
                "errors": errors,
            }
            if finish_on_done:
                jobs.finish_job(job_id, status="cancelled", result=result, message="Classification cancelled")
            return result

        try:
            if mode == "rules":
                raw_label = classify_by_rules(src.name, rules, fallback)
            elif mode == "excel":
                raw_label = resolve_label_from_excel_map(src.name, excel_map, fallback)
            elif mode == "ai" and scorer is not None:
                with Image.open(src) as im:
                    pil_rgb = im.convert("RGB")
                raw_label = choose_best_label(
                    pil_rgb,
                    scorer=scorer,
                    labels=ai_labels,
                    min_confidence=min_conf,
                ) or fallback
            elif mode == "rtdetr" and rtdetr_detector is not None:
                bgr = decode_bgr_from_path(src, apply_exif_orientation=True)
                if bgr is None:
                    raise ValueError("Could not decode image")
                h, w = bgr.shape[:2]
                thr = max(0.05, min(0.95, min_conf if min_conf > 0 else 0.35))
                dets = rtdetr_detector.detect(bgr, image_h=h, image_w=w, threshold=thr)
                if dets:
                    top = max(dets, key=lambda d: float(d.get("score") or d.get("confidence") or 0.0))
                    raw_label = str(top.get("class_name") or fallback)
                else:
                    raw_label = fallback
            else:
                raw_label = fallback

            safe_label = sanitize_folder_name(raw_label)
            target_dir = out_dir / safe_label
            if not dry_run:
                dst = unique_destination_path(target_dir, src.name)
                if operation == "move":
                    shutil.move(str(src), str(dst))
                else:
                    shutil.copy2(src, dst)
                target_str = str(dst)
            else:
                target_str = str(target_dir / src.name)

            counts[safe_label] = counts.get(safe_label, 0) + 1
            assignments.append({"file": src.name, "label": safe_label, "target": target_str})
        except Exception as exc:
            errors.append(f"{src.name}: {exc}")

        jobs.update_progress(
            job_id,
            progress_offset + ((idx + 1) / max(1, total)) * progress_scale,
            message=f"Classifying {src.name} ({idx + 1}/{total})",
        )

    result = {
        "processed": len(assignments),
        "dry_run": dry_run,
        "mode": mode,
        "output_dir": str(out_dir),
        "counts_by_label": counts,
        "assignments": assignments[:200],
        "errors": errors[:50],
    }
    if finish_on_done:
        jobs.finish_job(
            job_id,
            status="completed",
            result=result,
            message=f"Classified {len(assignments)}/{total} image(s) into {len(counts)} folder(s)",
        )
    return result


# ── Morph Studio Runner ───────────────────────────────────────────────────────


def _uniform_interior_grid(w: int, h: int, grid: int = 4) -> np.ndarray:
    xs = np.linspace(w * 0.2, w * 0.8, grid, dtype=np.float32)
    ys = np.linspace(h * 0.2, h * 0.8, grid, dtype=np.float32)
    pts = [[float(x), float(y)] for y in ys for x in xs]
    return np.asarray(pts, dtype=np.float32)


def _scale_points_to_size(
    pts_raw: list[list[float]] | None,
    src_wh: tuple[int, int] | None,
    dst_wh: tuple[int, int],
) -> np.ndarray | None:
    if not pts_raw or len(pts_raw) < 3:
        return None
    arr = np.asarray([[float(p[0]), float(p[1])] for p in pts_raw if len(p) >= 2], dtype=np.float32)
    if len(arr) < 3:
        return None
    dw, dh = max(1, int(dst_wh[0])), max(1, int(dst_wh[1]))
    if src_wh is not None and len(src_wh) >= 2 and src_wh[0] > 0 and src_wh[1] > 0:
        sw, sh = float(src_wh[0]), float(src_wh[1])
        if abs(sw - dw) > 0.5 or abs(sh - dh) > 0.5:
            arr[:, 0] *= dw / sw
            arr[:, 1] *= dh / sh
    arr[:, 0] = np.clip(arr[:, 0], 1.0, float(max(1, dw - 2)))
    arr[:, 1] = np.clip(arr[:, 1], 1.0, float(max(1, dh - 2)))
    return arr


def _normalize_morph_fit(
    fit_mode: str,
    img2: np.ndarray,
    target_size: tuple[int, int] | None,
) -> tuple[str, tuple[int, int] | None]:
    raw_fit = str(fit_mode or "match_a").strip().lower()
    if raw_fit == "match_b":
        eff_target = target_size if target_size is not None else (img2.shape[1], img2.shape[0])
        return "match_a", eff_target
    if raw_fit in ("match_a", "contain_pad", "cover_crop"):
        return raw_fit, target_size
    return "match_a", target_size


def _resolve_morph_landmarks(
    engine: MorphEngine,
    img1: np.ndarray,
    img2: np.ndarray,
    manual_points_a: list[list[float]] | None,
    manual_points_b: list[list[float]] | None,
    target_size: tuple[int, int] | None,
    fit_mode: str,
    *,
    manual_points_space: list[int] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]:
    norm_fit_mode, eff_target = _normalize_morph_fit(fit_mode, img2, target_size)
    h1, w1 = img1.shape[:2]
    h2, w2 = img2.shape[:2]
    src_space: tuple[int, int] | None = None
    if manual_points_space and len(manual_points_space) >= 2:
        src_space = (int(manual_points_space[0]), int(manual_points_space[1]))

    lm1 = _scale_points_to_size(manual_points_a, src_space, (w1, h1))
    lm2 = _scale_points_to_size(manual_points_b, src_space, (w2, h2))

    if lm1 is None or lm2 is None:
        try:
            det1 = engine.get_landmarks(img1, include_boundary=False)
        except Exception:
            det1 = None
        try:
            det2 = engine.get_landmarks(img2, include_boundary=False)
        except Exception:
            det2 = None
        if det1 is not None and len(det1) >= 3 and det2 is not None and len(det2) >= 3:
            lm1, lm2 = det1, det2
        else:
            lm1 = _uniform_interior_grid(w1, h1)
            lm2 = _uniform_interior_grid(w2, h2)

    norm1, norm2, pts1, pts2 = engine.normalize_pair(
        img1, img2, lm1, lm2, target_size=eff_target, fit_mode=norm_fit_mode
    )
    return norm1, norm2, pts1, pts2, norm_fit_mode


def detect_morph_landmarks(params: dict[str, Any]) -> dict[str, Any]:
    src_a = Path(str(params.get("source_a") or "").strip())
    src_b = Path(str(params.get("source_b") or "").strip())
    if not src_a.is_file() or not src_b.is_file():
        raise FileNotFoundError("Source A or Source B image does not exist.")
    img1 = imread_unicode(src_a)
    img2 = imread_unicode(src_b)
    if img1 is None or img2 is None:
        raise ValueError("Failed to read one or both morph source images.")

    engine_name = str(params.get("engine", "auto") or "auto").strip().lower()
    fit_mode = str(params.get("fit_mode", "match_a") or "match_a").strip().lower()
    tw = int(params.get("target_width", 0) or 0)
    th = int(params.get("target_height", 0) or 0)
    max_edge = max(64, int(params.get("max_edge", 512) or 512))
    target_size = (tw, th) if tw > 0 and th > 0 else None

    engine_obj = MorphEngine(engine_name)
    norm1, norm2, pts1, pts2, _ = _resolve_morph_landmarks(
        engine_obj, img1, img2, None, None, target_size, fit_mode
    )

    h, w = norm1.shape[:2]
    longest = max(h, w)
    if longest > max_edge:
        scale = max_edge / float(longest)
        nw = max(16, int(round(w * scale)))
        nh = max(16, int(round(h * scale)))
        norm1 = cv2.resize(norm1, (nw, nh), interpolation=cv2.INTER_AREA)
        norm2 = cv2.resize(norm2, (nw, nh), interpolation=cv2.INTER_AREA)
        pts1 = pts1 * scale
        pts2 = pts2 * scale
        w, h = nw, nh

    # Strip the 8 canonical boundary anchors from tail so UI shows editable interior pins
    if len(pts1) > 8:
        pts1 = pts1[:-8]
    if len(pts2) > 8:
        pts2 = pts2[:-8]

    return {
        "width": int(w),
        "height": int(h),
        "engine": str(engine_obj.engine_name),
        "image_a_data_url": _to_png_data_url_bytes(bgr_to_preview_bytes(norm1, ".png")),
        "image_b_data_url": _to_png_data_url_bytes(bgr_to_preview_bytes(norm2, ".png")),
        "points_a": [[round(float(x), 1), round(float(y), 1)] for x, y in pts1],
        "points_b": [[round(float(x), 1), round(float(y), 1)] for x, y in pts2],
    }


def preview_morph_frame(params: dict[str, Any]) -> dict[str, Any]:
    src_a = Path(str(params.get("source_a") or "").strip())
    src_b = Path(str(params.get("source_b") or "").strip())
    if not src_a.is_file() or not src_b.is_file():
        raise FileNotFoundError("Source A or Source B image does not exist.")
    img1 = imread_unicode(src_a)
    img2 = imread_unicode(src_b)
    if img1 is None or img2 is None:
        raise ValueError("Failed to read one or both morph source images.")

    engine_name = str(params.get("engine", "auto") or "auto").strip().lower()
    fit_mode = str(params.get("fit_mode", "match_a") or "match_a").strip().lower()
    easing = str(params.get("easing", "linear") or "linear").strip().lower()
    apply_easing = bool(params.get("apply_easing", False))
    align = bool(params.get("align", False))
    use_poisson = bool(params.get("use_poisson", False))
    alpha = max(0.0, min(1.0, float(params.get("alpha", 0.5))))
    max_edge = max(64, int(params.get("max_edge", 512) or 512))
    manual_a = params.get("manual_points_a")
    manual_b = params.get("manual_points_b")
    manual_space = params.get("manual_points_space")

    # Downscale images for snappy interactive preview while respecting manual coordinate space
    img1_s = _downscale_bgr(img1, max_edge=max_edge)
    img2_s = _downscale_bgr(img2, max_edge=max_edge)

    engine_obj = MorphEngine(engine_name)
    norm1, norm2, pts1, pts2, norm_fit = _resolve_morph_landmarks(
        engine_obj,
        img1_s,
        img2_s,
        manual_a,
        manual_b,
        None,
        fit_mode,
        manual_points_space=manual_space,
    )
    if align:
        norm1, norm2, pts1, pts2 = engine_obj.align_images(norm1, norm2, pts1, pts2)

    if apply_easing:
        from domain.morph.alpha_blender import ease_in, ease_linear, ease_out, ease_sigmoid

        e_norm = easing.replace("_", "-")
        if e_norm == "sigmoid":
            eff_alpha = float(ease_sigmoid(alpha))
        elif e_norm == "ease-in":
            eff_alpha = float(ease_in(alpha))
        elif e_norm == "ease-out":
            eff_alpha = float(ease_out(alpha))
        else:
            eff_alpha = float(ease_linear(alpha))
    else:
        eff_alpha = alpha

    frame = engine_obj.generate_morph_frame(
        norm1,
        norm2,
        eff_alpha,
        lm1=pts1,
        lm2=pts2,
        use_poisson=use_poisson,
        fit_mode=norm_fit,
    )
    h, w = frame.shape[:2]
    return {
        "frame_data_url": _to_png_data_url_bytes(bgr_to_preview_bytes(frame, ".png")),
        "width": int(w),
        "height": int(h),
        "alpha": round(eff_alpha, 4),
        "point_count": int(len(pts1)),
    }


def run_morph_job(
    jobs: JobManager,
    job_id: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    src_a = Path(str(params["source_a"]))
    src_b = Path(str(params["source_b"]))
    out_dir = Path(str(params["output_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)

    mode = str(params.get("mode", "static") or "static").strip().lower()
    if mode not in ("static", "dynamic"):
        mode = "static"
    out_fmt = str(params.get("output_format", "png" if mode == "static" else "mp4") or "png").strip().lower()
    steps = max(2, int(params.get("steps", 5)))
    fps = max(1, int(params.get("fps", 25)))
    duration_ms = max(100, int(params.get("duration_ms", 1000)))
    ping_pong = bool(params.get("ping_pong", False))
    gif_loop = max(0, int(params.get("gif_loop", 0)))
    engine_name = str(params.get("engine", "auto") or "auto").strip().lower()
    align = bool(params.get("align", False))
    easing = str(params.get("easing", "linear") or "linear")
    fit_mode = str(params.get("fit_mode", "match_a") or "match_a")
    tw = int(params.get("target_width", 0) or 0)
    th = int(params.get("target_height", 0) or 0)
    target_size = (tw, th) if tw > 0 and th > 0 else None
    use_poisson = bool(params.get("use_poisson", False))
    manual_a = params.get("manual_points_a")
    manual_b = params.get("manual_points_b")
    manual_space = params.get("manual_points_space")

    img1 = imread_unicode(src_a)
    img2 = imread_unicode(src_b)
    if img1 is None or img2 is None:
        err = "Failed to read one or both morph source images."
        jobs.finish_job(job_id, status="failed", error=err, message=err)
        return {"processed": 0, "outputs": [], "errors": [err]}

    engine = MorphEngine(engine_name)
    norm1, norm2, pts1, pts2, norm_fit = _resolve_morph_landmarks(
        engine,
        img1,
        img2,
        manual_a,
        manual_b,
        target_size,
        fit_mode,
        manual_points_space=manual_space,
    )
    if align:
        norm1, norm2, pts1, pts2 = engine.align_images(norm1, norm2, pts1, pts2)

    triangles = calculate_delaunay_triangles(get_mean_landmarks(pts1, pts2))
    meta_path = out_dir / "morph_metadata.json"

    if mode == "dynamic":
        one_way = max(2, int(round((duration_ms / 1000.0) * fps)))
        total_frames = one_way * 2 if ping_pong else one_way
        h, w = norm1.shape[:2]
        even_w = max(2, w - (w % 2))
        even_h = max(2, h - (h % 2))
        is_gif = out_fmt == "gif"
        output_file = str(out_dir / ("dynamic_morph.gif" if is_gif else "dynamic_morph.mp4"))
        writer = None
        frames_rgb: list[Image.Image] = []
        frame_timing: list[dict[str, Any]] = []

        try:
            if not is_gif:
                writer = cv2.VideoWriter(
                    output_file,
                    cv2.VideoWriter.fourcc(*"mp4v"),  # type: ignore[attr-defined]
                    float(fps),
                    (even_w, even_h),
                )
                if not writer.isOpened():
                    raise RuntimeError("Failed to initialize MP4 VideoWriter (mp4v codec unavailable).")

            for i in range(total_frames):
                if jobs.is_cancelled(job_id):
                    result = {
                        "mode": "dynamic",
                        "output_format": out_fmt,
                        "processed": i,
                        "output_dir": str(out_dir),
                        "outputs": [],
                    }
                    jobs.finish_job(job_id, status="cancelled", result=result, message="Morph cancelled")
                    return result

                if ping_pong:
                    alpha = (
                        get_alpha(i, one_way, easing=easing)
                        if i < one_way
                        else 1.0 - get_alpha(i - one_way, one_way, easing=easing)
                    )
                else:
                    alpha = get_alpha(i, total_frames, easing=easing)

                frame = engine.generate_morph_frame(
                    norm1,
                    norm2,
                    alpha,
                    lm1=pts1,
                    lm2=pts2,
                    triangles=triangles,
                    use_poisson=use_poisson,
                    fit_mode=norm_fit,
                )
                if is_gif:
                    frames_rgb.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
                else:
                    assert writer is not None
                    if frame.shape[1] != even_w or frame.shape[0] != even_h:
                        frame = cv2.resize(frame, (even_w, even_h), interpolation=cv2.INTER_AREA)
                    writer.write(frame)

                frame_timing.append(
                    {"frame": i, "time_ms": round((i / float(fps)) * 1000.0, 2), "alpha": round(float(alpha), 4)}
                )
                jobs.update_progress(
                    job_id,
                    (i + 1) / max(1, total_frames),
                    message=f"Rendering dynamic morph frame {i + 1}/{total_frames} (α={alpha:.2f})",
                )
        finally:
            if writer is not None:
                writer.release()

        if is_gif and frames_rgb:
            frame_dur = max(10, int(round(1000.0 / float(fps))))
            frames_rgb[0].save(
                output_file,
                save_all=True,
                append_images=frames_rgb[1:],
                duration=frame_dur,
                loop=gif_loop,
                optimize=False,
            )

        write_metadata(
            str(meta_path),
            {
                "type": "dynamic",
                "format": out_fmt,
                "engine": engine.engine_name,
                "fit_mode": fit_mode,
                "source_A": src_a.name,
                "source_B": src_b.name,
                "fps": fps,
                "duration_ms": duration_ms,
                "total_frames": total_frames,
                "ping_pong": ping_pong,
                "easing": easing,
                "aligned": align,
                "use_poisson": use_poisson,
                "frame_timing": frame_timing,
            },
        )
        result = {
            "mode": "dynamic",
            "output_format": out_fmt,
            "processed": total_frames,
            "output_dir": str(out_dir),
            "output_file": output_file,
            "outputs": [output_file],
            "metadata_path": str(meta_path),
            "easing": easing,
        }
        jobs.finish_job(
            job_id,
            status="completed",
            result=result,
            message=f"Generated dynamic morph ({out_fmt.upper()}, {total_frames} frames)",
        )
        return result

    # Static PNG sequence mode
    outputs: list[str] = []
    frames_meta: list[dict[str, Any]] = []
    alphas: list[float] = []

    for i in range(steps):
        if jobs.is_cancelled(job_id):
            result = {
                "mode": "static",
                "output_format": "png",
                "processed": len(outputs),
                "output_dir": str(out_dir),
                "outputs": outputs,
            }
            jobs.finish_job(job_id, status="cancelled", result=result, message="Morph cancelled")
            return result

        alpha = get_alpha(i, steps, easing=easing)
        frame = engine.generate_morph_frame(
            norm1,
            norm2,
            alpha,
            lm1=pts1,
            lm2=pts2,
            triangles=triangles,
            use_poisson=use_poisson,
            fit_mode=norm_fit,
        )
        filename = f"morph_{i:03d}.png"
        dst = out_dir / filename
        imwrite_unicode(dst, frame)
        outputs.append(str(dst))
        alphas.append(float(alpha))
        frames_meta.append({"index": i, "alpha": round(float(alpha), 4), "filename": filename})

        jobs.update_progress(
            job_id,
            (i + 1) / steps,
            message=f"Rendering morph frame {i + 1}/{steps} (α={alpha:.2f})",
        )

    write_metadata(
        str(meta_path),
        {
            "type": "static",
            "format": "png",
            "engine": engine.engine_name,
            "fit_mode": fit_mode,
            "source_A": src_a.name,
            "source_B": src_b.name,
            "steps": steps,
            "easing": easing,
            "aligned": align,
            "use_poisson": use_poisson,
            "alpha_values": alphas,
            "frames": frames_meta,
        },
    )
    result = {
        "mode": "static",
        "output_format": "png",
        "processed": len(outputs),
        "output_dir": str(out_dir),
        "output_file": "",
        "outputs": outputs,
        "metadata_path": str(meta_path),
        "easing": easing,
    }
    jobs.finish_job(
        job_id,
        status="completed",
        result=result,
        message=f"Generated {len(outputs)} morph frame(s)",
    )
    return result


# ── Live Optical Previews (Editor & Smart Studio) ─────────────────────────────


def _resolve_preview_source(image_path: str | None, input_dir: str | None) -> Path:
    if image_path:
        p = Path(str(image_path).strip())
        if p.is_file():
            return p
    if input_dir:
        d = Path(str(input_dir).strip())
        if d.is_dir():
            files = list_supported_image_files(d)
            if files:
                return files[0]
    raise FileNotFoundError("No valid preview image found (provide image_path or populated input_dir).")


def _downscale_bgr(bgr: np.ndarray, max_edge: int = 960) -> np.ndarray:
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_edge or max_edge <= 0:
        return bgr
    scale = max_edge / float(longest)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)


def _downscale_pil(im: Image.Image, max_edge: int = 960) -> Image.Image:
    w, h = im.size
    longest = max(w, h)
    if longest <= max_edge or max_edge <= 0:
        return im
    scale = max_edge / float(longest)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


def _bgr_optical_stats(bgr: np.ndarray) -> dict[str, float]:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    l_star = lab[:, :, 0] * (100.0 / 255.0)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    return {
        "mean_l_star": round(float(np.mean(l_star)), 3),
        "rms_contrast": round(float(np.std(gray)), 4),
    }


def _to_png_data_url_bytes(png_bytes: bytes) -> str:
    return f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}"


def preview_editor_image(params: dict[str, Any]) -> dict[str, Any]:
    src = _resolve_preview_source(params.get("image_path"), params.get("input_dir"))
    max_edge = int(params.get("max_edge", 960) or 960)
    raw_bgr = decode_bgr_from_path(src)
    if raw_bgr is None:
        raise ValueError(f"Could not decode preview image: {src}")

    before_bgr = _downscale_bgr(raw_bgr, max_edge=max_edge)
    before_stats = _bgr_optical_stats(before_bgr)

    # Single-image LAB stats for auto_lum / auto_rms preview
    lab = cv2.cvtColor(before_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    l_star = lab[:, :, 0] * (100.0 / 255.0)
    global_l_mean = float(np.mean(l_star))
    global_l_std = float(np.std(l_star))

    out_bgr = _apply_editor_transforms_to_bgr(
        before_bgr,
        params,
        mean_amp=None,
        global_l_mean=global_l_mean,
        global_l_std=global_l_std,
    )

    after_stats = _bgr_optical_stats(out_bgr)
    h, w = out_bgr.shape[:2]

    return {
        "source_file": str(src),
        "width": int(w),
        "height": int(h),
        "before_data_url": _to_png_data_url_bytes(bgr_to_preview_bytes(before_bgr, ".png")),
        "after_data_url": _to_png_data_url_bytes(bgr_to_preview_bytes(out_bgr, ".png")),
        "before_stats": before_stats,
        "after_stats": after_stats,
    }


def save_editor_single_image(params: dict[str, Any]) -> dict[str, Any]:
    src = _resolve_preview_source(params.get("image_path"), params.get("input_dir"))
    out_dir = Path(str(params.get("output_dir") or "").strip())
    if not str(out_dir):
        raise ValueError("Output directory is required.")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_bgr = decode_bgr_from_path(src)
    if raw_bgr is None:
        raise ValueError(f"Could not decode image: {src}")

    lab = cv2.cvtColor(raw_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    l_star = lab[:, :, 0] * (100.0 / 255.0)
    out_bgr = _apply_editor_transforms_to_bgr(
        raw_bgr,
        params,
        mean_amp=None,
        global_l_mean=float(np.mean(l_star)),
        global_l_std=float(np.std(l_star)),
    )
    use_pipeline = bool(params.get("use_pipeline", False)) and bool(params.get("pipeline_steps"))
    use_lossless_sf = (
        not use_pipeline
        and bool(params.get("do_sf"))
        and int(params.get("sf_batch_mode", 0)) in (1, 2, 3, 4)
    )
    dst = out_dir / src.name
    ok = encode_sf_lossless_to_path(out_bgr, dst) if use_lossless_sf else encode_bgr_to_path(out_bgr, dst)
    if not ok:
        raise OSError("Failed to encode output image")
    if use_lossless_sf and dst.suffix.lower() in {".jpg", ".jpeg"}:
        dst = dst.with_suffix(".png")
    return {"ok": True, "output_path": str(dst), "output_dir": str(out_dir)}


def preview_iqe_image(params: dict[str, Any]) -> dict[str, Any]:
    src = _resolve_preview_source(params.get("image_path"), params.get("input_dir"))
    max_edge = int(params.get("max_edge", 512) or 512)
    model_key = str(params.get("model_key", "restormer") or "restormer").strip().lower()
    tile_size = int(params.get("tile_size", 512) or 0)
    overlap = int(params.get("overlap", 32) or 0)
    preclean_strength = float(params.get("preclean_strength", 0.0) or 0.0)

    provider = create_provider(model_key)
    with Image.open(src) as im:
        im.load()
        before_im = _downscale_pil(im.convert("RGB"), max_edge=max_edge)
    work_im = apply_preclean(before_im, strength=preclean_strength) if preclean_strength > 0.0 else before_im
    if tile_size > 0:
        after_im = tiled_enhance(
            work_im,
            tile_size=tile_size,
            overlap=overlap,
            enhancer=lambda crop: provider.enhance(crop, params),
        )
    else:
        after_im = provider.enhance(work_im, params)

    b_buf = io.BytesIO()
    before_im.save(b_buf, format="PNG")
    a_buf = io.BytesIO()
    after_im.save(a_buf, format="PNG")
    return {
        "source_file": str(src),
        "before_width": int(before_im.size[0]),
        "before_height": int(before_im.size[1]),
        "after_width": int(after_im.size[0]),
        "after_height": int(after_im.size[1]),
        "before_data_url": _to_png_data_url_bytes(b_buf.getvalue()),
        "after_data_url": _to_png_data_url_bytes(a_buf.getvalue()),
        "runtime": provider.runtime_info(),
    }


_STUDIO_ALPHA_CACHE_LOCK = threading.Lock()
_STUDIO_ALPHA_CACHE: OrderedDict[tuple[str, str, str], np.ndarray] = OrderedDict()
_STUDIO_ALPHA_CACHE_MAX = 6


def _get_or_compute_studio_alpha(
    image: Image.Image,
    *,
    bg_model_key: str,
    device_pref: str,
) -> tuple[np.ndarray, bool]:
    """Return cached raw background alpha matte for live interactive previews."""
    rgb_bytes = image.convert("RGB").tobytes()
    digest = hashlib.sha1(rgb_bytes, usedforsecurity=False).hexdigest()
    cache_key = (digest, bg_model_key, device_pref)
    with _STUDIO_ALPHA_CACHE_LOCK:
        cached = _STUDIO_ALPHA_CACHE.get(cache_key)
        if cached is not None:
            _STUDIO_ALPHA_CACHE.move_to_end(cache_key)
            return cached, True

    alpha_u8 = compute_raw_bg_alpha(
        image,
        model_key=bg_model_key,
        device_pref=device_pref,
    )
    with _STUDIO_ALPHA_CACHE_LOCK:
        _STUDIO_ALPHA_CACHE[cache_key] = alpha_u8
        _STUDIO_ALPHA_CACHE.move_to_end(cache_key)
        while len(_STUDIO_ALPHA_CACHE) > _STUDIO_ALPHA_CACHE_MAX:
            _STUDIO_ALPHA_CACHE.popitem(last=False)
    return alpha_u8, False


def preview_smart_studio_image(params: dict[str, Any]) -> dict[str, Any]:
    src = _resolve_preview_source(params.get("image_path"), params.get("input_dir"))
    max_edge = int(params.get("max_edge", 840) or 840)
    with Image.open(src) as im:
        im.load()
        before_im = _downscale_pil(im.copy(), max_edge=max_edge)

    device_pref = str(params.get("device", "auto") or "auto")
    current = before_im.copy()
    inpainted_data_url: str | None = None
    bg_cache_hit = False

    # Stage 1: Magic Eraser / Inpainting (also returned separately for live MaskBrushCanvas)
    mask_bytes = _decode_mask_data_url(params.get("mask_data_url"))
    if bool(params.get("enable_inpaint", False)) and mask_bytes:
        current = inpaint_image_with_mask(
            current,
            mask_bytes,
            mode=str(params.get("inpaint_mode", "opencv_telea") or "opencv_telea"),
            radius=int(params.get("inpaint_radius", 5) or 5),
            device_pref=device_pref,
        )
        inp_buf = io.BytesIO()
        current.save(inp_buf, format="PNG")
        inpainted_data_url = _to_png_data_url_bytes(inp_buf.getvalue())

    # Stage 2: AI Background Removal (cached raw matte -> instant erode/feather/canvas updates)
    if bool(params.get("enable_bg_remove", True)):
        bg_model_key = str(params.get("bg_model_key", "birefnet_general") or "birefnet_general")
        raw_alpha, bg_cache_hit = _get_or_compute_studio_alpha(
            current,
            bg_model_key=bg_model_key,
            device_pref=device_pref,
        )
        current = apply_alpha_matte_rgba(
            current,
            raw_alpha,
            alpha_erode_px=int(params.get("alpha_erode_px", 0) or 0),
            alpha_feather_px=int(params.get("alpha_feather_px", 0) or 0),
        )

    # Stage 2b: Depth-guided Bokeh Blur (optional, Depth Anything V2)
    if bool(params.get("enable_depth_blur", False)):
        dmap = compute_studio_depth_map(current, device_pref=device_pref)
        current = apply_studio_depth_blur(
            current,
            focus_threshold=float(params.get("depth_focus_threshold", 0.45) or 0.45),
            blur_strength=float(params.get("depth_blur_strength", 12.0) or 12.0),
            invert_focus=bool(params.get("depth_invert_focus", False)),
            depth_map=dmap,
        )

    # Stage 3: Smart Crop & Canvas Fit
    if bool(params.get("enable_canvas_fit", True)):
        current = smart_crop_and_fit_canvas(
            current,
            auto_crop=bool(params.get("auto_crop", True)),
            alpha_threshold=int(params.get("alpha_threshold", 10) or 10),
            canvas_width=int(params.get("canvas_width", 1000) or 1000),
            canvas_height=int(params.get("canvas_height", 1000) or 1000),
            fill_ratio_pct=int(params.get("fill_ratio_pct", 80) or 80),
            alignment=str(params.get("alignment", "center") or "center"),
            bg_mode=str(params.get("bg_mode", "solid") or "solid"),
            bg_color_hex=str(params.get("bg_color_hex", "#FFFFFF") or "#FFFFFF"),
            bg_image_path=str(params.get("bg_image_path", "") or ""),
        )

    after_im = current
    b_buf = io.BytesIO()
    before_im.save(b_buf, format="PNG")
    a_buf = io.BytesIO()
    after_im.save(a_buf, format="PNG")

    return {
        "source_file": str(src),
        "before_width": int(before_im.size[0]),
        "before_height": int(before_im.size[1]),
        "after_width": int(after_im.size[0]),
        "after_height": int(after_im.size[1]),
        "before_data_url": _to_png_data_url_bytes(b_buf.getvalue()),
        "after_data_url": _to_png_data_url_bytes(a_buf.getvalue()),
        "inpainted_data_url": inpainted_data_url,
        "bg_cache_hit": bg_cache_hit,
    }
