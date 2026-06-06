from __future__ import annotations

"""
Thin application service for profile and notes flows.

Presentation callers should use these named helpers instead of direct
``app_config()`` calls to keep persistence entry points narrow.
"""

from pathlib import Path
from typing import Any

from .app_config_service import app_config

_IMAGE_SUFFIXES = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif",
    ".webp", ".gif", ".heic", ".heif", ".avif",
}

def measure_input_bytes(path: str | Path | None) -> int:
    """
    Verilen path tek dosyaysa boyutunu, klasörse içindeki görüntü
    dosyalarının toplam disk boyutunu byte cinsinden döndürür.
    Path yoksa ya da hata oluşursa 0 döner.
    """
    if not path:
        return 0
    p = Path(str(path))
    try:
        if p.is_file():
            return int(p.stat().st_size)
        if p.is_dir():
            total = 0
            for f in p.iterdir():
                try:
                    if f.is_file() and f.suffix.lower() in _IMAGE_SUFFIXES:
                        total += int(f.stat().st_size)
                except OSError:
                    pass
            return total
    except OSError:
        pass
    return 0

def get_users() -> dict[str, dict[str, Any]]:
    return app_config().get_users()

def get_active_user() -> str:
    return app_config().get_active_user()

def set_active_user(user_key: str) -> bool:
    return app_config().set_active_user(user_key)

def create_user(
    key: str,
    display_name: str,
    description: str = "",
    color: str = "#6366F1",
    *,
    contact_email: str = "",
    contact_phone: str = "",
) -> bool:
    return app_config().create_user(
        key,
        display_name,
        description,
        color,
        contact_email=contact_email,
        contact_phone=contact_phone,
    )

def update_user(user_key: str, **kwargs: Any) -> bool:
    return app_config().update_user(user_key, **kwargs)

def delete_user(user_key: str) -> bool:
    return app_config().delete_user(user_key)

def is_profile_password_enabled(user_key: str) -> bool:
    return bool(app_config().is_user_password_enabled(user_key))

def verify_profile_password(user_key: str, password: str) -> bool:
    return bool(app_config().verify_user_password(user_key, password))

def set_profile_password(user_key: str, password: str) -> bool:
    return bool(app_config().set_user_password(user_key, password))

def clear_profile_password(user_key: str) -> bool:
    return bool(app_config().clear_user_password(user_key))

def record_profile_step_usage(user_key: str, entry: dict[str, Any]) -> bool:
    return bool(app_config().update_profile_usage_stats(user_key, entry))

def record_profile_workflow_run(user_key: str, success: bool, step_count: int) -> bool:
    return bool(app_config().increment_profile_workflow_run(user_key, success, step_count))

def get_profile_defaults(user_key: str) -> dict[str, str]:
    return app_config().get_profile_defaults(user_key)

def set_profile_defaults(
    user_key: str,
    *,
    default_input_folder: str | None = None,
    default_output_folder: str | None = None,
) -> bool:
    return bool(
        app_config().set_profile_defaults(
            user_key,
            default_input_folder=default_input_folder,
            default_output_folder=default_output_folder,
        )
    )

def export_profile(user_key: str, output_path: str) -> bool:
    return app_config().export_profile(user_key, output_path)

def import_profile(input_path: str) -> str | None:
    return app_config().import_profile(input_path)

def add_note(text: str) -> bool:
    return app_config().add_note(text)

def get_notes() -> list[dict[str, Any]]:
    return app_config().get_notes()

def delete_note(index: int) -> bool:
    return app_config().delete_note(index)

def get_note_notebooks() -> dict[str, list[dict[str, Any]]]:
    return app_config().get_note_notebooks()

def create_note_notebook(notebook_name: str) -> bool:
    return bool(app_config().create_note_notebook(notebook_name))

def delete_note_notebook(notebook_name: str) -> bool:
    return bool(app_config().delete_note_notebook(notebook_name))

def add_note_to_notebook(text: str, notebook_name: str) -> bool:
    return bool(app_config().add_note(text, notebook_name=notebook_name))

def get_notes_for_notebook(notebook_name: str) -> list[dict[str, Any]]:
    return app_config().get_notes(notebook_name=notebook_name)

def delete_note_from_notebook(index: int, notebook_name: str) -> bool:
    return bool(app_config().delete_note(index, notebook_name=notebook_name))

def get_all_presets() -> dict[str, dict[str, Any]]:
    return app_config().get_all_presets()

def export_all_presets(output_path: str) -> bool:
    return bool(app_config().export_all_presets(output_path))

def import_all_presets(input_path: str) -> bool:
    return bool(app_config().import_all_presets(input_path))
