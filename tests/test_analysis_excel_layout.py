"""Tests for ``domain/use_cases/analysis_excel_layout.py``."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from domain.use_cases import analysis_excel_layout as lay

class TestExcelLayoutHelpers(unittest.TestCase):
    def test_summary_drops_nested(self) -> None:
        rows = lay.build_summary_dataframe_rows(
            [
                {
                    "Filename": "a.jpg",
                    "Width_px": 100,
                    "Object_Detections": [{"class_id": 0}],
                    "Segmentation_Class_Percentages": {"Class_0": 50.0},
                    "Mean_Luminance": 1.2,
                }
            ]
        )
        self.assertNotIn("Object_Detections", rows[0])
        self.assertNotIn("Segmentation_Class_Percentages", rows[0])
        self.assertEqual(rows[0]["Filename"], "a.jpg")

    def test_order_summary_columns(self) -> None:
        cols = ["Mean_Luminance", "Filename", "Width_px", "Height_px"]
        self.assertEqual(
            lay.order_summary_columns(cols),
            ["Filename", "Width_px", "Height_px", "Mean_Luminance"],
        )

    def test_order_summary_columns_detection_and_segmentation_blocks(self) -> None:
        cols = [
            "Mean_Luminance",
            "Filename",
            "Object_Detections_Class_Summary",
            "Width_px",
            "Segmentation_Error",
            "Object_Detection_Count",
            "Height_px",
            "Segmentation_Classes",
            "BLIP_caption",
        ]
        ordered = lay.order_summary_columns(cols)
        self.assertEqual(
            ordered,
            [
                "Filename",
                "Width_px",
                "Height_px",
                "Object_Detection_Count",
                "Object_Detections_Class_Summary",
                "Segmentation_Classes",
                "Segmentation_Error",
                "BLIP_caption",
                "Mean_Luminance",
            ],
        )

    def test_detection_rows_flat(self) -> None:
        r = [
            {
                "Filename": "x.jpg",
                "Object_Detections": [
                    {"bbox": [1, 2, 3, 4], "class_id": 0, "confidence": 0.9},
                ],
            }
        ]
        det = lay.build_detection_table_rows(r)
        self.assertEqual(len(det), 1)
        self.assertEqual(det[0]["Sinif_adi"], "person")
        self.assertEqual(det[0]["x1"], 1)
        self.assertEqual(det[0]["y2"], 4)

    def test_detection_rows_prefers_rtdetr_class_name(self) -> None:
        """RT-DETR / HF: ``class_name`` must win over YOLO COCO id mapping."""
        r = [
            {
                "Filename": "z.jpg",
                "Object_Detections": [
                    {
                        "bbox": [0, 0, 10, 10],
                        "class_id": 2,
                        "class_name": "airplane",
                        "confidence": 0.95,
                    },
                ],
            }
        ]
        det = lay.build_detection_table_rows(r)
        self.assertEqual(len(det), 1)
        self.assertEqual(det[0]["Sinif_adi"], "airplane")

    def test_segmentation_long(self) -> None:
        r = [
            {
                "Filename": "s.jpg",
                "Segmentation_Class_Percentages": {"Class_1": 12.5, "Class_2": 3.0},
            }
        ]
        seg = lay.build_segmentation_long_rows(r)
        self.assertEqual(len(seg), 2)
        self.assertEqual({row["Filename"] for row in seg}, {"s.jpg"})

    def test_yolo_coco_class_name(self) -> None:
        self.assertEqual(lay.yolo_coco_class_name(0), "person")
        self.assertTrue(lay.yolo_coco_class_name(99).startswith("Sınıf_"))

class TestExcelLayoutWorkbookRoundTrip(unittest.TestCase):
    def test_multisheet_xlsx_via_csv_export_writer(self) -> None:
        import pandas as pd

        from domain.use_cases.analysis_csv_export import write_analyzer_workbook_sheets

        results = [
            {
                "Filename": "a.jpg",
                "Width_px": 640,
                "Height_px": 480,
                "Object_Detection_Count": 1,
                "Object_Detections": [
                    {"bbox": [10, 20, 30, 40], "class_id": 2, "confidence": 0.88},
                ],
                "Segmentation_Classes": 2,
                "Segmentation_Class_Percentages": {"Class_0": 80.0, "Class_1": 20.0},
            }
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "t.xlsx"
            with pd.ExcelWriter(path, engine="openpyxl") as wr:
                write_analyzer_workbook_sheets(wr, results)
            oz = pd.read_excel(path, sheet_name=lay.SHEET_SUMMARY)
            self.assertNotIn("Object_Detections", oz.columns)
            det = pd.read_excel(path, sheet_name=lay.SHEET_DETECTIONS)
            self.assertEqual(len(det), 1)
            self.assertEqual(det.loc[0, "Sinif_adi"], "car")
            seg = pd.read_excel(path, sheet_name=lay.SHEET_SEGMENTATION)
            self.assertEqual(len(seg), 2)

if __name__ == "__main__":
    unittest.main()
