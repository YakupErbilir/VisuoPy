"""FastAPI + WebSocket sidecar exposing YERB Suite domain and application logic.

Binds strictly to loopback (default ``127.0.0.1:8765``) for the Tauri v2 + React UI.
Contains zero Qt imports.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import platform
import tempfile
import zipfile
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, cast

from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from application.services.calculator_service import CalculatorService
from application.services.config_paths_service import (
    get_config_dir,
    get_logs_dir,
    get_profiles_dir,
    get_scenarios_dir,
)
from application.services.model_cache_service import (
    clear_hf_model_cache,
    preload_hf_models,
)
from application.services.settings_service import (
    create_backup_archive,
    restore_backup_archive,
)
from backend_api.batch_runners import (
    ANALYZER_AI_METRICS,
    browse_directory,
    detect_morph_landmarks,
    execute_hash_duplicate_action,
    generate_renamer_excel_template,
    inspect_directory,
    inspect_excel_workbook,
    open_path_in_explorer,
    preview_editor_image,
    preview_iqe_image,
    preview_morph_frame,
    preview_smart_studio_image,
    run_ai_classification_job,
    run_analyzer_job,
    run_editor_job,
    run_hash_job,
    run_iqe_job,
    run_morph_job,
    run_renamer_job,
    run_resizer_job,
    run_scenario_job,
    run_smart_studio_job,
    save_editor_single_image,
    undo_renamer_batch,
)
from backend_api.job_manager import TERMINAL_STATUSES, JobManager
from backend_api.log_store import LogLevel, LogStore
from backend_api.profile_routes import (
    record_job_completion_in_profile,
    register_profile_and_about_routes,
)
from backend_api.python_lab import (
    BUILTIN_PYTHON_TEMPLATES,
    delete_saved_script,
    get_python_lab_status,
    list_saved_scripts,
    run_python_lab_job,
    upsert_saved_script,
)
from domain.use_cases.model_catalog import (
    check_feature_model_readiness,
    get_model_catalog_with_status,
    get_model_entry,
    get_panel_model_requirements,
    list_model_catalog,
)
from domain.use_cases.scenario_validation import validate_scenario_steps
from infrastructure.hardware.display_probe import DisplayProbe
from infrastructure.hardware.input_lag_estimator import InputLagEstimator
from utils.config_manager import ConfigManager, resolve_hf_cache_dir

_DEFAULT_CORS_ORIGINS: list[str] = [
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:5173",
    "tauri://localhost",
    "http://tauri.localhost",
]

_API_VERSION = "0.1.0"


# ── Pydantic Request Models ───────────────────────────────────────────────────


class ModelDownloadRequest(BaseModel):
    keys: list[str] = Field(min_length=1)


class ScenarioValidateRequest(BaseModel):
    steps: list[dict[str, Any]]
    in_dir: str | None = None
    out_dir: str | None = None


class PythonScriptSaveRequest(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    category: str = "custom"
    tags: list[str] | str = Field(default_factory=list)
    code: str = Field(min_length=1)


class PythonLabRunRequest(BaseModel):
    code: str = Field(min_length=1)
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    timeout_sec: int = Field(default=300, ge=10, le=3600)
    script_name: str = ""


def _is_loopback_host(host: str) -> bool:
    return (host or "").strip().lower() in {"127.0.0.1", "localhost", "::1"}


class PpdRequest(BaseModel):
    screen_width_px: int = Field(gt=0)
    screen_width_cm: float = Field(gt=0)
    distance_cm: float = Field(gt=0)


class FrameInfoRequest(BaseModel):
    refresh_rate_hz: float = Field(gt=0)
    desired_duration_ms: float | None = Field(default=None, ge=0)


class LagEstimateRequest(BaseModel):
    vsync: bool = True
    dual_monitor: bool = False
    dwm_enabled: bool = True
    usb_polling_hz: int = Field(default=125, gt=0)
    refresh_rate_hz: float | None = Field(default=None, gt=0)


class SettingsUpdateRequest(BaseModel):
    ui: dict[str, Any] | None = None
    last_folder: str | None = None
    window: dict[str, Any] | None = None
    max_recent_files: int | None = Field(default=None, ge=1, le=100)
    preferences: dict[str, Any] | None = None


class ConfigImportRequest(BaseModel):
    config: dict[str, Any]


class RestoreBackupRequest(BaseModel):
    zip_base64: str = Field(min_length=1)


class PresetSaveRequest(BaseModel):
    name: str = Field(min_length=1)
    params: dict[str, Any]


class OpenFolderRequest(BaseModel):
    path: str = Field(min_length=1)


class ResizerJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    format: str = "PNG"
    quality: int = Field(default=92, ge=1, le=100)
    size_mode: Literal["pixels", "ratio"] = "pixels"
    width: int = Field(default=512, ge=1)
    height: int = Field(default=512, ge=1)
    ratio: float = Field(default=100.0, gt=0)
    resize_method: Literal["crop", "stretch"] = "crop"
    vert_to_hor: bool = False
    hor_to_vert: bool = False
    rotate_deg: float = 0.0


class RenamerJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    mode: Literal["rules", "excel"] = "rules"
    rules: list[dict[str, Any]] = Field(default_factory=list)
    separator: str = "_"
    exts: list[str] | None = None
    excel_path: str = ""
    excel_sheet_name: str = ""
    excel_old_col: str = "old_name"
    excel_new_col: str = "new_name"
    dry_run: bool = True


class RenamerUndoRequest(BaseModel):
    pairs: list[dict[str, str]] = Field(min_length=1)


class RenamerTemplateRequest(BaseModel):
    input_dir: str = Field(min_length=1)
    output_path: str = ""


class EditorJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    do_lum: bool = False
    auto_lum: bool = False
    lum_val: float = 50.0
    do_rms: bool = False
    auto_rms: bool = False
    rms_val: float = 15.0
    do_sat: bool = False
    sat_val: float = 1.0
    do_rgb: bool = False
    r_val: int = 0
    g_val: int = 0
    b_val: int = 0
    do_gamma: bool = False
    gamma_val: float = 1.0
    do_grayscale: bool = False
    do_padding: bool = False
    pad_width: int = 1024
    pad_height: int = 1024
    pad_color: list[int] = Field(default_factory=lambda: [128, 128, 128])
    do_sf: bool = False
    sf_batch_mode: int = 0
    sf_ppd: float = 30.0
    sf_low_cpd: float = 1.0
    sf_high_cpd: float = 4.0
    sf_screen_w_px: int = 1920
    sf_screen_w_cm: float = 52.7
    sf_view_dist_cm: float = 57.0
    sf_cutoff_cpd: float = 6.0
    sf_cutoff_high_cpd: float = 18.0
    sf_order: int = Field(default=4, ge=1, le=8)
    do_blur_sharpen: bool = False
    blur_sharpen_val: float = 0.0
    use_pipeline: bool = False
    pipeline_steps: list[dict[str, Any]] = Field(default_factory=list)
    do_noise: bool = False
    noise_type: str = "gaussian"
    noise_intensity: float = 10.0
    do_gabor: bool = False
    gabor_theta: float = 0.0
    gabor_freq: float = 0.15
    do_dog: bool = False
    dog_sigma1: float = 1.0
    dog_sigma2: float = 2.0
    do_csf: bool = False
    csf_peak: float = 4.0
    do_weber: bool = False
    weber_i0: float = 10.0
    do_michelson: bool = False
    michelson_window: int = 10
    do_chromatic: bool = False
    chrom_temp: float = 6500.0
    do_simultaneous: bool = False
    sim_radius: int = 10
    do_lms: bool = False
    lms_channel: int = 0


class AnalyzerJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    metrics: list[str] = Field(
        default_factory=lambda: [
            "mean_luminance",
            "rms_contrast",
            "sf_slope",
            "laplacian_var",
        ]
    )
    siglip_scene_labels: list[str] | None = None
    florence_spatial_mode: Literal["od", "dense_region"] = "od"
    grounding_queries: list[str] | None = None
    grounding_threshold: float = Field(default=0.30, ge=0.05, le=0.95)
    save_spatial_overlays: bool = True
    save_visual_maps: bool = True
    dinov2_cluster_threshold: float = Field(default=0.78, ge=0.30, le=0.99)
    apply_exif_orientation: bool = True
    max_edge: int = Field(default=0, ge=0, le=8192)
    image_ppd: float = Field(default=30.0, gt=0.5, le=300.0)
    detection_threshold: float = Field(default=0.35, ge=0.05, le=0.95)
    export_format: Literal["csv", "xlsx", "both"] = "both"


class HashJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    use_phash: bool = False
    phash_threshold: int = Field(default=6, ge=0, le=24)


class HashActionRequest(BaseModel):
    action: Literal["move", "delete"]
    file_paths: list[str] = Field(min_length=1)
    destination_dir: str = ""


class ScenarioRunRequest(BaseModel):
    steps: list[dict[str, Any]]
    input_dir: str = Field(min_length=1)
    output_dir: str = Field(min_length=1)
    stop_on_error: bool | None = None


class SmartStudioJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    enable_bg_remove: bool = True
    bg_model_key: str = "birefnet_general"
    alpha_erode_px: int = Field(default=0, ge=0, le=20)
    alpha_feather_px: int = Field(default=0, ge=0, le=20)
    enable_depth_blur: bool = False
    depth_focus_threshold: float = Field(default=0.45, ge=0.05, le=0.95)
    depth_blur_strength: float = Field(default=12.0, ge=1.0, le=40.0)
    depth_invert_focus: bool = False
    enable_inpaint: bool = False
    inpaint_mode: str = "opencv_telea"
    inpaint_radius: int = Field(default=5, ge=1, le=25)
    mask_data_url: str | None = None
    enable_canvas_fit: bool = True
    auto_crop: bool = True
    alpha_threshold: int = Field(default=10, ge=0, le=255)
    canvas_width: int = Field(default=1000, ge=16)
    canvas_height: int = Field(default=1000, ge=16)
    fill_ratio_pct: int = Field(default=80, ge=10, le=100)
    alignment: str = "center"
    bg_mode: str = "solid"
    bg_color_hex: str = "#FFFFFF"
    bg_image_path: str = ""
    output_format: str = "PNG"
    device: str = "auto"


class IqeJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    model_key: str = "restormer"
    restormer_task: Literal["denoise", "deblur"] = "denoise"
    tile_size: int = Field(default=512, ge=0, le=2048)
    overlap: int = Field(default=32, ge=0, le=256)
    preclean_strength: float = Field(default=0.0, ge=0.0, le=1.0)
    upscale_factor: int = Field(default=2, ge=1, le=4)
    denoise_strength: float = Field(default=0.35, ge=0.0, le=1.0)
    deblur_strength: float = Field(default=0.4, ge=0.0, le=1.0)
    device: str = "auto"
    operation: Literal["copy", "move"] = "copy"
    dry_run: bool = False


class IqePreviewRequest(BaseModel):
    image_path: str | None = None
    input_dir: str | None = None
    max_edge: int = Field(default=512, ge=64, le=1536)
    model_key: str = "restormer"
    restormer_task: Literal["denoise", "deblur"] = "denoise"
    tile_size: int = Field(default=512, ge=0, le=2048)
    overlap: int = Field(default=32, ge=0, le=256)
    preclean_strength: float = Field(default=0.0, ge=0.0, le=1.0)
    upscale_factor: int = Field(default=2, ge=1, le=4)
    denoise_strength: float = Field(default=0.35, ge=0.0, le=1.0)
    deblur_strength: float = Field(default=0.4, ge=0.0, le=1.0)
    device: str = "auto"


class AiClassificationJobRequest(BaseModel):
    input_dir: str = ""
    single_file: str | None = None
    output_dir: str = Field(min_length=1)
    mode: Literal["rules", "excel", "ai", "rtdetr"] = "rules"
    rules_text: str = ""
    excel_path: str = ""
    excel_sheet_name: str = ""
    excel_key_col: str = "filename"
    excel_label_col: str = "label"
    ai_labels: str = ""
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    fallback_label: str = "unclassified"
    operation: Literal["copy", "move"] = "copy"
    dry_run: bool = False


class MorphJobRequest(BaseModel):
    source_a: str = Field(min_length=1)
    source_b: str = Field(min_length=1)
    output_dir: str = Field(min_length=1)
    mode: Literal["static", "dynamic"] = "static"
    output_format: Literal["png", "mp4", "gif"] = "png"
    steps: int = Field(default=5, ge=2, le=120)
    fps: int = Field(default=25, ge=1, le=120)
    duration_ms: int = Field(default=1000, ge=100, le=30000)
    ping_pong: bool = False
    gif_loop: int = Field(default=0, ge=0, le=100)
    engine: Literal["auto", "grid", "contour", "opencv", "mediapipe", "dlib"] = "auto"
    align: bool = False
    easing: Literal["linear", "sigmoid", "ease-in", "ease-out"] = "linear"
    fit_mode: Literal["match_a", "match_b", "contain_pad", "cover_crop"] = "match_a"
    target_width: int = Field(default=0, ge=0, le=4096)
    target_height: int = Field(default=0, ge=0, le=4096)
    use_poisson: bool = False
    manual_points_a: list[list[float]] | None = None
    manual_points_b: list[list[float]] | None = None
    manual_points_space: list[int] | None = None


class MorphLandmarksRequest(BaseModel):
    source_a: str = Field(min_length=1)
    source_b: str = Field(min_length=1)
    engine: Literal["auto", "grid", "contour", "opencv", "mediapipe", "dlib"] = "auto"
    fit_mode: Literal["match_a", "match_b", "contain_pad", "cover_crop"] = "match_a"
    target_width: int = Field(default=0, ge=0, le=4096)
    target_height: int = Field(default=0, ge=0, le=4096)
    max_edge: int = Field(default=512, ge=64, le=1536)


class MorphPreviewRequest(BaseModel):
    source_a: str = Field(min_length=1)
    source_b: str = Field(min_length=1)
    alpha: float = Field(default=0.5, ge=0.0, le=1.0)
    apply_easing: bool = False
    easing: Literal["linear", "sigmoid", "ease-in", "ease-out"] = "linear"
    engine: Literal["auto", "grid", "contour", "opencv", "mediapipe", "dlib"] = "auto"
    align: bool = False
    fit_mode: Literal["match_a", "match_b", "contain_pad", "cover_crop"] = "match_a"
    use_poisson: bool = False
    max_edge: int = Field(default=512, ge=64, le=1536)
    manual_points_a: list[list[float]] | None = None
    manual_points_b: list[list[float]] | None = None
    manual_points_space: list[int] | None = None


class EditorPreviewRequest(BaseModel):
    image_path: str | None = None
    input_dir: str | None = None
    max_edge: int = Field(default=960, ge=64, le=2048)
    do_lum: bool = False
    auto_lum: bool = False
    lum_val: float = 50.0
    do_rms: bool = False
    auto_rms: bool = False
    rms_val: float = 15.0
    do_sat: bool = False
    sat_val: float = 1.0
    do_rgb: bool = False
    r_val: int = 0
    g_val: int = 0
    b_val: int = 0
    do_gamma: bool = False
    gamma_val: float = 1.0
    do_grayscale: bool = False
    do_padding: bool = False
    pad_width: int = 1024
    pad_height: int = 1024
    pad_color: list[int] = Field(default_factory=lambda: [128, 128, 128])
    do_sf: bool = False
    sf_batch_mode: int = 0
    sf_ppd: float = 30.0
    sf_low_cpd: float = 1.0
    sf_high_cpd: float = 4.0
    sf_screen_w_px: int = 1920
    sf_screen_w_cm: float = 52.7
    sf_view_dist_cm: float = 57.0
    sf_cutoff_cpd: float = 6.0
    sf_cutoff_high_cpd: float = 18.0
    sf_order: int = Field(default=4, ge=1, le=8)
    do_blur_sharpen: bool = False
    blur_sharpen_val: float = 0.0
    use_pipeline: bool = False
    pipeline_steps: list[dict[str, Any]] = Field(default_factory=list)
    do_noise: bool = False
    noise_type: str = "gaussian"
    noise_intensity: float = 10.0
    do_gabor: bool = False
    gabor_theta: float = 0.0
    gabor_freq: float = 0.15
    do_dog: bool = False
    dog_sigma1: float = 1.0
    dog_sigma2: float = 2.0
    do_csf: bool = False
    csf_peak: float = 4.0
    do_weber: bool = False
    weber_i0: float = 10.0
    do_michelson: bool = False
    michelson_window: int = 10
    do_chromatic: bool = False
    chrom_temp: float = 6500.0
    do_simultaneous: bool = False
    sim_radius: int = 10
    do_lms: bool = False
    lms_channel: int = 0


class EditorSaveSingleRequest(EditorPreviewRequest):
    output_dir: str = Field(min_length=1)


class SmartStudioPreviewRequest(BaseModel):
    image_path: str | None = None
    input_dir: str | None = None
    max_edge: int = Field(default=960, ge=64, le=2048)
    enable_bg_remove: bool = False
    bg_model_key: str = "birefnet_general"
    alpha_erode_px: int = Field(default=0, ge=0, le=20)
    alpha_feather_px: int = Field(default=0, ge=0, le=20)
    enable_depth_blur: bool = False
    depth_focus_threshold: float = Field(default=0.45, ge=0.05, le=0.95)
    depth_blur_strength: float = Field(default=12.0, ge=1.0, le=40.0)
    depth_invert_focus: bool = False
    enable_inpaint: bool = False
    inpaint_mode: str = "opencv_telea"
    inpaint_radius: int = Field(default=5, ge=1, le=25)
    mask_data_url: str | None = None
    enable_canvas_fit: bool = True
    auto_crop: bool = True
    alpha_threshold: int = Field(default=10, ge=0, le=255)
    canvas_width: int = Field(default=1000, ge=16)
    canvas_height: int = Field(default=1000, ge=16)
    fill_ratio_pct: int = Field(default=80, ge=10, le=100)
    alignment: str = "center"
    bg_mode: str = "solid"
    bg_color_hex: str = "#FFFFFF"
    bg_image_path: str = ""
    device: str = "auto"


class ContrastCalcRequest(BaseModel):
    lum_max: float = Field(ge=0)
    lum_min: float = Field(ge=0)
    contrast_type: Literal["michelson", "weber"] = "michelson"
    lum_background: float | None = Field(default=None, ge=0)


class AmbientCalcRequest(BaseModel):
    ambient_lux: float = Field(ge=0)
    screen_max_nits: float = Field(gt=0)
    desired_contrast: float = Field(ge=0, le=1)


class GammaLutRequest(BaseModel):
    levels: int = Field(default=256, ge=2, le=4096)
    display_gamma: float = Field(default=2.2, gt=0.1, le=10.0)
    bit_depth: int = Field(default=8, ge=4, le=16)


class VisualAngleRequest(BaseModel):
    size_cm: float = Field(gt=0)
    distance_cm: float = Field(gt=0)
    use_57cm_rule: bool = True


class EccentricityRequest(BaseModel):
    stimulus_x_px: float
    stimulus_y_px: float
    fovea_x_px: float
    fovea_y_px: float
    ppd: float = Field(gt=0)


class FrameDropsRequest(BaseModel):
    frame_timestamps_ms: list[float] = Field(min_length=2)
    refresh_rate_hz: float = Field(gt=0)


class ScenarioSaveRequest(BaseModel):
    name: str = Field(min_length=1)
    steps: list[dict[str, Any]]
    in_dir: str = ""
    out_dir: str = ""


# ── Helpers ───────────────────────────────────────────────────────────────────


def _calc_result_to_dict(res: Any) -> dict[str, Any]:
    return {
        "category": res.category,
        "operation": res.operation,
        "inputs": res.inputs,
        "outputs": res.outputs,
        "warnings": list(res.warnings),
        "timestamp": res.timestamp,
    }


def _report_to_dict(report: Any) -> dict[str, Any]:
    return {
        "ok": report.ok,
        "errors": list(report.errors),
        "warnings": list(report.warnings),
        "sanitized_steps": report.sanitized_steps,
        "step_reports": [
            {
                "index": sr.index,
                "tool": sr.tool,
                "params": sr.params,
                "warnings": list(sr.warnings),
                "errors": list(sr.errors),
            }
            for sr in report.step_reports
        ],
    }


# ── App Factory ───────────────────────────────────────────────────────────────


def create_app(
    *,
    cache_dir: Path | None = None,
    model_downloader: Callable[[str], str] | None = None,
    static_ui_dir: Path | None = None,
    allow_python_lab: bool = True,
) -> FastAPI:
    """Create and configure the YERB Suite FastAPI sidecar application."""
    app = FastAPI(
        title="VisuoPy Sidecar API",
        version=_API_VERSION,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_DEFAULT_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    log_store = LogStore(max_entries=500)
    log_store.append("info", "sidecar", f"VisuoPy API v{_API_VERSION} ready")

    def _on_job_event(level: str, source: str, message: str) -> None:
        log_level: LogLevel = cast(
            LogLevel,
            level if level in ("info", "success", "warn", "error") else "info",
        )
        log_store.append(log_level, source, message)

    jobs = JobManager(
        on_event=_on_job_event,
        on_finish=record_job_completion_in_profile,
    )
    calc_service = CalculatorService()
    lag_estimator = InputLagEstimator()

    app.state.job_manager = jobs
    app.state.log_store = log_store
    app.state.cache_dir = cache_dir

    register_profile_and_about_routes(
        app,
        cache_dir=cache_dir,
        api_version=_API_VERSION,
    )

    # ── Health ────────────────────────────────────────────────────────────────

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        catalog = get_model_catalog_with_status(cache_dir=cache_dir)
        installed_count = sum(1 for item in catalog if item["installed"])
        return {
            "status": "ok",
            "service": "yerb-suite-api",
            "version": _API_VERSION,
            "models_total": len(catalog),
            "models_installed": installed_count,
        }

    # ── Models & Gating ───────────────────────────────────────────────────────

    @app.get("/api/models")
    def list_models() -> dict[str, Any]:
        models = get_model_catalog_with_status(cache_dir=cache_dir)
        installed_count = sum(1 for m in models if m["installed"])
        return {
            "models": models,
            "total": len(models),
            "installed": installed_count,
            "cache_root": str(cache_dir or resolve_hf_cache_dir()),
        }

    @app.get("/api/models/panel/{panel_key}")
    def panel_models(panel_key: str) -> dict[str, Any]:
        return get_panel_model_requirements(panel_key, cache_dir=cache_dir)

    @app.get("/api/models/readiness")
    def feature_readiness(feature_id: str = "") -> dict[str, Any]:
        return check_feature_model_readiness(feature_id, cache_dir=cache_dir)

    @app.post("/api/models/download")
    def download_models(req: ModelDownloadRequest) -> dict[str, Any]:
        resolved_entries = []
        unknown_keys: list[str] = []
        seen: set[str] = set()

        for raw_key in req.keys:
            key = (raw_key or "").strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            entry = get_model_entry(key)
            if entry is None:
                unknown_keys.append(raw_key)
            else:
                resolved_entries.append(entry)

        if unknown_keys:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown model key(s): {', '.join(unknown_keys)}",
            )
        if not resolved_entries:
            raise HTTPException(
                status_code=400,
                detail="At least one valid model key is required.",
            )

        keys = [e.key for e in resolved_entries]
        job = jobs.create_job(
            "model_download",
            payload={"keys": keys, "model_ids": [e.model_id for e in resolved_entries]},
            message=f"Queued {len(resolved_entries)} model(s) for download",
        )

        def _worker(job_id: str) -> None:
            loaded_keys: list[str] = []
            loaded_ids: list[str] = []
            errors: list[str] = []
            total = len(resolved_entries)

            for idx, entry in enumerate(resolved_entries):
                if jobs.is_cancelled(job_id):
                    jobs.finish_job(
                        job_id,
                        status="cancelled",
                        result={
                            "loaded_keys": loaded_keys,
                            "loaded_ids": loaded_ids,
                            "errors": errors,
                        },
                        message="Download cancelled",
                    )
                    return

                jobs.update_progress(
                    job_id,
                    idx / total,
                    message=f"Downloading {entry.display_name} ({idx + 1}/{total})",
                    extra_result={
                        "current_key": entry.key,
                        "current_model_id": entry.model_id,
                        "loaded_keys": loaded_keys,
                    },
                )

                ok_ids, err_list = preload_hf_models(
                    [entry.model_id],
                    downloader=model_downloader,
                )
                if ok_ids:
                    loaded_keys.append(entry.key)
                    loaded_ids.extend(ok_ids)
                if err_list:
                    errors.extend(err_list)

                jobs.update_progress(
                    job_id,
                    (idx + 1) / total,
                    message=f"Processed {entry.display_name} ({idx + 1}/{total})",
                    extra_result={
                        "loaded_keys": loaded_keys,
                        "loaded_ids": loaded_ids,
                        "errors": errors,
                    },
                )

            if errors:
                jobs.finish_job(
                    job_id,
                    status="failed",
                    result={
                        "loaded_keys": loaded_keys,
                        "loaded_ids": loaded_ids,
                        "errors": errors,
                    },
                    error="; ".join(errors),
                    message=f"Completed with {len(errors)} error(s)",
                )
            else:
                jobs.finish_job(
                    job_id,
                    status="completed",
                    result={
                        "loaded_keys": loaded_keys,
                        "loaded_ids": loaded_ids,
                        "errors": [],
                    },
                    message=f"Downloaded {len(loaded_keys)} model(s)",
                )

        jobs.run_in_thread(job.job_id, _worker)
        return {
            "job_id": job.job_id,
            "keys": keys,
            "status": job.status,
        }

    @app.delete("/api/models/{key}/cache")
    def delete_model_cache(key: str) -> dict[str, Any]:
        entry = get_model_entry(key)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"Unknown model key: {key}")

        shared_with = [
            other.key
            for other in list_model_catalog()
            if other.key != entry.key and other.model_id == entry.model_id
        ]
        deleted_files, deleted_dirs = clear_hf_model_cache(
            entry.model_id,
            cache_dir=cache_dir,
        )
        return {
            "key": entry.key,
            "model_id": entry.model_id,
            "deleted_files": deleted_files,
            "deleted_dirs": deleted_dirs,
            "shared_with": shared_with,
        }

    # ── Jobs & WebSocket Progress ─────────────────────────────────────────────

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        return {"jobs": jobs.list_jobs()}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        rec = jobs.get_job(job_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
        return rec

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> dict[str, Any]:
        rec = jobs.request_cancel(job_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
        return rec

    @app.websocket("/ws/jobs/{job_id}")
    async def job_progress_ws(websocket: WebSocket, job_id: str) -> None:
        await websocket.accept()
        last_sent: tuple[str, float, str] | None = None
        try:
            while True:
                rec = jobs.get_job(job_id)
                if rec is None:
                    await websocket.send_json({"error": "job_not_found", "job_id": job_id})
                    await websocket.close(code=1008)
                    return

                sig = (rec["status"], rec["progress"], rec["updated_at"])
                if sig != last_sent:
                    await websocket.send_json(rec)
                    last_sent = sig

                if rec["status"] in TERMINAL_STATUSES:
                    await websocket.close(code=1000)
                    return

                await asyncio.sleep(0.1)
        except WebSocketDisconnect:
            return

    # ── Filesystem Inspection & Logs ──────────────────────────────────────────

    @app.get("/api/fs/inspect")
    def fs_inspect(path: str = "") -> dict[str, Any]:
        return inspect_directory(path)

    @app.get("/api/fs/browse")
    def fs_browse(path: str = "") -> dict[str, Any]:
        return browse_directory(path)

    @app.get("/api/excel/inspect")
    def excel_inspect(path: str = "") -> dict[str, Any]:
        try:
            return inspect_excel_workbook(path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/hash/action")
    def hash_action(req: HashActionRequest) -> dict[str, Any]:
        try:
            return execute_hash_duplicate_action(req.action, req.file_paths, req.destination_dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/renamer/undo")
    def renamer_undo(req: RenamerUndoRequest) -> dict[str, Any]:
        return undo_renamer_batch(req.pairs)

    @app.post("/api/renamer/excel-template")
    def renamer_excel_template(req: RenamerTemplateRequest) -> dict[str, Any]:
        try:
            return generate_renamer_excel_template(req.input_dir, req.output_path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/fs/open-folder")
    def fs_open_folder(req: OpenFolderRequest) -> dict[str, Any]:
        try:
            return open_path_in_explorer(req.path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/api/logs")
    def get_logs(level: str = "", limit: int = 200) -> dict[str, Any]:
        entries = log_store.list_entries(level=level or None, limit=limit)
        return {"logs": entries, "total": len(entries)}

    @app.delete("/api/logs")
    def clear_logs() -> dict[str, Any]:
        cleared = log_store.clear()
        return {"ok": True, "cleared": cleared}

    # ── Live Optical Previews ─────────────────────────────────────────────────

    @app.post("/api/preview/editor")
    def preview_editor(req: EditorPreviewRequest) -> dict[str, Any]:
        try:
            return preview_editor_image(req.model_dump())
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/editor/save-single")
    def editor_save_single(req: EditorSaveSingleRequest) -> dict[str, Any]:
        try:
            return save_editor_single_image(req.model_dump())
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/preview/iqe")
    def preview_iqe(req: IqePreviewRequest) -> dict[str, Any]:
        readiness = check_feature_model_readiness(
            f"image_quality_enhancer.{req.model_key}",
            cache_dir=cache_dir,
        )
        if not readiness["ready"]:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(readiness['missing_models'])}",
            )
        try:
            return preview_iqe_image(req.model_dump())
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/preview/smart-studio")
    def preview_smart_studio(req: SmartStudioPreviewRequest) -> dict[str, Any]:
        status_by_key = {
            m["key"]: m for m in get_model_catalog_with_status(cache_dir=cache_dir)
        }
        missing: list[str] = []
        if req.enable_bg_remove:
            bg_info = status_by_key.get(req.bg_model_key)
            if bg_info is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown Smart Studio model key: {req.bg_model_key}",
                )
            if not bg_info["installed"]:
                missing.append(req.bg_model_key)
        if req.enable_inpaint and req.inpaint_mode == "lama_ai":
            if not status_by_key.get("lama_ai", {}).get("installed"):
                missing.append("lama_ai")
        if req.enable_depth_blur:
            if not status_by_key.get("depth_anything_v2", {}).get("installed"):
                missing.append("depth_anything_v2")
        if missing:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(missing)}",
            )
        try:
            return preview_smart_studio_image(req.model_dump())
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ── Batch Worker Jobs ─────────────────────────────────────────────────────

    def _require_input_dir(path_str: str) -> None:
        p = Path((path_str or "").strip())
        if not p.exists() or not p.is_dir():
            raise HTTPException(
                status_code=400,
                detail=f"Input directory does not exist: {path_str}",
            )

    def _require_input_source(input_dir: str, single_file: str | None) -> str:
        single = (single_file or "").strip()
        if single:
            p = Path(single)
            if not p.is_file():
                raise HTTPException(
                    status_code=400,
                    detail=f"Input file does not exist: {single_file}",
                )
            return single
        raw_dir = (input_dir or "").strip()
        if not raw_dir or not Path(raw_dir).is_dir():
            raise HTTPException(
                status_code=400,
                detail=f"Input directory does not exist: {input_dir}",
            )
        return raw_dir

    @app.post("/api/jobs/resizer")
    def start_resizer_job(req: ResizerJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        payload = req.model_dump()
        job = jobs.create_job(
            "resizer",
            payload={"input": src, "output_dir": req.output_dir},
            message="Queued resize job",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_resizer_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/renamer")
    def start_renamer_job(req: RenamerJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        payload = req.model_dump()
        job = jobs.create_job(
            "renamer",
            payload={"input": src, "dry_run": req.dry_run},
            message="Queued rename preview" if req.dry_run else "Queued rename job",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_renamer_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/editor")
    def start_editor_job(req: EditorJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        payload = req.model_dump()
        job = jobs.create_job(
            "editor",
            payload={"input": src, "output_dir": req.output_dir},
            message="Queued editor job",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_editor_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/analyzer")
    def start_analyzer_job(req: AnalyzerJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)

        # Enforce server-side AI model gate for any requested AI metric
        requested_ai = [m for m in req.metrics if m in ANALYZER_AI_METRICS]
        missing_models: list[str] = []
        for metric_id in requested_ai:
            readiness = check_feature_model_readiness(
                f"analyzer.{metric_id}",
                cache_dir=cache_dir,
            )
            if not readiness["ready"]:
                for mk in readiness["missing_models"]:
                    if mk not in missing_models:
                        missing_models.append(mk)
        if missing_models:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(missing_models)}",
            )

        payload = req.model_dump()
        job = jobs.create_job(
            "analyzer",
            payload={"input": src, "output_dir": req.output_dir},
            message="Queued visual analysis",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_analyzer_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/hash")
    def start_hash_job(req: HashJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        payload = req.model_dump()
        job = jobs.create_job(
            "hash",
            payload={"input": src},
            message="Queued duplicate hash scan",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_hash_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/scenario")
    def start_scenario_job(req: ScenarioRunRequest) -> dict[str, Any]:
        _require_input_dir(req.input_dir)
        report = validate_scenario_steps(
            req.steps,
            in_dir=req.input_dir,
            out_dir=req.output_dir,
        )
        if not report.ok:
            raise HTTPException(
                status_code=400,
                detail="; ".join(report.errors),
            )

        # Gate all AI steps server-side when their required models are missing
        status_by_key = {
            m["key"]: m for m in get_model_catalog_with_status(cache_dir=cache_dir)
        }
        missing_models: list[str] = []

        def _add_missing(keys: list[str]) -> None:
            for mk in keys:
                if mk not in missing_models:
                    missing_models.append(mk)

        for step_idx, step in enumerate(report.sanitized_steps):
            tool = str(step.get("tool", ""))
            sp = step.get("params") or {}
            if tool == "smart_studio":
                if bool(sp.get("enable_bg_remove", True)):
                    bg_key = str(sp.get("bg_model_key", "birefnet_general") or "birefnet_general")
                    if not status_by_key.get(bg_key, {}).get("installed"):
                        _add_missing([bg_key])
                if bool(sp.get("enable_inpaint", False)) and str(sp.get("inpaint_mode", "")) == "lama_ai":
                    if not status_by_key.get("lama_ai", {}).get("installed"):
                        _add_missing(["lama_ai"])
                if bool(sp.get("enable_depth_blur", False)):
                    if not status_by_key.get("depth_anything_v2", {}).get("installed"):
                        _add_missing(["depth_anything_v2"])
            elif tool == "image_quality_enhancer":
                iqe_key = str(sp.get("model_key", "restormer") or "restormer").strip().lower()
                r = check_feature_model_readiness(f"image_quality_enhancer.{iqe_key}", cache_dir=cache_dir)
                if not r["ready"]:
                    _add_missing(r["missing_models"])
            elif tool == "ai_classification":
                raw_sp = (
                    req.steps[step_idx].get("params") or {}
                    if step_idx < len(req.steps)
                    else {}
                )
                cls_method = str(
                    sp.get("method")
                    or raw_sp.get("method")
                    or raw_sp.get("mode")
                    or "rule"
                ).strip().lower()
                if cls_method == "ai":
                    r = check_feature_model_readiness("ai_classification.method_ai", cache_dir=cache_dir)
                    if not r["ready"]:
                        _add_missing(r["missing_models"])
                elif cls_method == "rtdetr":
                    r = check_feature_model_readiness("analyzer.object_detection", cache_dir=cache_dir)
                    if not r["ready"]:
                        _add_missing(r["missing_models"])
            elif tool == "analyzer":
                raw_metrics = sp.get("metrics") or []
                for metric_id in raw_metrics:
                    if metric_id in ANALYZER_AI_METRICS:
                        r = check_feature_model_readiness(f"analyzer.{metric_id}", cache_dir=cache_dir)
                        if not r["ready"]:
                            _add_missing(r["missing_models"])
        if missing_models:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(missing_models)}",
            )

        payload = req.model_dump()
        if req.stop_on_error is None:
            prefs = ConfigManager().get("settings", {})
            payload["stop_on_error"] = bool(prefs.get("stop_on_error", True)) if isinstance(prefs, dict) else True
        else:
            payload["stop_on_error"] = bool(req.stop_on_error)
        job = jobs.create_job(
            "scenario",
            payload={
                "input_dir": req.input_dir,
                "output_dir": req.output_dir,
                "step_count": len(report.sanitized_steps),
            },
            message=f"Queued scenario ({len(report.sanitized_steps)} step(s))",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_scenario_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/smart-studio")
    def start_smart_studio_job(req: SmartStudioJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        status_by_key = {
            m["key"]: m for m in get_model_catalog_with_status(cache_dir=cache_dir)
        }
        missing: list[str] = []
        if req.enable_bg_remove:
            bg_info = status_by_key.get(req.bg_model_key)
            if bg_info is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown Smart Studio model key: {req.bg_model_key}",
                )
            if not bg_info["installed"]:
                missing.append(req.bg_model_key)
        if req.enable_inpaint and req.inpaint_mode == "lama_ai":
            if not status_by_key.get("lama_ai", {}).get("installed"):
                missing.append("lama_ai")
        if req.enable_depth_blur:
            if not status_by_key.get("depth_anything_v2", {}).get("installed"):
                missing.append("depth_anything_v2")
        if missing:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(missing)}",
            )

        payload = req.model_dump()
        job = jobs.create_job(
            "smart_studio",
            payload={"input": src, "output_dir": req.output_dir},
            message="Queued Smart Studio job",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_smart_studio_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/iqe")
    def start_iqe_job(req: IqeJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        readiness = check_feature_model_readiness(
            f"image_quality_enhancer.{req.model_key}",
            cache_dir=cache_dir,
        )
        if not readiness["ready"]:
            raise HTTPException(
                status_code=409,
                detail=f"Required AI model(s) not installed: {', '.join(readiness['missing_models'])}",
            )
        payload = req.model_dump()
        job = jobs.create_job(
            "iqe",
            payload={"input": src, "output_dir": req.output_dir, "model_key": req.model_key},
            message=f"Queued IQE ({req.model_key})",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_iqe_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/jobs/ai-classification")
    def start_ai_classification_job(req: AiClassificationJobRequest) -> dict[str, Any]:
        src = _require_input_source(req.input_dir, req.single_file)
        if req.mode == "ai":
            readiness = check_feature_model_readiness(
                "ai_classification.method_ai",
                cache_dir=cache_dir,
            )
            if not readiness["ready"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"Required AI model(s) not installed: {', '.join(readiness['missing_models'])}",
                )
        elif req.mode == "rtdetr":
            readiness = check_feature_model_readiness(
                "analyzer.object_detection",
                cache_dir=cache_dir,
            )
            if not readiness["ready"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"Required AI model(s) not installed: {', '.join(readiness['missing_models'])}",
                )
        payload = req.model_dump()
        job = jobs.create_job(
            "ai_classification",
            payload={"input": src, "output_dir": req.output_dir, "mode": req.mode},
            message=f"Queued classification ({req.mode})",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_ai_classification_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    @app.post("/api/morph/landmarks")
    def morph_landmarks(req: MorphLandmarksRequest) -> dict[str, Any]:
        for src in (req.source_a, req.source_b):
            if not Path(src).is_file():
                raise HTTPException(
                    status_code=404,
                    detail=f"Source image does not exist: {src}",
                )
        try:
            return detect_morph_landmarks(req.model_dump())
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/preview/morph")
    def morph_preview(req: MorphPreviewRequest) -> dict[str, Any]:
        for src in (req.source_a, req.source_b):
            if not Path(src).is_file():
                raise HTTPException(
                    status_code=404,
                    detail=f"Source image does not exist: {src}",
                )
        try:
            return preview_morph_frame(req.model_dump())
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/jobs/morph")
    def start_morph_job(req: MorphJobRequest) -> dict[str, Any]:
        for src in (req.source_a, req.source_b):
            if not Path(src).is_file():
                raise HTTPException(
                    status_code=400,
                    detail=f"Source image does not exist: {src}",
                )
        payload = req.model_dump()
        label = (
            f"{req.output_format.upper()}, {req.duration_ms}ms@{req.fps}fps"
            if req.mode == "dynamic"
            else f"{req.steps} frames"
        )
        job = jobs.create_job(
            "morph",
            payload={"source_a": req.source_a, "source_b": req.source_b, "output_dir": req.output_dir},
            message=f"Queued morph ({label})",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_morph_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    # ── Scenario Validation ───────────────────────────────────────────────────

    @app.post("/api/scenario/validate")
    def scenario_validate(req: ScenarioValidateRequest) -> dict[str, Any]:
        report = validate_scenario_steps(
            req.steps,
            in_dir=req.in_dir,
            out_dir=req.out_dir,
        )
        return _report_to_dict(report)

    # ── Vision Calculator ─────────────────────────────────────────────────────

    @app.post("/api/calculator/ppd")
    def calculator_ppd(req: PpdRequest) -> dict[str, Any]:
        res = calc_service.calculate_ppd(
            screen_width_px=req.screen_width_px,
            screen_width_cm=req.screen_width_cm,
            distance_cm=req.distance_cm,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/frame-info")
    def calculator_frame_info(req: FrameInfoRequest) -> dict[str, Any]:
        res = calc_service.calculate_frame_info(
            refresh_rate_hz=req.refresh_rate_hz,
            desired_duration_ms=req.desired_duration_ms,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/lag")
    def calculator_lag(req: LagEstimateRequest) -> dict[str, Any]:
        if req.refresh_rate_hz is None and req.dwm_enabled and req.usb_polling_hz == 125:
            res = calc_service.estimate_system_lag(
                vsync=req.vsync,
                dual_monitor=req.dual_monitor,
            )
            return _calc_result_to_dict(res)

        plat_map: dict[str, Literal["windows", "macos", "linux", "unknown"]] = {
            "windows": "windows",
            "darwin": "macos",
            "linux": "linux",
        }
        plat = plat_map.get(platform.system().lower(), "unknown")
        lag_ms = lag_estimator.estimate_lag_ms(
            platform=cast(Literal["windows", "macos", "linux", "unknown"], plat),
            gpu_type="nvidia",
            dwm_enabled=req.dwm_enabled,
            vsync=req.vsync,
            dual_monitor=req.dual_monitor,
            usb_polling_hz=req.usb_polling_hz,
            refresh_rate_hz=req.refresh_rate_hz,
        )
        suitable, recommendation = lag_estimator.is_suitable_for_research(lag_ms)
        return {
            "category": "timing",
            "operation": "lag_estimation",
            "inputs": {
                "platform": plat,
                "vsync": req.vsync,
                "dual_monitor": req.dual_monitor,
                "dwm_enabled": req.dwm_enabled,
                "usb_polling_hz": req.usb_polling_hz,
                "refresh_rate_hz": req.refresh_rate_hz,
            },
            "outputs": {
                "estimated_lag_ms": lag_ms,
                "min_jnd_ms": 16,
                "suitable_for_research": suitable,
            },
            "warnings": [] if suitable else [recommendation],
        }

    @app.get("/api/calculator/display")
    def calculator_detect_display() -> dict[str, Any]:
        info = DisplayProbe().get_primary_display()
        return {
            "name": info.name,
            "width_px": info.width_px,
            "height_px": info.height_px,
            "width_cm": info.width_cm,
            "height_cm": info.height_cm,
            "refresh_rate_hz": info.refresh_rate_hz,
            "gamma": info.gamma,
            "bit_depth": info.bit_depth,
        }

    @app.post("/api/calculator/contrast")
    def calculator_contrast(req: ContrastCalcRequest) -> dict[str, Any]:
        res = calc_service.calculate_contrast(
            lum_max=req.lum_max,
            lum_min=req.lum_min,
            contrast_type=req.contrast_type,
            lum_background=req.lum_background,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/ambient")
    def calculator_ambient(req: AmbientCalcRequest) -> dict[str, Any]:
        res = calc_service.assess_ambient_suitability(
            ambient_lux=req.ambient_lux,
            screen_max_nits=req.screen_max_nits,
            desired_contrast=req.desired_contrast,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/gamma-lut")
    def calculator_gamma_lut(req: GammaLutRequest) -> dict[str, Any]:
        targets = [i / max(1, req.levels - 1) for i in range(req.levels)]
        res = calc_service.calculate_gamma_lut(
            target_luminance=targets,
            display_gamma=req.display_gamma,
            bit_depth=req.bit_depth,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/visual-angle")
    def calculator_visual_angle(req: VisualAngleRequest) -> dict[str, Any]:
        res = calc_service.calculate_visual_angle(
            size_cm=req.size_cm,
            distance_cm=req.distance_cm,
            use_57cm_rule=req.use_57cm_rule,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/eccentricity")
    def calculator_eccentricity(req: EccentricityRequest) -> dict[str, Any]:
        res = calc_service.calculate_eccentricity(
            stimulus_x_px=req.stimulus_x_px,
            stimulus_y_px=req.stimulus_y_px,
            fovea_x_px=req.fovea_x_px,
            fovea_y_px=req.fovea_y_px,
            ppd=req.ppd,
        )
        return _calc_result_to_dict(res)

    @app.post("/api/calculator/frame-drops")
    def calculator_frame_drops(req: FrameDropsRequest) -> dict[str, Any]:
        res = calc_service.analyze_frame_drops(
            frame_timestamps_ms=req.frame_timestamps_ms,
            refresh_rate_hz=req.refresh_rate_hz,
        )
        return _calc_result_to_dict(res)

    # ── Settings, Presets & Saved Scenarios ───────────────────────────────────

    _default_keybindings: dict[str, str] = {
        "command_palette": "Ctrl+K",
        "log_drawer": "Ctrl+L",
        "toggle_sidebar": "[",
        "panel_guide": "F1",
        "toggle_file_mode": "Ctrl+M",
    }

    _default_preferences: dict[str, Any] = {
        "startup_panel": "analyzer",
        "autosave": True,
        "density": "normal",
        "animations": True,
        "motion_profile": "normal",
        "accent_preset": "iris",
        "surface_style": "glass",
        "corner_radius": "balanced",
        "icon_style": "chromatic",
        "glow_intensity": "subtle",
        "ambient_fx": "both",
        "toast_enabled": True,
        "toast_duration_ms": 4500,
        "table_row_cap": 5000,
        "log_level": "info",
        "log_to_file": False,
        "log_keep_days": 7,
        "stop_on_error": True,
        "overwrite_files": False,
        "default_input_folder": "",
        "default_output_folder": "",
        "keybindings": dict(_default_keybindings),
    }

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        cfg = ConfigManager()
        raw_prefs = cfg.get("settings", {})
        prefs: dict[str, Any] = dict(_default_preferences)
        if isinstance(raw_prefs, dict):
            prefs.update(raw_prefs)
        raw_kb = prefs.get("keybindings")
        merged_kb = dict(_default_keybindings)
        if isinstance(raw_kb, dict):
            for k, v in raw_kb.items():
                if isinstance(k, str) and isinstance(v, str) and v.strip():
                    merged_kb[k] = v.strip()
        prefs["keybindings"] = merged_kb

        ui_data = cfg.get("ui", {"theme": "dark", "language": "tr", "font_scale": 1.0})
        if isinstance(ui_data, dict):
            ui_data = dict(ui_data)
            if str(ui_data.get("language", "tr")).strip().lower() not in {"tr", "en"}:
                ui_data["language"] = "tr"
        return {
            "ui": ui_data,
            "last_folder": cfg.get_last_folder(),
            "window": cfg.get_window_settings(),
            "max_recent_files": cfg.get("max_recent_files", 10),
            "active_user": cfg.get_active_user(),
            "hf_cache_dir": str(cache_dir or resolve_hf_cache_dir()),
            "preferences": prefs,
            "directories": {
                "config_dir": get_config_dir(),
                "profiles_dir": get_profiles_dir(),
                "scenarios_dir": get_scenarios_dir(),
                "logs_dir": get_logs_dir(),
            },
        }

    @app.put("/api/settings")
    def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        if req.ui is not None:
            current_ui = cfg.get("ui", {})
            merged_ui = dict(current_ui) if isinstance(current_ui, dict) else {}
            merged_ui.update(req.ui)
            if "language" in merged_ui and str(merged_ui["language"]).strip().lower() not in {"tr", "en"}:
                merged_ui["language"] = "tr"
            cfg.set("ui", merged_ui)
        if req.last_folder is not None:
            cfg.set_last_folder(req.last_folder)
        if req.window is not None:
            current_win = cfg.get_window_settings()
            merged_win = dict(current_win) if isinstance(current_win, dict) else {}
            merged_win.update(req.window)
            cfg.set("window", merged_win)
        if req.max_recent_files is not None:
            cfg.set("max_recent_files", req.max_recent_files)
        if req.preferences is not None:
            current_prefs = cfg.get("settings", {})
            merged_prefs = dict(current_prefs) if isinstance(current_prefs, dict) else {}
            for k, v in req.preferences.items():
                if k == "keybindings" and isinstance(v, dict):
                    cur_kb = dict(_default_keybindings)
                    if isinstance(merged_prefs.get("keybindings"), dict):
                        cur_kb.update(merged_prefs["keybindings"])
                    for kb_k, kb_v in v.items():
                        if isinstance(kb_k, str) and isinstance(kb_v, str) and kb_v.strip():
                            cur_kb[kb_k] = kb_v.strip()
                    merged_prefs["keybindings"] = cur_kb
                else:
                    merged_prefs[k] = v
            cfg.set("settings", merged_prefs)
        return get_settings()

    @app.get("/api/settings/export-json")
    def export_settings_json() -> dict[str, Any]:
        cfg = ConfigManager()
        return {
            "exported_at": datetime.now(tz=timezone.utc).isoformat(),
            "config": dict(cfg._data),  # noqa: SLF001
        }

    @app.post("/api/settings/import-json")
    def import_settings_json(req: ConfigImportRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        cfg._data.update(req.config)  # noqa: SLF001
        cfg.save()
        return get_settings()

    @app.get("/api/settings/backup-zip")
    def download_settings_backup_zip() -> Response:
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
                tmp_path = Path(tf.name)
            create_backup_archive(str(tmp_path))
            zip_bytes = tmp_path.read_bytes()
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
        stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="visuopy_backup_{stamp}.zip"'},
        )

    @app.post("/api/settings/restore-zip")
    def restore_settings_backup_zip(req: RestoreBackupRequest) -> dict[str, Any]:
        try:
            raw_bytes = base64.b64decode(req.zip_base64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 payload: {exc}") from exc
        if len(raw_bytes) > 20 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Backup archive exceeds 20 MB limit.")

        allowed_roots = {"config", "profiles", "scenarios"}
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                for info in zf.infolist():
                    member = info.filename.replace("\\", "/")
                    parts = Path(member).parts
                    if (
                        member.startswith("/")
                        or (len(parts) > 0 and ":" in parts[0])
                        or ".." in parts
                        or not parts
                        or parts[0] not in allowed_roots
                    ):
                        raise HTTPException(
                            status_code=400,
                            detail=f"Unsafe path in backup archive: {info.filename}",
                        )
        except HTTPException:
            raise
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=400, detail="Invalid ZIP archive.") from exc

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = Path(tf.name)
            restore_backup_archive(str(tmp_path))
            ConfigManager._instance = None  # noqa: SLF001
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
        return {"ok": True, "settings": get_settings()}

    @app.post("/api/settings/clear-temp-cache")
    def clear_temp_cache() -> dict[str, Any]:
        tmp_dir = Path(tempfile.gettempdir())
        deleted = 0
        for pattern in ("yerb_*", "*.preview.*", "*_preview.tmp"):
            for entry in tmp_dir.glob(pattern):
                if entry.is_file():
                    try:
                        entry.unlink(missing_ok=True)
                        deleted += 1
                    except OSError:
                        pass
        return {"ok": True, "deleted": deleted}

    def _ensure_active_user(cfg: ConfigManager) -> str:
        active = cfg.get_active_user()
        if active not in cfg.get_users():
            cfg.create_user(active, active, "Default profile", "#2F81F7")
            cfg.set_active_user(active)
        return active

    @app.get("/api/presets/{tool_key}")
    def get_presets(tool_key: str) -> dict[str, Any]:
        cfg = ConfigManager()
        return {
            "tool_key": tool_key,
            "presets": cfg.get_presets(tool_key),
        }

    @app.post("/api/presets/{tool_key}")
    def save_preset(tool_key: str, req: PresetSaveRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_active_user(cfg)
        cfg.save_preset(tool_key, req.name, req.params)
        return {
            "ok": True,
            "tool_key": tool_key,
            "name": req.name,
            "presets": cfg.get_presets(tool_key),
        }

    @app.delete("/api/presets/{tool_key}/{name}")
    def delete_preset(tool_key: str, name: str) -> dict[str, Any]:
        cfg = ConfigManager()
        cfg.delete_preset(tool_key, name)
        return {
            "ok": True,
            "tool_key": tool_key,
            "name": name,
            "presets": cfg.get_presets(tool_key),
        }

    @app.get("/api/scenarios")
    def list_saved_scenarios() -> dict[str, Any]:
        cfg = ConfigManager()
        active = _ensure_active_user(cfg)
        return {"scenarios": cfg.get_scenarios(for_user=active)}

    @app.post("/api/scenarios")
    def save_named_scenario(req: ScenarioSaveRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_active_user(cfg)
        cfg.save_scenario(req.name, req.steps, req.in_dir, req.out_dir)
        return {"ok": True, "scenarios": cfg.get_scenarios()}

    @app.delete("/api/scenarios/{name}")
    def delete_named_scenario(name: str) -> dict[str, Any]:
        cfg = ConfigManager()
        ok = cfg.delete_scenario(name)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Scenario not found: {name}")
        return {"ok": True, "scenarios": cfg.get_scenarios()}

    # ── Python Lab & Script Library (local loopback gated) ───────────────────

    @app.get("/api/python-lab/status")
    def python_lab_status() -> dict[str, Any]:
        return get_python_lab_status(enabled=allow_python_lab)

    @app.get("/api/python-lab/templates")
    def python_lab_templates() -> dict[str, Any]:
        return {"templates": BUILTIN_PYTHON_TEMPLATES}

    @app.get("/api/python-lab/scripts")
    def python_lab_list_scripts() -> dict[str, Any]:
        cfg = ConfigManager()
        active_user = cfg.get_active_user()
        return {"active_user": active_user, "scripts": list_saved_scripts(owner=active_user)}

    @app.post("/api/python-lab/scripts")
    def python_lab_save_script(req: PythonScriptSaveRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        active_user = cfg.get_active_user()
        try:
            script = upsert_saved_script(req.model_dump(), owner=active_user)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "ok": True,
            "script": script,
            "scripts": list_saved_scripts(owner=active_user),
        }

    @app.delete("/api/python-lab/scripts/{script_id}")
    def python_lab_delete_script(script_id: str) -> dict[str, Any]:
        cfg = ConfigManager()
        active_user = cfg.get_active_user()
        ok = delete_saved_script(script_id)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Script not found: {script_id}")
        return {"ok": True, "scripts": list_saved_scripts(owner=active_user)}

    @app.post("/api/jobs/python-lab")
    def start_python_lab_job(req: PythonLabRunRequest) -> dict[str, Any]:
        if not allow_python_lab:
            raise HTTPException(
                status_code=403,
                detail="Python Lab execution is disabled on non-loopback network hosts for security.",
            )
        payload = req.model_dump()
        label = (req.script_name or "Python Lab").strip()
        job = jobs.create_job(
            "python_lab",
            payload={"script_name": label, "output_dir": req.output_dir},
            message=f"Queued {label}",
        )
        jobs.run_in_thread(job.job_id, lambda jid: run_python_lab_job(jobs, jid, payload))
        return {"job_id": job.job_id, "status": job.status}

    if static_ui_dir is not None:
        static_root = static_ui_dir.resolve()
        index_html = static_root / "index.html"
        if index_html.is_file():
            assets_dir = static_root / "assets"
            if assets_dir.is_dir():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

            _no_cache_names = {
                "index.html",
                "favicon.ico",
                "visuopy-logo.svg",
                "manifest.webmanifest",
            }
            _no_cache_headers = {"Cache-Control": "no-store, no-cache, must-revalidate"}

            @app.get("/{full_path:path}", include_in_schema=False)
            def serve_spa(full_path: str) -> Response:
                clean = full_path.lstrip("/")
                if clean.startswith(("api/", "ws/")) or clean in {"api", "ws"}:
                    raise HTTPException(status_code=404, detail="Not found")
                if clean:
                    candidate = (static_root / clean).resolve()
                    if candidate.is_file() and candidate.is_relative_to(static_root):
                        name = candidate.name.lower()
                        if name in _no_cache_names or (
                            name.startswith("icon-") and name.endswith(".png")
                        ):
                            return FileResponse(str(candidate), headers=_no_cache_headers)
                        return FileResponse(str(candidate))
                return FileResponse(str(index_html), headers=_no_cache_headers)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="VisuoPy FastAPI backend")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument(
        "--serve-ui",
        action="store_true",
        help="Serve built frontend bundle from ui/dist (same-origin desktop/web mode)",
    )
    parser.add_argument(
        "--allow-python-lab",
        action="store_true",
        help="Explicitly allow Python Lab execution on non-loopback hosts (use with caution)",
    )
    args = parser.parse_args()

    import os
    import uvicorn

    ui_dist = None
    if args.serve_ui or os.environ.get("SERVE_UI", "").strip() == "1":
        candidate = Path(__file__).resolve().parent.parent / "ui" / "dist"
        if (candidate / "index.html").is_file():
            ui_dist = candidate

    allow_py_lab = (
        _is_loopback_host(args.host)
        or args.allow_python_lab
        or os.environ.get("ALLOW_PYTHON_LAB", "").strip() == "1"
    )
    uvicorn.run(
        create_app(static_ui_dir=ui_dist, allow_python_lab=allow_py_lab),
        host=args.host,
        port=args.port,
    )


if __name__ == "__main__":
    main()
