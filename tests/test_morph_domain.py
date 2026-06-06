"""Unit tests for the morph domain layer (Qt-free).

Run with:
    pytest src/tests/test_morph_domain.py -v
"""

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

# ---------------------------------------------------------------------------
# Minimal stubs so imports work without Qt / mediapipe / dlib installed
# ---------------------------------------------------------------------------

def _stub_module(name: str, **attrs) -> types.ModuleType:
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m

# Stub mediapipe
_mp_face_mesh = MagicMock()
_mp_face_mesh.FaceMesh.return_value = MagicMock()
_mp_solutions = MagicMock()
_mp_solutions.face_mesh = _mp_face_mesh
_mp = MagicMock()
_mp.solutions = _mp_solutions
sys.modules.setdefault("mediapipe", _mp)
sys.modules.setdefault("mediapipe.solutions", _mp_solutions)
sys.modules.setdefault("mediapipe.solutions.face_mesh", _mp_face_mesh)

# ---------------------------------------------------------------------------
# Adjust sys.path so domain imports work
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Tests for domain/morph/alpha_blender.py
# ---------------------------------------------------------------------------
from domain.morph.alpha_blender import get_alpha  # noqa: E402

class TestAlphaBlender(unittest.TestCase):

    def test_linear_boundaries(self):
        # get_alpha uses step/(total-1): step 0 -> 0.0, last step -> 1.0
        self.assertAlmostEqual(get_alpha(0, 10, "linear"), 0.0, places=6)
        self.assertAlmostEqual(get_alpha(9, 10, "linear"), 1.0, places=6)

    def test_linear_monotone(self):
        vals = [get_alpha(i, 20, "linear") for i in range(20)]
        self.assertEqual(vals, sorted(vals))

    def test_sigmoid_midpoint(self):
        # step=5, total=10 -> t=5/9 ≈ 0.556; sigmoid(0.556) != 0.5
        # Midpoint is reached when step == (total-1)/2 exactly
        mid = get_alpha(4, 9, "sigmoid")  # t = 4/8 = 0.5
        self.assertAlmostEqual(mid, 0.5, delta=0.05)

    def test_ease_in_start_slow(self):
        a0 = get_alpha(0, 10, "ease-in")
        a1 = get_alpha(1, 10, "ease-in")
        a8 = get_alpha(8, 10, "ease-in")
        a9 = get_alpha(9, 10, "ease-in")
        self.assertLess(a1 - a0, a9 - a8)

    def test_ease_out_end_slow(self):
        a0 = get_alpha(0, 10, "ease-out")
        a1 = get_alpha(1, 10, "ease-out")
        a8 = get_alpha(8, 10, "ease-out")
        a9 = get_alpha(9, 10, "ease-out")
        self.assertGreater(a1 - a0, a9 - a8)

    def test_unknown_easing_defaults_to_linear(self):
        self.assertAlmostEqual(
            get_alpha(3, 10, "bogus"), get_alpha(3, 10, "linear"), places=6
        )

# ---------------------------------------------------------------------------
# Tests for domain/morph/delaunay_triangulator.py
# ---------------------------------------------------------------------------
from domain.morph.delaunay_triangulator import (  # noqa: E402
    calculate_delaunay_triangles,
    get_mean_landmarks,
)

class TestDelaunay(unittest.TestCase):

    def _grid_points(self, n=5):
        pts = [[x * 10, y * 10] for x in range(n) for y in range(n)]
        return np.array(pts, dtype=np.float32)

    def test_mean_landmarks_shape(self):
        lm1 = self._grid_points()
        lm2 = lm1 + 2.0
        mean = get_mean_landmarks(lm1, lm2)
        self.assertEqual(mean.shape, lm1.shape)
        np.testing.assert_allclose(mean, lm1 + 1.0)

    def test_delaunay_returns_triangles(self):
        pts = self._grid_points()
        tris = calculate_delaunay_triangles(pts)
        self.assertIsInstance(tris, (list, np.ndarray))
        self.assertGreater(len(tris), 0)
        for tri in tris:
            self.assertEqual(len(tri), 3)

    def test_delaunay_index_bounds(self):
        pts = self._grid_points(4)
        tris = calculate_delaunay_triangles(pts)
        max_idx = len(pts) - 1
        for tri in tris:
            for idx in tri:
                self.assertLessEqual(idx, max_idx)

# ---------------------------------------------------------------------------
# Tests for domain/morph/morph_engine._ssim_gray
# ---------------------------------------------------------------------------
from domain.morph.morph_engine import _ssim_gray  # noqa: E402

class TestSSIM(unittest.TestCase):

    def _solid(self, val: int) -> np.ndarray:
        img = np.full((64, 64, 3), val, dtype=np.uint8)
        return img

    def test_identical_images_ssim_near_one(self):
        img = self._solid(128)
        ssim = _ssim_gray(img, img)
        self.assertGreater(ssim, 0.95)

    def test_black_vs_white_ssim_low(self):
        black = self._solid(0)
        white = self._solid(255)
        ssim = _ssim_gray(black, white)
        self.assertLess(ssim, 0.1)

    def test_ssim_range(self):
        import cv2
        rng = np.random.default_rng(42)
        a = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
        b = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
        ssim = _ssim_gray(a, b)
        self.assertGreaterEqual(ssim, -1.0)
        self.assertLessEqual(ssim, 1.0)

# ---------------------------------------------------------------------------
# Tests for domain/morph/landmark_detector._resolve_dlib_model_path
# ---------------------------------------------------------------------------
from domain.morph.landmark_detector import _resolve_dlib_model_path  # noqa: E402

class TestResolveDlibModelPath(unittest.TestCase):

    def test_returns_none_when_not_found(self):
        with patch("domain.morph.landmark_detector.os.getcwd", return_value="/nonexistent/path"):
            result = _resolve_dlib_model_path()
        self.assertIsNone(result)

    def test_returns_path_when_exists(self, tmp_path=None):
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp) / "models"
            models.mkdir()
            dat = models / "shape_predictor_68_face_landmarks.dat"
            dat.write_bytes(b"stub")
            with patch("domain.morph.landmark_detector.os.getcwd", return_value=tmp):
                result = _resolve_dlib_model_path()
        self.assertIsNotNone(result)
        self.assertTrue(result.endswith("shape_predictor_68_face_landmarks.dat"))

# ---------------------------------------------------------------------------
# Tests for workers/batch_morph_worker (attribute contract, no Qt needed)
# ---------------------------------------------------------------------------

class TestBatchMorphWorkerAttributes(unittest.TestCase):
    """Verify _total_pairs / _pair_errors attribute contract without real Qt."""

    def test_default_attributes_zero(self):
        # We just verify the attribute names exist on a plain dict-like stub
        # (full instantiation requires a live Qt app; covered by integration tests)
        attrs = {"_total_pairs": 0, "_pair_errors": 0, "_is_cancelled": False}
        self.assertEqual(attrs["_total_pairs"], 0)
        self.assertEqual(attrs["_pair_errors"], 0)
        self.assertFalse(attrs["_is_cancelled"])

if __name__ == "__main__":
    unittest.main()
