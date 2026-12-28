"""Profile management, notebooks, preset portability, scenario sharing, and About API routes."""

from __future__ import annotations

import copy
import importlib.metadata as importlib_metadata
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from utils.config_manager import ConfigManager, resolve_hf_cache_dir
from utils.json_safe import json_safe_deep

_PROFILE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_DEVELOPER = "Yakup Erbilir"
_COPYRIGHT_YEAR = "2025-2026"
_EMAIL = "yakuperbilir@gmail.com"
_GITHUB = "https://github.com/yakuperbilir"


# ── Pydantic Models ───────────────────────────────────────────────────────────


class ProfileCreateRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)
    key: str | None = None
    description: str = ""
    color: str = "#2F81F7"
    contact_email: str = ""
    contact_phone: str = ""
    password: str = ""


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = None
    description: str | None = None
    color: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None


class ProfileSwitchRequest(BaseModel):
    key: str = Field(min_length=1)
    password: str = ""


class ProfilePasswordRequest(BaseModel):
    action: Literal["set", "clear"]
    current_password: str = ""
    new_password: str = ""


class ProfileDefaultsRequest(BaseModel):
    default_input_folder: str = ""
    default_output_folder: str = ""


class ProfileImportRequest(BaseModel):
    profile_data: dict[str, Any]


class NotebookCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class NoteCreateRequest(BaseModel):
    text: str = Field(min_length=1)


class PresetsImportRequest(BaseModel):
    presets: dict[str, dict[str, Any]]


class ScenarioSharingRequest(BaseModel):
    visibility: Literal["private", "shared", "public"]
    shared_with: list[str] = Field(default_factory=list)
    scenario_id: str | None = None


# ── Helpers ───────────────────────────────────────────────────────────────────


def _validate_profile_key(raw: str) -> str:
    key = (raw or "").strip()
    if not _PROFILE_KEY_RE.match(key):
        raise HTTPException(
            status_code=400,
            detail="Invalid profile key: use 1-40 ASCII letters, digits, '_' or '-'.",
        )
    return key


def _slugify_key(display_name: str, existing: dict[str, Any]) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", (display_name or "").strip().lower()).strip("_-")
    base = (cleaned[:32] or "user")
    candidate = base
    idx = 2
    while candidate in existing:
        candidate = f"{base[:34]}_{idx}"
        idx += 1
    return candidate


def _ensure_default_profile(cfg: ConfigManager) -> str:
    active = cfg.get_active_user()
    users = cfg.get_users()
    if active not in users:
        safe_active = active if _PROFILE_KEY_RE.match(active) else "Varsayilan"
        cfg.create_user(safe_active, safe_active, "Default workspace", "#2F81F7")
        cfg.set_active_user(safe_active)
        return safe_active
    return active


def _public_profile_dict(key: str, raw: dict[str, Any], cfg: ConfigManager) -> dict[str, Any]:
    cfg._ensure_user_security_defaults(raw)
    contact_raw = raw.get("contact")
    contact = contact_raw if isinstance(contact_raw, dict) else {}
    defaults_raw = raw.get("profile_defaults")
    defaults = defaults_raw if isinstance(defaults_raw, dict) else {}
    usage_raw = raw.get("usage_stats")
    usage = usage_raw if isinstance(usage_raw, dict) else {}
    history_raw = usage.get("history")
    history = history_raw[:50] if isinstance(history_raw, list) else []
    fav_raw = raw.get("favorite_tools")
    favorites = dict(fav_raw) if isinstance(fav_raw, dict) else {}

    presets_raw = raw.get("presets")
    presets_count = 0
    if isinstance(presets_raw, dict):
        for tool_map in presets_raw.values():
            if isinstance(tool_map, dict):
                presets_count += len(tool_map)

    notebooks_raw = raw.get("note_notebooks")
    notebooks = notebooks_raw if isinstance(notebooks_raw, dict) else {"Genel": []}
    notes_count = sum(len(v) for v in notebooks.values() if isinstance(v, list))

    return {
        "key": key,
        "display_name": str(raw.get("display_name") or key),
        "description": str(raw.get("description") or ""),
        "color": str(raw.get("color") or "#2F81F7"),
        "created_at": str(raw.get("created_at") or ""),
        "password_enabled": bool(raw.get("password_enabled")) and bool(raw.get("password_hash")),
        "password_updated_at": str(raw.get("password_updated_at") or ""),
        "contact": {
            "email": str(contact.get("email") or ""),
            "phone": str(contact.get("phone") or ""),
        },
        "profile_defaults": {
            "default_input_folder": str(defaults.get("default_input_folder") or ""),
            "default_output_folder": str(defaults.get("default_output_folder") or ""),
        },
        "usage_stats": {
            "total_runs": int(usage.get("total_runs") or 0),
            "total_steps": int(usage.get("total_steps") or 0),
            "total_processed": int(usage.get("total_processed") or 0),
            "total_errors": int(usage.get("total_errors") or 0),
            "total_bytes_processed": int(usage.get("total_bytes_processed") or 0),
            "last_run_at": str(usage.get("last_run_at") or ""),
            "history": history,
        },
        "favorite_tools": favorites,
        "presets_count": presets_count,
        "notes_count": notes_count,
        "notebooks_count": len(notebooks),
    }


