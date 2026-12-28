"""Tests for Morph domain logic and static/dynamic morph workers."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from domain.morph.affine_warper import morph_triangle
from domain.morph.alpha_blender import (
    ease_in,
    ease_linear,
    ease_out,
    ease_sigmoid,
    get_alpha,
)
from domain.morph.delaunay_triangulator import (
    calculate_delaunay_triangles,
    get_mean_landmarks,
)
from domain.morph.landmark_detector import (
    LandmarkDetector,
    boundary_points,
    ensure_boundary_points,
)
from domain.morph.metadata_writer import write_metadata
from domain.morph.morph_engine import MorphEngine


def _make_synthetic_face_png(path: Path, shift_x: int, color: tuple[int, int, int]) -> None:
    img = np.zeros((96, 96, 3), dtype=np.uint8)
    img[:, :] = (32, 36, 44)
    cv2.circle(img, (48 + shift_x, 48), 28, color, -1)
    cv2.circle(img, (38 + shift_x, 40), 5, (240, 240, 240), -1)
    cv2.circle(img, (58 + shift_x, 40), 5, (240, 240, 240), -1)
    cv2.ellipse(img, (48 + shift_x, 58), (12, 6), 0, 0, 180, (220, 180, 180), 2)
    ok = cv2.imwrite(str(path), img)
    if not ok:
        raise RuntimeError(f"Could not write synthetic test image: {path}")


class TestMorphDomain(unittest.TestCase):
    def test_boundary_points_and_ensure_boundary_points(self) -> None:
        bpts = boundary_points(100, 80)
        self.assertEqual(len(bpts), 8)
        self.assertIn([0.0, 0.0], bpts)
        self.assertIn([99.0, 79.0], bpts)

        interior = np.array([[10.0, 10.0], [50.0, 40.0], [80.0, 60.0]], dtype=np.float32)
        with_bounds = ensure_boundary_points(interior, 100, 80)
        self.assertEqual(with_bounds.shape, (11, 2))

        # Calling a second time must be idempotent.
        idempotent = ensure_boundary_points(with_bounds, 100, 80)
        self.assertEqual(idempotent.shape, (11, 2))
        np.testing.assert_allclose(with_bounds, idempotent)

        with self.assertRaises(ValueError):
            ensure_boundary_points(np.array([1.0, 2.0, 3.0]), 100, 80)

    def test_landmark_detector_fallbacks_and_dlib_guards(self) -> None:
        det_dlib = LandmarkDetector("dlib")
        # dlib is an optional dependency; without dlib + model it falls back cleanly.
        self.assertIn(det_dlib.engine, ("opencv", "mediapipe", "dlib"))

        det_cv = LandmarkDetector("opencv")
        self.assertEqual(det_cv.engine, "opencv")
        sample = np.full((64, 64, 3), 120, dtype=np.uint8)
        self.assertIsNone(det_cv._detect_dlib(sample))

        pts_full = det_cv.detect_landmarks(sample, include_boundary=True)
        pts_core = det_cv.detect_landmarks(sample, include_boundary=False)
        self.assertIsNotNone(pts_full)
        self.assertIsNotNone(pts_core)
        assert pts_full is not None and pts_core is not None
        self.assertEqual(pts_core.shape, (68, 2))
        self.assertEqual(pts_full.shape, (76, 2))

        class _Pt:
            def __init__(self, x: float, y: float) -> None:
                self.x = x
                self.y = y

        class _Shape:
            def part(self, idx: int) -> _Pt:
                return _Pt(float((idx % 8) * 6 + 8), float((idx // 8) * 6 + 8))

        det_stub = LandmarkDetector("opencv")
        det_stub.detector = lambda _gray, _upsample: ["rect0"]
        det_stub.predictor = lambda _gray, _rect: _Shape()
        stub_pts = det_stub._detect_dlib(sample, include_boundary=True)
        self.assertIsNotNone(stub_pts)
        assert stub_pts is not None
        self.assertEqual(stub_pts.shape, (76, 2))

    def test_easing_triangulation_warper_and_morph_engine(self) -> None:
        self.assertAlmostEqual(ease_linear(0.25), 0.25)
        self.assertAlmostEqual(ease_in(0.5), 0.25)
        self.assertAlmostEqual(ease_out(0.5), 0.75)
        self.assertEqual(ease_sigmoid(0.0), 0.0)
        self.assertEqual(ease_sigmoid(1.0), 1.0)
        self.assertAlmostEqual(ease_sigmoid(0.5), 0.5)
        self.assertEqual(get_alpha(0, 5, "linear"), 0.0)
        self.assertEqual(get_alpha(4, 5, "ease-out"), 1.0)

        lm1 = np.array([[10.0, 10.0], [50.0, 10.0], [50.0, 50.0], [10.0, 50.0]], dtype=np.float32)
        lm2 = lm1 + 4.0
        mean_lm = get_mean_landmarks(lm1, lm2)
        tris = calculate_delaunay_triangles(mean_lm)
        self.assertGreaterEqual(len(tris), 2)

        img1 = np.full((64, 64, 3), 40.0, dtype=np.float32)
        img2 = np.full((64, 64, 3), 200.0, dtype=np.float32)
        out = np.zeros_like(img1)
        t1 = [lm1[0], lm1[1], lm1[2]]
        t2 = [lm2[0], lm2[1], lm2[2]]
        tm = [mean_lm[0], mean_lm[1], mean_lm[2]]
        morph_triangle(img1, img2, out, t1, t2, tm, 0.5)
        self.assertGreater(float(out.max()), 0.0)

        engine = MorphEngine("opencv")
        self.assertEqual(engine.engine_name, "opencv")
        bgr_a = np.full((64, 64, 3), 50, dtype=np.uint8)
        bgr_b = np.full((80, 72, 3), 180, dtype=np.uint8)
        morphed = engine.generate_morph_frame(bgr_a, bgr_b, 0.5)
        self.assertEqual(morphed.shape, (64, 64, 3))
        self.assertEqual(morphed.dtype, np.uint8)

    def test_universal_topology_engines_and_mismatched_fit_modes(self) -> None:
        # Non-face object images with vastly different dimensions & aspect ratios
        obj_a = np.full((180, 320, 3), 24, dtype=np.uint8)
        cv2.rectangle(obj_a, (70, 30), (250, 150), (60, 180, 220), -1)
        obj_b = np.full((240, 120, 3), 220, dtype=np.uint8)
        cv2.circle(obj_b, (60, 120), 42, (200, 70, 90), -1)

        for eng_name in ("auto", "grid", "contour"):
            det = LandmarkDetector(eng_name)
            self.assertEqual(det.engine, eng_name)
            pts_full = det.detect_landmarks(obj_a, include_boundary=True)
            pts_core = det.detect_landmarks(obj_b, include_boundary=False)
            self.assertIsNotNone(pts_full)
            self.assertIsNotNone(pts_core)
            assert pts_full is not None and pts_core is not None
            self.assertEqual(pts_full.shape, (76, 2))
            self.assertEqual(pts_core.shape, (68, 2))

        eng = MorphEngine("contour")
        lm_a = eng.get_landmarks(obj_a, include_boundary=True)
        lm_b = eng.get_landmarks(obj_b, include_boundary=True)
        assert lm_a is not None and lm_b is not None

        for mode in ("match_a", "contain_pad", "cover_crop"):
            n1, n2, p1, p2 = eng.normalize_pair(
                obj_a,
                obj_b,
                lm_a,
                lm_b,
                target_size=(160, 120),
                fit_mode=mode,
            )
            self.assertEqual(n1.shape, (120, 160, 3))
            self.assertEqual(n2.shape, (120, 160, 3))
            # Boundary anchors must not duplicate when normalizing from different sizes
            self.assertEqual(p1.shape, (76, 2))
            self.assertEqual(p2.shape, (76, 2))
            frame = eng.generate_morph_frame(n1, n2, 0.5, p1, p2)
            self.assertEqual(frame.shape, (120, 160, 3))

    def test_metadata_writer(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            meta_path = Path(tmpdir) / "meta.json"
            write_metadata(str(meta_path), {"type": "static", "steps": 5})
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["type"], "static")
            self.assertEqual(loaded["steps"], 5)
            self.assertIn("created_at", loaded)


if __name__ == "__main__":
    unittest.main()
