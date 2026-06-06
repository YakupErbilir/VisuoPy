from __future__ import annotations

"""Thin application service for settings read/write and import/export flows."""

import json
from typing import Any

from .app_config_service import app_config
from .config_paths_service import get_config_dir, get_profiles_dir, get_scenarios_dir
import shutil
import zipfile
from pathlib import Path

def get_settings() -> dict[str, Any]:
    """Return persisted settings map from config payload."""
    cfg = app_config()
    return dict(cfg._data.get("settings", {}))

def save_settings(settings: dict[str, Any]) -> None:
    """Persist settings map into config payload and flush to disk."""
    cfg = app_config()
    cfg._data["settings"] = settings
    cfg.save()

def save_window_state(window_maximized: bool, window_width: int, window_height: int) -> None:
    """Persist main window geometry flags into settings payload."""
    cfg = app_config()
    if "settings" not in cfg._data:
        cfg._data["settings"] = {}
    cfg._data["settings"]["window_maximized"] = window_maximized
    if not window_maximized:
        cfg._data["settings"]["window_width"] = window_width
        cfg._data["settings"]["window_height"] = window_height
    cfg.save()

def export_all_config(path: str) -> None:
    """Export full config payload to JSON."""
    cfg = app_config()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg._data, f, indent=2, ensure_ascii=False)

def import_all_config(path: str) -> None:
    """Import full config payload from JSON and flush to disk."""
    cfg = app_config()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cfg._data.update(data)
    cfg.save()

def create_backup_archive(output_zip_path: str) -> None:
    """Create backup zip with config/profiles/scenarios JSON files."""
    with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        config_dir = get_config_dir()
        for file in Path(config_dir).glob("*.json"):
            zipf.write(file, f"config/{file.name}")

        profiles_dir = get_profiles_dir()
        for file in Path(profiles_dir).glob("*.json"):
            zipf.write(file, f"profiles/{file.name}")

        scenarios_dir = get_scenarios_dir()
        for file in Path(scenarios_dir).glob("*.json"):
            zipf.write(file, f"scenarios/{file.name}")

def restore_backup_archive(input_zip_path: str) -> None:
    """Restore backup zip into config parent folder with pre-restore copy."""
    config_dir = get_config_dir()
    parent_dir = Path(config_dir).parent
    backup_old = config_dir + "_backup_before_restore"
    shutil.copytree(config_dir, backup_old, dirs_exist_ok=True)

    # Clear target folders before extract to avoid stale files surviving restore.
    for folder_name in ("config", "profiles", "scenarios"):
        target = parent_dir / folder_name
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)

    with zipfile.ZipFile(input_zip_path, "r") as zipf:
        zipf.extractall(parent_dir)
