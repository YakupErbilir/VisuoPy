"""Centralized scenario policy, validation, and parameter sanitization.

Pure domain module (zero Qt imports). Enforces consistent rules across
``HomePanel`` pre-flight checks, ``MainWindow._on_run_scenario``,
``FlexibleScenarioRunner``, and ``ScenarioStepRunner``.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from domain.use_cases.analyzer_scenario_params import merge_analyzer_step_params

SCENARIO_SUPPORTED_TOOLS: frozenset[str] = frozenset(
    {
        "resizer",
        "renamer",
        "editor",
        "analyzer",
        "ai_classification",
        "image_quality_enhancer",
        "smart_studio",
    }
)

# ai_classification writes outputs into per-label subfolders, so downstream steps
# cannot reliably chain from it. image_quality_enhancer writes flat output files
# and may therefore be used as an intermediate step.
TERMINAL_ONLY_TOOLS: frozenset[str] = frozenset({"ai_classification"})

NON_CHAINABLE_OUTPUT_FORMATS: frozenset[str] = frozenset({"pdf", "ico"})

CURRENT_UI_PRESET_SENTINELS: frozenset[str] = frozenset(
    {
        "",
        "(Current UI Settings)",
        "(Mevcut Arayüz Ayarları)",
        "(Mevcut arayüz)",
    }
)

_PERSONAL_PATH_KEYS: tuple[str, ...] = (
    "input_file",
    "single_path",
    "folder_path",
    "input_path",
    "output_dir",
    "out_dir",
)

_EDITOR_FILTER_FLAGS: tuple[str, ...] = (
    "do_sf",
    "do_lum",
    "do_rms",
    "do_sat",
    "do_rgb",
    "do_gamma",
    "do_grayscale",
    "do_padding",
    "do_noise",
    "do_gabor",
    "do_dog",
    "do_csf",
    "do_lms",
    "do_weber",
    "do_michelson",
    "do_chromatic",
    "do_simultaneous",
)


def is_current_ui_preset(
    preset: str | None,
    current_label: str | None = None,
) -> bool:
    """Return True if ``preset`` represents live/current UI parameters."""
    s = str(preset or "").strip()
    if s in CURRENT_UI_PRESET_SENTINELS:
        return True
    if current_label is not None and s == str(current_label).strip():
        return True
    return False


def _format_to_ext(fmt: str) -> str:
    f = str(fmt or "").strip().lower().lstrip(".")
    if f in {"jpeg", "jpg"}:
        return ".jpg"
    if f in {"tif", "tiff"}:
        return ".tiff"
    return f".{f}" if f else ""


def _safe_float(val: Any, default: float) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


@dataclass
class ScenarioStepValidation:
    index: int
    tool: str
    params: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class ScenarioValidationReport:
    ok: bool
    errors: list[str]
    warnings: list[str]
    sanitized_steps: list[dict[str, Any]]
    step_reports: list[ScenarioStepValidation]


def sanitize_scenario_step_params(
    tool: str,
    params: dict[str, Any] | None,
    *,
    step_index: int = 0,
    total_steps: int = 1,
) -> ScenarioStepValidation:
    """Validate and sanitize one scenario step's parameter dictionary."""
    tool_key = str(tool or "").strip()
    p: dict[str, Any] = deepcopy(params) if isinstance(params, dict) else {}
    warnings: list[str] = []
    errors: list[str] = []

    if tool_key not in SCENARIO_SUPPORTED_TOOLS:
        errors.append(f"Desteklenmeyen senaryo aracı: {tool_key or '(boş)'}")
        return ScenarioStepValidation(
            index=step_index,
            tool=tool_key,
            params=p,
            warnings=warnings,
            errors=errors,
        )

    # Common normalization: force batch mode and strip personal path keys
    raw_mode = str(p.get("mode", "") or "").strip().lower()
    was_single = raw_mode in {"single", "0"}
    if was_single:
        warnings.append(
            f"Adım {step_index + 1} ({tool_key}): Tekli dosya modu senaryoda toplu (Batch) moda çevrildi."
        )
    p["mode"] = "batch"
    for k in _PERSONAL_PATH_KEYS:
        p.pop(k, None)

    if tool_key == "resizer":
        size_mode = str(p.get("size_mode", "px") or "px").strip().lower()
        if size_mode == "pixel":
            size_mode = "px"
        p["size_mode"] = size_mode
        if size_mode == "px":
            w = _safe_int(p.get("width", 800), 0)
            h = _safe_int(p.get("height", 600), 0)
            if w <= 0 or h <= 0:
                errors.append(
                    f"Adım {step_index + 1} (resizer): Genişlik ve yükseklik 0'dan büyük olmalıdır."
                )
        elif size_mode == "ratio":
            ratio = _safe_float(p.get("ratio", 100), 0.0)
            if ratio <= 0:
                errors.append(
                    f"Adım {step_index + 1} (resizer): Ölçek oranı 0'dan büyük olmalıdır."
                )

    elif tool_key == "renamer":
        rename_mode = _safe_int(p.get("rename_mode", 0), 0)
        if rename_mode == 1:
            errors.append(
                f"Adım {step_index + 1} (renamer): Renamer Excel haritalama modu senaryo motorunda desteklenmez; kural tabanlı bir preset seçin."
            )
        rules = p.get("rules")
        if not isinstance(rules, list) or len(rules) == 0:
            warnings.append(
                f"Adım {step_index + 1} (renamer): Renamer kuralı tanımlı değil; varsayılan numaralandırma kuralı uygulanacak."
            )

    elif tool_key == "editor":
        if was_single:
            if "batch_lum_val" in p:
                p["lum_val"] = p["batch_lum_val"]
            elif (
                bool(p.get("do_lum"))
                and not bool(p.get("auto_lum"))
                and _safe_float(p.get("lum_val", 50.0), 50.0) < 0.0
            ):
                warnings.append(
                    f"Adım {step_index + 1} (editor): Editor tekli mod parlaklık ayarıyla kaydedilmiş; toplu L* hedef değeri (0–100) yerine geçersiz negatif değer içeriyor."
                )
            if "batch_rms_val" in p:
                p["rms_val"] = p["batch_rms_val"]
            elif (
                bool(p.get("do_rms"))
                and not bool(p.get("auto_rms"))
                and _safe_float(p.get("rms_val", 15.0), 15.0) <= 2.0
            ):
                warnings.append(
                    f"Adım {step_index + 1} (editor): Editor tekli mod RMS ayarıyla kaydedilmiş; toplu L* RMS hedefi çok düşük (<=2.0), çıktılar düz gri görünebilir."
                )
        if not any(bool(p.get(flag)) for flag in _EDITOR_FILTER_FLAGS):
            warnings.append(
                f"Adım {step_index + 1} (editor): Editor adımında etkin filtre yok; görseller değiştirilmeden kopyalanacak."
            )

    elif tool_key == "analyzer":
        p = merge_analyzer_step_params(p)
        p["mode"] = "batch"
        metrics = p.get("metrics")
        if not metrics:
            warnings.append(
                f"Adım {step_index + 1} (analyzer): Analyzer metriği seçili değil."
            )

    elif tool_key == "ai_classification":
        if step_index < total_steps - 1:
            errors.append(
                f"Adım {step_index + 1} (ai_classification): AI Classification çıktıyı etiket alt klasörlerine ayırdığı için senaryonun son adımı olmalıdır."
            )
        if str(p.get("operation_mode", "copy") or "copy").strip().lower() == "move":
            p["operation_mode"] = "copy"
            warnings.append(
                f"Adım {step_index + 1} (ai_classification): Orijinal dosyaları korumak için 'Taşı' modu senaryoda 'Kopyala' olarak uygulanır."
            )
        if bool(p.get("dry_run", False)):
            p["dry_run"] = False
            warnings.append(
                f"Adım {step_index + 1} (ai_classification): 'Önizleme / Dry-run' modu senaryoda kapatılır."
            )
        method = str(p.get("method", "rule") or "rule").strip().lower()
        if method == "excel":
            excel_path = str(p.get("excel_path", "") or "").strip()
            if not excel_path or not Path(excel_path).is_file():
                errors.append(
                    f"Adım {step_index + 1} (ai_classification): Excel sınıflandırma modu için geçerli bir Excel dosyası bulunamadı."
                )
        elif method == "ai":
            ai_labels = str(p.get("ai_labels", "") or "").strip()
            if not ai_labels:
                errors.append(
                    f"Adım {step_index + 1} (ai_classification): AI sınıflandırma modu için en az bir etiket tanımlanmalıdır."
                )
        elif method == "rule":
            rule_lines = str(p.get("rule_lines", "") or "").strip()
            if not rule_lines:
                warnings.append(
                    f"Adım {step_index + 1} (ai_classification): Kural tanımlı değil; tüm dosyalar varsayılan (fallback) klasörüne kopyalanacak."
                )

    elif tool_key == "image_quality_enhancer":
        if str(p.get("operation_mode", "copy") or "copy").strip().lower() == "move":
            p["operation_mode"] = "copy"
            warnings.append(
                f"Adım {step_index + 1} (image_quality_enhancer): Orijinal dosyaların silinmesini önlemek için 'Taşı' modu senaryoda 'Kopyala' olarak uygulanır."
            )
        if bool(p.get("dry_run", False)):
            p["dry_run"] = False
            warnings.append(
                f"Adım {step_index + 1} (image_quality_enhancer): 'Dry-run' modu senaryoda kapatılır."
            )

    elif tool_key == "smart_studio":
        enable_inpaint = bool(p.get("enable_inpaint", False))
        has_mask = bool(p.get("mask_png_bytes") or p.get("mask_path"))
        if enable_inpaint and not has_mask:
            p["enable_inpaint"] = False
            warnings.append(
                f"Adım {step_index + 1} (smart_studio): Sihirli Silgi (Inpainting) etkileşimli maske gerektirdiğinden toplu senaryo adımında devre dışı bırakıldı."
            )
        bg_mode = str(p.get("bg_mode", "solid") or "solid").strip().lower()
        if bool(p.get("enable_canvas_fit", True)) and bg_mode == "image":
            bg_img = str(p.get("bg_image_path", "") or "").strip()
            if not bg_img or not Path(bg_img).is_file():
                errors.append(
                    f"Adım {step_index + 1} (smart_studio): Özel arka plan görseli seçili ancak geçerli dosya bulunamadı."
                )
        fmt = str(p.get("output_format", "png") or "png").strip().lower().lstrip(".")
        if fmt in NON_CHAINABLE_OUTPUT_FORMATS and step_index < total_steps - 1:
            errors.append(
                f"Adım {step_index + 1} (smart_studio): Smart Studio '{fmt.upper()}' çıktısı sonraki adımlar tarafından okunamaz; PNG/JPG/WEBP/TIFF seçin veya bu adımı sona alın."
            )
        if (
            not bool(p.get("enable_bg_remove", True))
            and not bool(p.get("enable_canvas_fit", True))
            and not bool(p.get("enable_inpaint", False))
        ):
            warnings.append(
                f"Adım {step_index + 1} (smart_studio): Smart Studio adımında etkin işlem yok."
            )

    return ScenarioStepValidation(
        index=step_index,
        tool=tool_key,
        params=p,
        warnings=warnings,
        errors=errors,
    )


