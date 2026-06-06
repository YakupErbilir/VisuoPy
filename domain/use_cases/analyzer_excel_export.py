"""
Analyzer Excel export domain service.
Extracted from AnalyzerPanel to enforce SoC (Separation of Concerns).
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment

from domain.use_cases import analysis_excel_layout as _analysis_excel_layout
from domain.use_cases.analysis_csv_export import write_analyzer_workbook_sheets

def export_analyzer_excel(save_path: str, results: list[dict[str, Any]]) -> None:
    """Write analyzer results to a styled Excel workbook."""
    summary_df = pd.DataFrame(
        _analysis_excel_layout.build_summary_dataframe_rows(results)
    )
    if not summary_df.empty and len(summary_df.columns) > 0:
        summary_df = summary_df[
            _analysis_excel_layout.order_summary_columns(
                list(summary_df.columns))
        ]

    # Outlier detection (2 SD) on summary columns
    outlier_df = None
    outlier_cols = ["Mean_Luminance", "RMS_Contrast", "Visual_Complexity_Entropy"]
    if len(summary_df) > 1 and any(
            c in summary_df.columns for c in outlier_cols):
        flags = pd.DataFrame()
        for col in outlier_cols:
            if col in summary_df.columns:
                mean, std = summary_df[col].mean(), summary_df[col].std()
                if std > 0:
                    flags[f"{col}_Outlier"] = (
                        (summary_df[col] - mean).abs() > 2 * std)
        if not flags.empty:
            mask = flags.any(axis=1)
            if mask.any():
                outlier_df = summary_df[mask].copy()
                for col in flags.columns:
                    outlier_df[col] = flags[mask][col]

    hdr_font = Font(bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="1E1B4B")
    hdr_align = Alignment(horizontal="center")

    with pd.ExcelWriter(save_path, engine="openpyxl") as wr:
        write_analyzer_workbook_sheets(wr, results)
        if outlier_df is not None and not outlier_df.empty:
            outlier_df.to_excel(wr, index=False, sheet_name="Outliers (2 SD)")

        for sheet_name in wr.sheets:
            ws = wr.sheets[sheet_name]
            for col in ws.columns:
                max_w = max(
                    (len(str(c.value)) for c in col if c.value),
                    default=10)
                ws.column_dimensions[col[0].column_letter].width = \
                    min(max_w + 4, 50)
            for cell in ws[1]:
                cell.font = hdr_font
                cell.fill = hdr_fill
                cell.alignment = hdr_align
