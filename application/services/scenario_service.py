from __future__ import annotations

"""
Thin application service for scenario CRUD flows.

Presentation callers should prefer these named helpers over calling
``app_config().*scenario*`` methods directly so persistence flows are easier
to evolve without touching UI entry points.
"""

from typing import Any

from domain.use_cases.analyzer_scenario_params import merge_analyzer_step_params
from .app_config_service import app_config

def list_scenarios(for_user: str | None = None) -> list[dict[str, Any]]:
    """Return scenario summaries for selectors."""
    return app_config().get_scenarios(for_user=for_user)

def save_scenario(
    name: str,
    steps: list[dict[str, Any]],
    in_dir: str = "",
    out_dir: str = "",
) -> bool:
    """Persist a scenario and update profile stubs."""
    return app_config().save_scenario(name, steps, in_dir, out_dir)

def load_scenario(name: str, for_user: str | None = None, scenario_id: str | None = None) -> dict[str, Any] | None:
    """Load full scenario body by name."""
    return app_config().load_scenario(name, for_user=for_user, scenario_id=scenario_id)

def delete_scenario(name: str, requester: str | None = None, scenario_id: str | None = None) -> bool:
    """Delete a scenario and related profile stubs."""
    return app_config().delete_scenario(name, requester=requester, scenario_id=scenario_id)

def export_scenario(name: str, output_path: str) -> bool:
    """Export scenario body to JSON file."""
    return app_config().export_scenario(name, output_path)

def import_scenario(input_path: str) -> str | None:
    """Import scenario body from JSON file."""
    return app_config().import_scenario(input_path)

def update_scenario_sharing(
    name: str,
    requester: str,
    *,
    scenario_id: str | None = None,
    visibility: str = "private",
    shared_with: list[str] | None = None,
) -> bool:
    """Update scenario visibility and shared-with profile list."""
    return bool(
        app_config().update_scenario_sharing(
            name,
            requester,
            scenario_id=scenario_id,
            visibility=visibility,
            shared_with=shared_with,
        )
    )


def merge_analyzer_preset_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Application-level bridge to domain analyzer preset merging.

    Panels must not import domain.use_cases directly; this helper
    enforces the Application → Domain dependency direction.
    """
    return merge_analyzer_step_params(params)
