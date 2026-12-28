"""
Excel mapping helpers for AI Driven image classification.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

@dataclass(frozen=True)
class ExcelMapRow:
    key: str
    label: str

def load_excel_label_map(
    excel_path: str,
    *,
    sheet_name: str = "",
    key_col: str = "filename",
    label_col: str = "label",
) -> tuple[dict[str, str], list[str]]:
    """
    Return normalized mapping ``filename_lower -> label`` and warnings.
    """
    import pandas as pd

    warnings: list[str] = []
    p = Path((excel_path or "").strip())
    if not p.is_file():
        raise FileNotFoundError(f"Excel file not found: {p}")

    sheet = (sheet_name or "").strip() or 0
    df = pd.read_excel(p, sheet_name=sheet)
    cols = {str(c).strip().lower(): c for c in df.columns}
    key_col_real = cols.get(key_col.strip().lower())
    label_col_real = cols.get(label_col.strip().lower())
    if key_col_real is None or label_col_real is None:
        raise ValueError(
            f"Required columns missing: key='{key_col}', label='{label_col}'"
        )

    mapping: dict[str, str] = {}
    for _, row in df.iterrows():
        raw_k = row.get(key_col_real)
        raw_l = row.get(label_col_real)
        if bool(pd.isna(raw_k)) or bool(pd.isna(raw_l)):
            continue
        key_raw = str(raw_k).strip()
        label_raw = str(raw_l).strip()
        if not key_raw or not label_raw:
            continue
        k = key_raw.lower()
        if k in mapping and mapping[k] != label_raw:
            warnings.append(f"Duplicate key override: {key_raw}")
        mapping[k] = label_raw

    return mapping, warnings

def resolve_label_from_excel_map(filename: str, label_map: dict[str, str], fallback: str) -> str:
    raw = (filename or "").strip()
    key = raw.lower()
    if key in label_map:
        return label_map[key]
    stem = Path(raw).stem.lower()
    if stem in label_map:
        return label_map[stem]
    return fallback