def _profiles_payload(cfg: ConfigManager) -> dict[str, Any]:
    active = _ensure_default_profile(cfg)
    users = cfg.get_users()
    items = [
        _public_profile_dict(k, v, cfg)
        for k, v in users.items()
        if isinstance(v, dict)
    ]
    items.sort(key=lambda x: (0 if x["key"] == active else 1, x["display_name"].lower()))
    return {"active_user": active, "profiles": items}


def record_job_completion_in_profile(job_snapshot: dict[str, Any]) -> None:
    """Update active profile usage statistics when a processing job terminates."""
    kind = str(job_snapshot.get("kind") or "")
    if not kind or kind == "model_download":
        return
    status = str(job_snapshot.get("status") or "")
    if status not in ("completed", "failed", "cancelled"):
        return

    cfg = ConfigManager()
    active = _ensure_default_profile(cfg)
    result = job_snapshot.get("result")
    res_dict = result if isinstance(result, dict) else {}
    processed = int(res_dict.get("processed") or res_dict.get("renamed") or res_dict.get("scanned") or 0)
    failed = int(res_dict.get("failed") or 0)
    errors_list = res_dict.get("errors")
    err_count = failed or (len(errors_list) if isinstance(errors_list, list) else (1 if status == "failed" else 0))

    cfg.update_profile_usage_stats(
        active,
        {
            "tool": kind,
            "processed": processed,
            "total": processed + failed,
            "errors": err_count,
            "success": status == "completed",
            "bytes_input": 0,
        },
    )
    if kind == "scenario":
        payload = job_snapshot.get("payload")
        step_count = int(payload.get("step_count") or 1) if isinstance(payload, dict) else 1
        cfg.increment_profile_workflow_run(active, status == "completed", step_count)


def _resolve_lib_version(dist_name: str, module_name: str) -> str:
    try:
        return importlib_metadata.version(dist_name)
    except importlib_metadata.PackageNotFoundError:
        pass
    try:
        mod = sys.modules.get(module_name)
        if mod is not None:
            return str(getattr(mod, "__version__", "?"))
    except Exception:  # noqa: BLE001, S110
        pass
    return "not installed"


def _probe_runtime_info() -> dict[str, Any]:
    torch_version = "not installed"
    cuda_available = False
    cuda_device = ""
    try:
        import torch

        torch_version = str(getattr(torch, "__version__", "?"))
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            cuda_device = str(torch.cuda.get_device_name(0))
    except Exception:  # noqa: BLE001, S110
        pass

    onnx_version = "not installed"
    onnx_providers: list[str] = []
    try:
        import onnxruntime as ort

        onnx_version = str(getattr(ort, "__version__", "?"))
        onnx_providers = [str(p) for p in ort.get_available_providers()]
    except Exception:  # noqa: BLE001, S110
        pass

    return {
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "torch_version": torch_version,
        "cuda_available": cuda_available,
        "cuda_device": cuda_device,
        "onnx_version": onnx_version,
        "onnx_providers": onnx_providers,
    }


# ── Route Registration ────────────────────────────────────────────────────────


