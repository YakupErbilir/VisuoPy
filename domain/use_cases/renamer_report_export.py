"""Renamer report Excel export — pure domain logic (no Qt / no UI signals)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

_SHEET_MAX = 31


def export_renamer_report(
    path: str,
    undo_log: list,
    extras: dict,
    labels: dict[str, str],
) -> None:
    """
    Write a renamer Excel report to ``path``.

    :param path: Target file path.
    :param undo_log: List of ``{"old": str, "new": str}`` entries.
    :param extras: Dict with optional keys ``not_found``, ``skipped``, ``errors``.
    :param labels: Translation dict with keys:
        ``sheet``, ``sheet_issues``, ``old_name``, ``new_name``,
        ``old_path``, ``new_path``, ``category``, ``detail``,
        ``cat_not_found``, ``cat_skipped``, ``cat_errors``.
    :raises Exception: forwarded from openpyxl / IO errors.
    """
    wb = Workbook()
    ws = wb.active
    if ws is None:
        ws = wb.create_sheet()

    sheet_title = labels.get("sheet", "Rename Report")
    ws.title = sheet_title[:_SHEET_MAX] if len(sheet_title) > _SHEET_MAX else sheet_title

    headers = [
        labels.get("old_name", "Old Name"),
        labels.get("new_name", "New Name"),
        labels.get("old_path", "Old Path"),
        labels.get("new_path", "New Path"),
    ]
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="3B82F6", end_color="3B82F6", fill_type="solid"
    )
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
    for row_idx, entry in enumerate(undo_log, start=2):
        old_p = Path(entry["old"])
        new_p = Path(entry["new"])
        ws.cell(row=row_idx, column=1, value=old_p.name)
        ws.cell(row=row_idx, column=2, value=new_p.name)
        ws.cell(row=row_idx, column=3, value=str(old_p))
        ws.cell(row=row_idx, column=4, value=str(new_p))
    for col_letter in ("A", "B", "C", "D"):
        ws.column_dimensions[col_letter].width = 44

    issue_rows = []
    for cat, label_key in (
        ("not_found", "cat_not_found"),
        ("skipped", "cat_skipped"),
        ("errors", "cat_errors"),
    ):
        for row in extras.get(cat, []) or []:
            issue_rows.append(
                (
                    labels.get(label_key, cat),
                    row.get("old_name", ""),
                    row.get("new_name", ""),
                    row.get("detail", ""),
                )
            )
    if issue_rows:
        ws2 = wb.create_sheet(
            labels.get("sheet_issues", "Issues")[:_SHEET_MAX]
        )
        ih = [
            labels.get("category", "Category"),
            labels.get("old_name", "Old Name"),
            labels.get("new_name", "New Name"),
            labels.get("detail", "Detail"),
        ]
        for col, h in enumerate(ih, 1):
            c = ws2.cell(row=1, column=col, value=h)
            c.font = header_font
            c.fill = header_fill
        for r, tup in enumerate(issue_rows, start=2):
            for c, val in enumerate(tup, start=1):
                ws2.cell(row=r, column=c, value=val)
        for col_letter in ("A", "B", "C", "D"):
            ws2.column_dimensions[col_letter].width = 36

    wb.save(path)
    wb.close()
