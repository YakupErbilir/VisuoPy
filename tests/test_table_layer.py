"""Unit tests for shared table layer (models + view helpers)."""

from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel, QTableView

from utils.table_models import HashReportModel, PreviewPairsModel
from utils.table_view_utils import (
    ColumnWidthPersistence,
    TableHintController,
    sync_table_cap_hint,
    sync_table_empty_hint,
)

class TestTableViewUtils(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_sync_helpers_toggle_visibility(self) -> None:
        empty = QLabel()
        cap = QLabel()

        sync_table_empty_hint(empty, 0)
        self.assertTrue(empty.isVisible())
        sync_table_empty_hint(empty, 3)
        self.assertFalse(empty.isVisible())

        sync_table_cap_hint(cap, (10, 25))
        self.assertTrue(cap.isVisible())
        self.assertIn("10", cap.text())
        self.assertIn("25", cap.text())
        sync_table_cap_hint(cap, None)
        self.assertFalse(cap.isVisible())
        self.assertEqual(cap.text(), "")

    def test_table_hint_controller_refresh_texts_calls_header_callback(self) -> None:
        title = QLabel("x")
        empty = QLabel("y")
        cap = QLabel()
        called = {"count": 0}

        def _cb() -> None:
            called["count"] += 1

        ctrl = TableHintController(
            title,
            empty,
            cap,
            title_tr_key="hash_results",
            empty_tr_key="hash_table_empty_hint",
            header_refresh_callback=_cb,
        )
        ctrl.refresh_texts()
        self.assertEqual(called["count"], 1)
        self.assertNotEqual(title.text(), "x")
        self.assertNotEqual(empty.text(), "y")

    def test_column_width_persistence_restore_and_save(self) -> None:
        table = QTableView()
        model = PreviewPairsModel()
        model.set_pairs([("old", "new")])
        table.setModel(model)
        table.setColumnWidth(0, 140)
        table.setColumnWidth(1, 220)

        with (
            patch("utils.table_view_utils.get_settings", return_value={"k": [180, 260]}),
            patch("utils.table_view_utils.save_settings") as save_mock,
        ):
            p = ColumnWidthPersistence(table, "k", min_width=48, interval_ms=1)
            p.restore()
            self.assertEqual(table.columnWidth(0), 180)
            self.assertEqual(table.columnWidth(1), 260)

            p.save()
            saved_payload = save_mock.call_args.args[0]
            self.assertEqual(saved_payload["k"], [180, 260])

class TestTableModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    @staticmethod
    def _smoke_row_count() -> int:
        raw = os.getenv("YERB_TABLE_SMOKE_ROWS", "10000")
        try:
            n = int(raw)
        except ValueError:
            n = 10000
        return max(100, min(50000, n))

    def test_hash_report_model_basic_shape_and_display_data(self) -> None:
        model = HashReportModel()
        self.assertEqual(model.columnCount(), 7)
        self.assertEqual(model.rowCount(), 0)

        row = {
            "Original": "a.jpg",
            "Copy": "a_copy.jpg",
            "Type": "exact",
            "MD5": "abc",
            "SHA256": "def",
            "Similarity": "100",
            "Action": "report",
        }
        model.set_rows([row])
        self.assertEqual(model.rowCount(), 1)
        for col in range(model.columnCount()):
            idx = model.index(0, col)
            self.assertIsInstance(model.data(idx, Qt.ItemDataRole.DisplayRole), str)

        self.assertIsNotNone(
            model.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
        )
        self.assertEqual(
            model.headerData(0, Qt.Orientation.Vertical, Qt.ItemDataRole.DisplayRole), 1
        )
        self.assertIsNone(model.data(QModelIndex(), Qt.ItemDataRole.DisplayRole))
        model.clear()
        self.assertEqual(model.rowCount(), 0)

    def test_preview_pairs_model_roles_and_headers(self) -> None:
        model = PreviewPairsModel()
        model.set_pairs([("old1", "new1"), ("old2", "new2")])

        self.assertEqual(model.rowCount(), 2)
        self.assertEqual(model.columnCount(), 2)
        self.assertEqual(
            model.data(model.index(0, 0), Qt.ItemDataRole.DisplayRole), "old1"
        )
        self.assertEqual(
            model.data(model.index(0, 1), Qt.ItemDataRole.DisplayRole), "new1"
        )
        fg = model.data(model.index(0, 1), Qt.ItemDataRole.ForegroundRole)
        self.assertIsInstance(fg, QColor)
        self.assertIsNone(model.data(model.index(0, 0), Qt.ItemDataRole.ForegroundRole))
        self.assertIsNotNone(
            model.headerData(1, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
        )
        model.refresh_headers()
        model.clear()
        self.assertEqual(model.rowCount(), 0)

    def test_large_dataset_smoke_performance(self) -> None:
        """Kırılgan olmayan smoke: büyük veri seti modelde sorunsuz işlenmeli."""
        n = self._smoke_row_count()

        hash_rows = [
            {
                "Original": f"img_{i}.jpg",
                "Copy": f"img_{i}_copy.jpg",
                "Type": "exact",
                "MD5": f"md5_{i}",
                "SHA256": f"sha_{i}",
                "Similarity": "100",
                "Action": "report",
            }
            for i in range(n)
        ]
        preview_rows = [(f"old_{i}.jpg", f"new_{i}.jpg") for i in range(n)]

        h = HashReportModel()
        p = PreviewPairsModel()
        t0 = time.perf_counter()
        h.set_rows(hash_rows)
        p.set_pairs(preview_rows)
        elapsed = time.perf_counter() - t0

        self.assertEqual(h.rowCount(), n)
        self.assertEqual(p.rowCount(), n)
        # Geniş eşik: performans regresyonu alarmı, CI flakiness riski düşük.
        self.assertLess(elapsed, 5.0)

if __name__ == "__main__":
    unittest.main()
