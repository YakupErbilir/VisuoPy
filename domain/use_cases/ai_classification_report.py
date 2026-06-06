"""
Report/manifest writers for AI classification worker.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import pandas as pd

def _ts(clock: Callable[[], datetime] | None = None) -> str:
    now = (clock or datetime.now)()
    return now.strftime("%Y%m%d_%H%M%S")

def write_classification_report_xlsx(
    output_dir: Path,
    rows: list[dict[str, Any]],
    *,
    clock: Callable[[], datetime] | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    p = output_dir / f"classification_report_{_ts(clock)}.xlsx"
    df = pd.DataFrame(rows or [{"status": "empty", "message": "No rows"}])
    df.to_excel(p, index=False)
    return p

def write_classification_manifest_json(
    output_dir: Path,
    payload: dict[str, Any],
    *,
    clock: Callable[[], datetime] | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    p = output_dir / f"classification_manifest_{_ts(clock)}.json"
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p

