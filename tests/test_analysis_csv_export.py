"""Tests for scenario analyzer CSV / Excel export helpers."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from domain.use_cases import analysis_excel_layout as layout
from domain.use_cases.analysis_csv_export import (
    write_scenario_analysis_csv,
    write_scenario_analysis_xlsx,
)

class TestAnalysisCsvExport(unittest.TestCase):
    def test_empty_results_placeholder(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            p = write_scenario_analysis_csv(out, [], clock=lambda: datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
            self.assertEqual(p.name, "analysis_20260102_030405.csv")
            self.assertEqual(p.read_text(encoding="utf-8"), "No results\n")

    def test_writes_rows(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            rows = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
            p = write_scenario_analysis_csv(
                out,
                rows,
                clock=lambda: datetime(2026, 4, 19, 12, 0, 0, tzinfo=timezone.utc),
            )
            text = p.read_text(encoding="utf-8")
            self.assertIn("a", text)
            self.assertIn("1", text)
            self.assertIn("2", text)

class TestAnalysisXlsxExport(unittest.TestCase):
    def test_empty_results_note_sheet(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            p = write_scenario_analysis_xlsx(
                out,
                [],
                clock=lambda: datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
            )
            self.assertEqual(p.name, "analysis_20260102_030405.xlsx")
            df = pd.read_excel(p, sheet_name=layout.SHEET_SUMMARY)
            self.assertEqual(len(df), 1)
            self.assertIn("note", df.columns)

    def test_writes_rows(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            rows = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
            p = write_scenario_analysis_xlsx(
                out,
                rows,
                clock=lambda: datetime(2026, 4, 19, 12, 0, 0, tzinfo=timezone.utc),
            )
            df = pd.read_excel(p, sheet_name=layout.SHEET_SUMMARY)
            self.assertEqual(len(df), 2)
            self.assertListEqual(list(df["a"]), [1, 2])

if __name__ == "__main__":
    unittest.main()