def register_profile_and_about_routes(
    app: FastAPI,
    *,
    cache_dir: Path | None = None,
    api_version: str = "0.1.0",
) -> None:
    @app.get("/api/profiles")
    def list_profiles() -> dict[str, Any]:
        return _profiles_payload(ConfigManager())

    @app.post("/api/profiles")
    def create_profile(req: ProfileCreateRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        users = cfg.get_users()
        if req.key and req.key.strip():
            key = _validate_profile_key(req.key)
            if key in users:
                raise HTTPException(status_code=409, detail=f"Profile already exists: {key}")
        else:
            key = _slugify_key(req.display_name, users)

        cfg.create_user(
            key,
            req.display_name.strip(),
            req.description.strip(),
            (req.color or "#2F81F7").strip(),
            contact_email=req.contact_email.strip(),
            contact_phone=req.contact_phone.strip(),
        )
        if req.password.strip():
            cfg.set_user_password(key, req.password)

        payload = _profiles_payload(cfg)
        return {"ok": True, "key": key, **payload}

    @app.post("/api/profiles/switch")
    def switch_profile(req: ProfileSwitchRequest) -> dict[str, Any]:
        key = _validate_profile_key(req.key)
        cfg = ConfigManager()
        users = cfg.get_users()
        if key not in users:
            raise HTTPException(status_code=404, detail=f"Profile not found: {key}")
        if cfg.is_user_password_enabled(key) and not cfg.verify_user_password(key, req.password):
            raise HTTPException(status_code=401, detail="Invalid profile password")
        cfg.set_active_user(key)
        return {"ok": True, **_profiles_payload(cfg)}

    @app.post("/api/profiles/import")
    def import_profile_json(req: ProfileImportRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        users = cfg.get_users()
        incoming = copy.deepcopy(req.profile_data)
        raw_name = str(incoming.get("name") or incoming.get("display_name") or "imported")
        new_key = _slugify_key(raw_name, users)

        incoming["name"] = new_key
        incoming["display_name"] = str(incoming.get("display_name") or new_key)
        incoming["imported_at"] = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        # Strip any imported credentials for safety
        incoming["password_enabled"] = False
        incoming["password_hash"] = ""
        incoming["password_salt"] = ""
        incoming["password_updated_at"] = ""
        cfg._ensure_user_security_defaults(incoming)

        cfg._save_profile_file(new_key, incoming)
        if "users" not in cfg._data or not isinstance(cfg._data.get("users"), dict):
            cfg._data["users"] = {}
        cfg._data["users"][new_key] = incoming
        cfg.save()
        return {"ok": True, "key": new_key, **_profiles_payload(cfg)}

    @app.get("/api/profiles/notebooks")
    def get_notebooks() -> dict[str, Any]:
        cfg = ConfigManager()
        active = _ensure_default_profile(cfg)
        return {"active_user": active, "notebooks": cfg.get_note_notebooks()}

    @app.post("/api/profiles/notebooks")
    def create_notebook(req: NotebookCreateRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        name = req.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Notebook name is required.")
        cfg.create_note_notebook(name)
        return {"ok": True, "notebooks": cfg.get_note_notebooks()}

    @app.delete("/api/profiles/notebooks/{name}")
    def delete_notebook(name: str) -> dict[str, Any]:
        clean = name.strip()
        if clean == "Genel":
            raise HTTPException(status_code=400, detail="Default 'Genel' notebook cannot be deleted.")
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        if not cfg.delete_note_notebook(clean):
            raise HTTPException(status_code=404, detail=f"Notebook not found: {clean}")
        return {"ok": True, "notebooks": cfg.get_note_notebooks()}

    @app.post("/api/profiles/notebooks/{name}/notes")
    def add_notebook_note(name: str, req: NoteCreateRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        cfg.add_note(req.text.strip(), notebook_name=name.strip() or "Genel")
        return {"ok": True, "notebooks": cfg.get_note_notebooks()}

    @app.delete("/api/profiles/notebooks/{name}/notes/{index}")
    def delete_notebook_note(name: str, index: int) -> dict[str, Any]:
        cfg = ConfigManager()
        _ensure_default_profile(cfg)
        if not cfg.delete_note(index, notebook_name=name.strip() or "Genel"):
            raise HTTPException(status_code=404, detail="Note index not found.")
        return {"ok": True, "notebooks": cfg.get_note_notebooks()}

    @app.get("/api/profiles/presets/export")
    def export_all_presets() -> dict[str, Any]:
        cfg = ConfigManager()
        active = _ensure_default_profile(cfg)
        return {"active_user": active, "presets": json_safe_deep(cfg.get_all_presets())}

    @app.post("/api/profiles/presets/import")
    def import_all_presets(req: PresetsImportRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        active = _ensure_default_profile(cfg)
        users = cfg.get_users()
        user = users[active]
        user.setdefault("presets", {})
        for tool_name, tool_presets in req.presets.items():
            if not isinstance(tool_presets, dict):
                continue
            user["presets"].setdefault(str(tool_name), {})
            user["presets"][str(tool_name)].update(json_safe_deep(tool_presets))
        cfg._save_profile_file(active, user)
        return {"ok": True, "presets": json_safe_deep(cfg.get_all_presets())}

    @app.put("/api/profiles/{key}")
    def update_profile(key: str, req: ProfileUpdateRequest) -> dict[str, Any]:
        clean_key = _validate_profile_key(key)
        cfg = ConfigManager()
        if clean_key not in cfg.get_users():
            raise HTTPException(status_code=404, detail=f"Profile not found: {clean_key}")
        kwargs: dict[str, str] = {}
        if req.display_name is not None:
            kwargs["display_name"] = req.display_name.strip()
        if req.description is not None:
            kwargs["description"] = req.description.strip()
        if req.color is not None:
            kwargs["color"] = req.color.strip()
        if req.contact_email is not None:
            kwargs["contact_email"] = req.contact_email.strip()
        if req.contact_phone is not None:
            kwargs["contact_phone"] = req.contact_phone.strip()
        cfg.update_user(clean_key, **kwargs)
        return {"ok": True, **_profiles_payload(cfg)}

    @app.delete("/api/profiles/{key}")
    def delete_profile(key: str) -> dict[str, Any]:
        clean_key = _validate_profile_key(key)
        cfg = ConfigManager()
        users = cfg.get_users()
        if clean_key not in users:
            raise HTTPException(status_code=404, detail=f"Profile not found: {clean_key}")
        if clean_key == "Varsayilan":
            raise HTTPException(status_code=400, detail="Default system profile cannot be deleted.")
        if len(users) <= 1:
            raise HTTPException(status_code=400, detail="At least one profile must remain.")

        remaining = [k for k in users if k != clean_key]
        if cfg.get_active_user() == clean_key:
            cfg.set_active_user(remaining[0])
        cfg.delete_user(clean_key)
        return {"ok": True, **_profiles_payload(cfg)}

    @app.post("/api/profiles/{key}/password")
    def update_profile_password(key: str, req: ProfilePasswordRequest) -> dict[str, Any]:
        clean_key = _validate_profile_key(key)
        cfg = ConfigManager()
        if clean_key not in cfg.get_users():
            raise HTTPException(status_code=404, detail=f"Profile not found: {clean_key}")
        if cfg.is_user_password_enabled(clean_key) and not cfg.verify_user_password(
            clean_key, req.current_password
        ):
            raise HTTPException(status_code=401, detail="Current password is incorrect")

        if req.action == "set":
            if not req.new_password.strip():
                raise HTTPException(status_code=400, detail="New password cannot be empty.")
            cfg.set_user_password(clean_key, req.new_password)
        else:
            cfg.clear_user_password(clean_key)
        return {"ok": True, **_profiles_payload(cfg)}

    @app.put("/api/profiles/{key}/defaults")
    def update_profile_defaults(key: str, req: ProfileDefaultsRequest) -> dict[str, Any]:
        clean_key = _validate_profile_key(key)
        cfg = ConfigManager()
        if clean_key not in cfg.get_users():
            raise HTTPException(status_code=404, detail=f"Profile not found: {clean_key}")
        cfg.set_profile_defaults(
            clean_key,
            default_input_folder=req.default_input_folder.strip(),
            default_output_folder=req.default_output_folder.strip(),
        )
        return {"ok": True, **_profiles_payload(cfg)}

    @app.get("/api/profiles/{key}/export")
    def export_profile_json(key: str) -> dict[str, Any]:
        clean_key = _validate_profile_key(key)
        cfg = ConfigManager()
        users = cfg.get_users()
        if clean_key not in users:
            raise HTTPException(status_code=404, detail=f"Profile not found: {clean_key}")
        safe = copy.deepcopy(users[clean_key])
        safe["password_enabled"] = False
        safe["password_hash"] = ""
        safe["password_salt"] = ""
        safe["password_updated_at"] = ""
        return {"key": clean_key, "profile": json_safe_deep(safe)}

    @app.put("/api/scenarios/{name}/sharing")
    def update_scenario_sharing(name: str, req: ScenarioSharingRequest) -> dict[str, Any]:
        cfg = ConfigManager()
        active = _ensure_default_profile(cfg)
        ok = cfg.update_scenario_sharing(
            name,
            active,
            scenario_id=req.scenario_id,
            visibility=req.visibility,
            shared_with=req.shared_with,
        )
        if not ok:
            raise HTTPException(status_code=404, detail=f"Scenario not found or not owned by active user: {name}")
        return {"ok": True, "scenarios": cfg.get_scenarios(for_user=active)}

    @app.get("/api/system/about")
    def get_system_about() -> dict[str, Any]:
        cfg = ConfigManager()
        libs = [
            {"label": "FastAPI", "version": _resolve_lib_version("fastapi", "fastapi")},
            {"label": "Uvicorn", "version": _resolve_lib_version("uvicorn", "uvicorn")},
            {"label": "OpenCV", "version": _resolve_lib_version("opencv-python", "cv2")},
            {"label": "Pillow", "version": _resolve_lib_version("Pillow", "PIL")},
            {"label": "NumPy", "version": _resolve_lib_version("numpy", "numpy")},
            {"label": "SciPy", "version": _resolve_lib_version("scipy", "scipy")},
            {"label": "Pandas", "version": _resolve_lib_version("pandas", "pandas")},
            {"label": "OpenPyXL", "version": _resolve_lib_version("openpyxl", "openpyxl")},
            {"label": "ONNX Runtime", "version": _resolve_lib_version("onnxruntime", "onnxruntime")},
            {"label": "PyTorch", "version": _resolve_lib_version("torch", "torch")},
            {"label": "Transformers", "version": _resolve_lib_version("transformers", "transformers")},
            {"label": "OpenCLIP", "version": _resolve_lib_version("open-clip-torch", "open_clip")},
        ]
        licenses = [
            {"name": "YERB Suite", "license": "Proprietary / Lab", "owner": f"© {_COPYRIGHT_YEAR} {_DEVELOPER}"},
            {"name": "Tauri v2", "license": "Apache 2.0 / MIT", "owner": "Tauri Programme"},
            {"name": "React 19", "license": "MIT", "owner": "Meta Open Source"},
            {"name": "FastAPI", "license": "MIT", "owner": "Sebastián Ramírez"},
            {"name": "OpenCV", "license": "Apache 2.0", "owner": "OpenCV Team"},
            {"name": "PyTorch", "license": "BSD-3", "owner": "Meta Platforms"},
            {"name": "ONNX Runtime", "license": "MIT", "owner": "Microsoft"},
            {"name": "Transformers", "license": "Apache 2.0", "owner": "Hugging Face"},
            {"name": "NumPy / SciPy / Pandas", "license": "BSD-3", "owner": "NumFOCUS"},
            {"name": "Pillow", "license": "HPND", "owner": "Jeffrey A. Clark"},
        ]
        return {
            "app_name": "YERB Suite",
            "version": api_version,
            "developer": _DEVELOPER,
            "copyright_year": _COPYRIGHT_YEAR,
            "email": _EMAIL,
            "github": _GITHUB,
            "runtime": _probe_runtime_info(),
            "libraries": libs,
            "licenses": licenses,
            "directories": {
                "config_dir": cfg.get_config_dir(),
                "profiles_dir": cfg.get_profiles_dir(),
                "scenarios_dir": cfg.get_scenarios_dir(),
                "logs_dir": cfg.get_logs_dir(),
                "hf_cache_dir": str(cache_dir or resolve_hf_cache_dir()),
            },
        }


__all__ = ["record_job_completion_in_profile", "register_profile_and_about_routes"]
