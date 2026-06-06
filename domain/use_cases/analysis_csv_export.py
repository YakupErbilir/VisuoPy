"""
Write analyzer result dict rows to CSV or Excel (scenario step export).

CSV path uses stdlib only. Excel uses pandas + openpyxl (same stack as Hash export).
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

_DEFAULT_SHEET = "Analysis"

def write_analyzer_workbook_sheets(
    writer: Any,
    results: list[dict[str, Any]],
) -> None:
    """
    Shared Excel body: ``Özet`` (one row per image, no nested JSON columns),
    optional ``Tespitler`` (one row per YOLO box), optional ``Segmentasyon``
    (long-format class percentages).
    """
    import pandas as pd

    from domain.use_cases import analysis_excel_layout as layout

    if not results:
        pd.DataFrame([{"note": "No results"}]).to_excel(
            writer, sheet_name=layout.SHEET_SUMMARY, index=False
        )
        return

    sum_rows = layout.build_summary_dataframe_rows(results)
    df_sum = pd.DataFrame(sum_rows)
    if not df_sum.empty and len(df_sum.columns) > 0:
        df_sum = df_sum[layout.order_summary_columns(list(df_sum.columns))]
    df_sum.to_excel(writer, sheet_name=layout.SHEET_SUMMARY, index=False)

    det_rows = layout.build_detection_table_rows(results)
    if det_rows:
        pd.DataFrame(det_rows).to_excel(
            writer, sheet_name=layout.SHEET_DETECTIONS, index=False
        )

    seg_rows = layout.build_segmentation_long_rows(results)
    if seg_rows:
        pd.DataFrame(seg_rows).to_excel(
            writer, sheet_name=layout.SHEET_SEGMENTATION, index=False
        )

def write_scenario_analysis_xlsx(
    output_dir: Path,
    results: list[dict[str, Any]],
    *,
    clock: Callable[[], datetime] | None = None,
    sheet_name: str = _DEFAULT_SHEET,
) -> Path:
    """
    Write ``analysis_YYYYMMDD_HHMMSS.xlsx`` under ``output_dir``.

    Multi-sheet layout (``Özet`` + optional ``Tespitler`` / ``Segmentasyon``).
    ``sheet_name`` is kept for API compatibility but ignored (summary sheet
    name is fixed in ``analysis_excel_layout``).
    """
    import pandas as pd

    _ = sheet_name  # legacy parameter

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    now = clock or datetime.now
    ts = now().strftime("%Y%m%d_%H%M%S")
    xlsx_path = output_dir / f"analysis_{ts}.xlsx"

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        write_analyzer_workbook_sheets(writer, results)

    return xlsx_path

def write_scenario_analysis_csv(
    output_dir: Path,
    results: list[dict[str, Any]],
    *,
    clock: Callable[[], datetime] | None = None,
) -> Path:
    """
    Write ``analysis_YYYYMMDD_HHMMSS.csv`` under ``output_dir``.

    Empty ``results`` writes a single line ``No results`` (legacy behavior).
    """
    output_dir = Path(output_dir)
    now = clock or datetime.now
    ts = now().strftime("%Y%m%d_%H%M%S")
    csv_path = output_dir / f"analysis_{ts}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        if results:
            writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)
        else:
            f.write("No results\n")
    return csv_path
