from __future__ import annotations

from pathlib import Path
from typing import Any, TypedDict

class ScenarioStepFinishedPayload(TypedDict, total=False):
    """Normalized scenario step outcome for event_bus / logs (optional fields for tooling)."""

    source: str
    step_index: int
    tool: str
    success: bool
    processed: int
    total: int
    bytes_input: int
    input_path: str
    output_path: str
    error: str | None
    detail: dict[str, Any]

class ScenarioWorkflowFinishedPayload(TypedDict, total=False):
    source: str
    workflow_success: bool
    step_count: int
    ok_count: int
    cancelled: bool
    processed: int
    total: int
    errors: int

def scenario_step_started_payload(
    *,
    step_index: int,
    tool: str,
    input_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    return {
        "source": "scenario",
        "step_index": step_index,
        "tool": tool,
        "input_path": str(input_path),
        "output_path": str(output_path),
    }

def scenario_step_outcome(
    *,
    step_index: int,
    tool: str,
    success: bool,
    detail: dict[str, Any],
    input_path: Path,
    output_path: Path,
    bytes_input: int = 0,
) -> ScenarioStepFinishedPayload:
    err: str | None = None
    if not success:
        err = str(detail.get("error", "unknown")) if isinstance(detail, dict) else "unknown"
    processed = 0
    total = 0
    if isinstance(detail, dict):
        processed = int(detail.get("processed", 0) or 0)
        total = int(detail.get("total", 0) or 0)
    return {
        "source": "scenario",
        "step_index": step_index,
        "tool": tool,
        "success": success,
        "processed": processed,
        "total": total,
        "bytes_input": max(0, int(bytes_input or 0)),
        "input_path": str(input_path),
        "output_path": str(output_path),
        "error": err,
        "detail": detail,
    }

def scenario_workflow_finished_payload(
    *,
    workflow_success: bool,
    step_count: int,
    ok_count: int,
    cancelled: bool,
    processed: int = 0,
    total: int = 0,
    errors: int = 0,
) -> ScenarioWorkflowFinishedPayload:
    return {
        "source": "scenario",
        "workflow_success": workflow_success,
        "step_count": step_count,
        "ok_count": ok_count,
        "cancelled": cancelled,
        "processed": int(processed),
        "total": int(total),
        "errors": int(errors),
    }