def validate_scenario_steps(
    steps: list[dict[str, Any]],
    *,
    in_dir: str | Path | None = None,
    out_dir: str | Path | None = None,
) -> ScenarioValidationReport:
    """Validate and sanitize an entire scenario step chain."""
    errors: list[str] = []
    warnings: list[str] = []
    sanitized_steps: list[dict[str, Any]] = []
    step_reports: list[ScenarioStepValidation] = []

    if not steps:
        errors.append("Senaryoda en az bir adım olmalıdır.")

    if in_dir is not None and out_dir is not None:
        in_str = str(in_dir).strip()
        out_str = str(out_dir).strip()
        if in_str and out_str:
            try:
                if Path(in_str).resolve() == Path(out_str).resolve():
                    errors.append("Girdi ve çıktı klasörleri aynı olamaz.")
            except OSError:
                pass

    total = len(steps)
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            errors.append(f"Adım {idx + 1}: Geçersiz adım tanımı.")
            continue
        tool = str(step.get("tool", "") or "").strip()
        raw_params = step.get("params", {})
        rep = sanitize_scenario_step_params(
            tool,
            raw_params if isinstance(raw_params, dict) else {},
            step_index=idx,
            total_steps=total,
        )
        step_reports.append(rep)
        warnings.extend(rep.warnings)
        errors.extend(rep.errors)

        new_step = dict(step)
        new_step["tool"] = tool
        new_step["params"] = rep.params
        sanitized_steps.append(new_step)

    # Cross-step format/extension compatibility check
    last_produced_ext: str | None = None
    for idx, step in enumerate(sanitized_steps):
        tool = str(step.get("tool", "") or "").strip()
        params = step.get("params") or {}
        if tool == "resizer":
            ext = _format_to_ext(params.get("format", "JPEG"))
            if ext:
                last_produced_ext = ext
        elif tool == "smart_studio":
            ext = _format_to_ext(params.get("output_format", "png"))
            if ext:
                last_produced_ext = ext
        elif tool == "renamer" and last_produced_ext:
            exts_raw = params.get("exts")
            if isinstance(exts_raw, (list, set, tuple)) and len(exts_raw) > 0:
                norm_exts = {
                    str(e).strip().lower() if str(e).strip().startswith(".") else f".{str(e).strip().lower()}"
                    for e in exts_raw
                    if str(e).strip()
                }
                if norm_exts and last_produced_ext not in norm_exts:
                    alt_match = (
                        last_produced_ext == ".jpg" and ".jpeg" in norm_exts
                    ) or (
                        last_produced_ext == ".tiff" and ".tif" in norm_exts
                    )
                    if not alt_match:
                        warnings.append(
                            f"Adım {idx + 1} (renamer): Önceki adım '{last_produced_ext}' formatında çıktı üretiyor ancak Renamer uzantı filtresi ({', '.join(sorted(norm_exts))}) bu uzantıyı içermiyor."
                        )

    return ScenarioValidationReport(
        ok=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        sanitized_steps=sanitized_steps,
        step_reports=step_reports,
    )
