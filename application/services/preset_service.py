from __future__ import annotations

"""
Thin application service for preset CRUD flows.

Presentation callers should use these named helpers instead of direct
``app_config().*preset*`` access to keep persistence entry points narrow.
"""

from typing import Any

from .app_config_service import app_config

def get_presets(tool_key: str) -> dict[str, Any]:
    """Return preset mapping for a tool key."""
    return app_config().get_presets(tool_key)

def save_preset(tool_key: str, name: str, params: dict[str, Any]) -> bool:
    """Persist or update a preset for a tool key."""
    return app_config().save_preset(tool_key, name, params)

def delete_preset(tool_key: str, name: str) -> bool:
    """Delete a preset for a tool key."""
    return app_config().delete_preset(tool_key, name)
