"""
Unit tests for domain/use_cases/analyzer_metrics.py (no Qt, no ONNX sessions).

Run from `src`:  python -m unittest tests.test_analyzer_metrics -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

# Project root = parent of `tests/`

from domain.use_cases import analyzer_metrics as am

class TestNapsCategories(unittest.TestCase):
    def test_lengths(self) -> None:
        self.assertEqual(len(am.get_naps_categories(4)), 4)
        self.assertEqual(len(am.get_naps_categories(9)), 9)
        self.assertEqual(len(am.get_naps_categories(21)), 21)
        self.assertGreater(len(am.get_naps_categories(30)), 21)

    def test_imagenet_1k_labels_when_bundled(self) -> None:
        cats = am.get_naps_categories(1000)
        self.assertEqual(len(cats), 1000)
        if cats[0] != "tench":
            return
        self.assertEqual(cats[-1], "toilet tissue")
        self.assertTrue(all("Sınıf_" not in c and "sınıf_" not in c for c in cats))

    def test_imagenet_1001_background_prefix(self) -> None:
        cats = am.get_naps_categories(1001)
        self.assertEqual(len(cats), 1001)
        if cats[0] != "arkaplan":
            return
        self.assertEqual(cats[1], "tench")

class TestPreprocessTensors(unittest.TestCase):
    def test_imagenet_nchw(self) -> None:
        bgr = np.zeros((16, 16, 3), dtype=np.uint8)
        bgr[:] = (10, 100, 200)
        t = am.preprocess_imagenet_nchw_bgr(bgr)
        self.assertEqual(t.shape, (1, 3, 224, 224))
        self.assertEqual(t.dtype, np.float32)
        self.assertTrue(np.isfinite(t).all())

    def test_imagenet_large_image_stays_float32(self) -> None:
        rng = np.random.default_rng(0)
        bgr = rng.integers(0, 255, (4000, 4000, 3), dtype=np.uint8)
        t = am.preprocess_imagenet_nchw_bgr(bgr)
        self.assertEqual(t.dtype, np.float32)

    def test_classifier_square_size_from_onnx_nchw(self) -> None:
        class _In:
            shape = (1, 3, 384, 384)

        class _Sess:
            def get_inputs(self) -> list:
                return [_In()]

        self.assertEqual(am.classifier_square_size_from_onnx_session(_Sess()), 384)

    def test_classifier_square_size_from_onnx_nhwc(self) -> None:
        class _In:
            shape = (1, 256, 256, 3)

        class _Sess:
            def get_inputs(self) -> list:
                return [_In()]

        self.assertEqual(am.classifier_square_size_from_onnx_session(_Sess()), 256)

    def test_yolo_nchw(self) -> None:
        bgr = np.zeros((32, 32, 3), dtype=np.uint8)
        t = am.preprocess_yolo_nchw_bgr(bgr, sz=640)
        self.assertEqual(t.shape, (1, 3, 640, 640))
        self.assertEqual(t.dtype, np.float32)

    def test_seg_nchw(self) -> None:
        bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        t = am.preprocess_seg_nchw_bgr(bgr, sz=512)
        self.assertEqual(t.shape, (1, 3, 512, 512))
        self.assertEqual(t.dtype, np.float32)

    def test_seg_nhwc_layout(self) -> None:
        bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        t = am.preprocess_seg_input_bgr(bgr, 64, layout="nhwc")
        self.assertEqual(t.shape, (1, 64, 64, 3))
        self.assertEqual(t.dtype, np.float32)

    def test_onnx_image_layout_from_session(self) -> None:
        class _Sess:
            def __init__(self, shape: tuple) -> None:
                self._shape = shape

            def get_inputs(self) -> list:
                class _I:
                    pass

                i = _I()
                i.shape = self._shape
                return [i]

        self.assertEqual(
            am.onnx_image_layout_from_session(_Sess((1, 3, 128, 128))), "nchw")
        self.assertEqual(
            am.onnx_image_layout_from_session(_Sess((1, 128, 128, 3))), "nhwc")

class TestClassificationScoresToProbabilities(unittest.TestCase):
    def test_softmax_from_logits(self) -> None:
        logits = np.array([2.0, 8.0, 1.0], dtype=np.float32)
        p = am.classification_scores_to_probabilities(logits)
        self.assertEqual(p.shape, (3,))
        self.assertAlmostEqual(float(np.sum(p)), 1.0, places=5)
        self.assertLessEqual(float(np.max(p)), 1.001)

    def test_pass_through_when_already_prob_simplex(self) -> None:
        probs = np.array([0.1, 0.2, 0.7], dtype=np.float32)
        p = am.classification_scores_to_probabilities(probs)
        np.testing.assert_allclose(p, probs, rtol=1e-5, atol=1e-5)

class TestClassificationRows(unittest.TestCase):
    def test_mobilenet_row(self) -> None:
        probs = np.array([0.1, 0.7, 0.1, 0.1], dtype=np.float32)
        cats = ["a", "b", "c", "d"]
        row = am.mobilenet_classification_row(probs, cats)
        self.assertEqual(row["MobileNet_Category"], "b")
        self.assertAlmostEqual(row["MobileNet_Confidence"], 0.7, places=4)
        self.assertTrue(len(row["MobileNet_Top3"]) > 0)
        self.assertIn("70.00%", row["MobileNet_Top3"])

    def test_mobilevit_row(self) -> None:
        probs = np.array([0.2, 0.8], dtype=np.float32)
        row = am.mobilevit_classification_row(probs, ["x", "y"])
        self.assertEqual(row["MobileViT_Class"], "y")

    def test_imagenet_hq_row(self) -> None:
        probs = np.array([0.1, 0.7, 0.1, 0.1], dtype=np.float32)
        cats = ["a", "b", "c", "d"]
        row = am.imagenet_hq_classification_row(probs, cats)
        self.assertEqual(row["ImageNetHQ_Category"], "b")
        self.assertAlmostEqual(row["ImageNetHQ_Confidence"], 0.7, places=4)

class TestYoloSegmentationRows(unittest.TestCase):
    def test_yolo_no_detection_low_conf(self) -> None:
        preds = np.random.randn(6, 4).astype(np.float32) * 0.01
        preds[4, :] = 0.1
        row = am.yolo_detections_row(preds, 100, 200)
        self.assertEqual(row["Object_Detection_Count"], 0)
        self.assertEqual(row["Object_Detections"], [])

    def test_segmentation_stats(self) -> None:
        out = np.zeros((3, 4, 4), dtype=np.float32)
        out[0, :, :] = 1.0
        out[1, :2, :2] = 5.0
        row = am.segmentation_stats_row(out)
        self.assertIn("Segmentation_Classes", row)
        self.assertIn("Segmentation_Class_Percentages", row)

    def test_segmentation_stats_nchw_batch_one(self) -> None:
        out = np.zeros((1, 3, 4, 4), dtype=np.float32)
        out[0, 2, :, :] = 10.0
        row = am.segmentation_stats_row(out)
        self.assertEqual(row["Segmentation_Classes"], 1)
        pct = row["Segmentation_Class_Percentages"]
        self.assertAlmostEqual(pct["Class_2"], 100.0, places=2)

class TestSaliencyAndSf(unittest.TestCase):
    def test_itti_koch_shape(self) -> None:
        bgr = np.zeros((24, 32, 3), dtype=np.uint8)
        bgr[:, :] = (50, 100, 150)
        smap = am.itti_koch_saliency_numpy(bgr)
        self.assertEqual(smap.shape[:2], bgr.shape[:2])
        self.assertTrue(np.isfinite(smap).all())

    def test_sf_slope_finite_on_gradient(self) -> None:
        g = np.linspace(0, 1, 64, dtype=np.float32)
        gray = np.tile(g, (64, 1))
        slope = am.compute_sf_slope(gray)
        self.assertTrue(np.isfinite(slope))

    def test_saliency_row_keys(self) -> None:
        smap = np.ones((10, 10), dtype=np.float32) * 0.5
        row = am.saliency_row_from_map(smap, 10, 10)
        for k in ("Saliency_Peak", "Saliency_Mean", "Saliency_Center_Bias"):
            self.assertIn(k, row)

class TestOnnxBranchMerge(unittest.TestCase):
    def test_yolo_missing_model_message(self) -> None:
        row: dict = {}
        bgr = np.zeros((10, 12, 3), dtype=np.uint8)
        am.merge_onnx_branch_columns_into_row(
            row,
            {"object_detection"},
            bgr,
            image_h=10,
            image_w=12,
            detection_mode="quality",
        )
        self.assertEqual(row["Object_Detection"], "Model not loaded")

    def test_object_detection_off_writes_disabled(self) -> None:
        row: dict = {}
        bgr = np.zeros((10, 12, 3), dtype=np.uint8)
        am.merge_onnx_branch_columns_into_row(
            row,
            {"object_detection"},
            bgr,
            image_h=10,
            image_w=12,
            detection_mode="off",
        )
        self.assertEqual(row["Object_Detection"], "RT-DETR disabled")
        self.assertEqual(row["Object_Detection_Count"], 0)

    def test_mobilevit_without_session(self) -> None:
        row = {}
        bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        am.merge_onnx_branch_columns_into_row(
            row,
            {"classification_mobilevit"},
            bgr,
            image_h=8,
            image_w=8,
        )
        self.assertEqual(row["MobileViT_Error"], "ONNX model not loaded")

    def test_imagenet_hq_without_session(self) -> None:
        row = {}
        bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        am.merge_onnx_branch_columns_into_row(
            row,
            {"classification_imagenet_hq"},
            bgr,
            image_h=8,
            image_w=8,
        )
        self.assertEqual(row["ImageNetHQ_Error"], "ONNX model not loaded")

    def test_rtdetr_detections_row_class_summary(self) -> None:
        dets = [
            {"bbox": [0, 0, 2, 2], "confidence": 0.9, "class_id": 1, "class_name": "dog"},
            {"bbox": [1, 1, 3, 3], "confidence": 0.8, "class_id": 2, "class_name": "cat"},
            {"bbox": [2, 2, 4, 4], "confidence": 0.7, "class_id": 1, "class_name": "dog"},
        ]
        row = am.rtdetr_detections_row(dets)
        self.assertEqual(row["Object_Detection_Count"], 3)
        self.assertEqual(len(row["Object_Detections"]), 3)
        self.assertEqual(row["Object_Detections_Class_Summary"], "dog, cat")

    def test_merge_quality_rtdetr_passes_threshold(self) -> None:
        class _MockRtdetr:
            def __init__(self) -> None:
                self.last_threshold: float | None = None

            def detect(self, bgr, *, image_h, image_w, threshold=0.35):
                self.last_threshold = threshold
                return [
                    {
                        "bbox": [0, 0, 1, 1],
                        "confidence": 0.91,
                        "class_id": 42,
                        "class_name": "traffic light",
                    }
                ]

        row: dict = {}
        bgr = np.zeros((10, 12, 3), dtype=np.uint8)
        mock = _MockRtdetr()
        am.merge_onnx_branch_columns_into_row(
            row,
            {"object_detection"},
            bgr,
            image_h=10,
            image_w=12,
            detection_mode="quality",
            rtdetr_detector=mock,
            detection_threshold=0.42,
        )
        self.assertEqual(mock.last_threshold, 0.42)
        self.assertEqual(row["Object_Detection_Count"], 1)
        self.assertEqual(row["Object_Detections"][0]["class_name"], "traffic light")
        self.assertEqual(row["Object_Detections_Class_Summary"], "traffic light")

    def test_saliency_map_fallback_without_opencv_model(self) -> None:
        bgr = np.zeros((16, 20, 3), dtype=np.uint8)
        smap = am.saliency_map_from_opencv_or_numpy(bgr, None)
        self.assertEqual(smap.shape[:2], bgr.shape[:2])

class TestComputeNumpyMetrics(unittest.TestCase):
    def test_basic_row(self) -> None:
        bgr = np.zeros((20, 30, 3), dtype=np.uint8)
        bgr[:] = (40, 80, 120)
        metrics = {"mean_luminance", "aspect_ratio", "rms_contrast"}
        row = am.compute_numpy_metrics(
            metrics, Path("_nonexistent_unused_.png"), bgr,
            face_cascade=None, saliency_map=None,
        )
        self.assertIn("Mean_Luminance", row)
        self.assertIn("Aspect_Ratio", row)
        self.assertIn("RMS_Contrast", row)
        self.assertAlmostEqual(row["Aspect_Ratio"], 30 / 20, places=4)

if __name__ == "__main__":
    unittest.main()
