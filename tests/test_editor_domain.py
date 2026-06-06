"""Tests for editor-related domain use cases. Run from src: python -m unittest tests.test_editor_domain -v"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from domain.use_cases import editor_io as eio
from domain.use_cases.editor_batch_pass1 import (
    EditorBatchPass1Acc,
    editor_batch_pass1_add_image,
    editor_batch_pass1_finalize,
    editor_batch_pass1_needs,
)
from domain.use_cases.editor_batch_pass2 import apply_batch_pass2_spatial_lab
from domain.use_cases.editor_color_tail import (
    apply_gamma_grayscale_padding,
    apply_pipeline_gamma_step,
    apply_pipeline_grayscale_step,
    apply_pipeline_padding_step,
    apply_pipeline_rgb_step,
    apply_rgb_offsets_if_enabled,
)
from domain.use_cases.editor_legacy_transform import apply_legacy_ui_flags
from domain.use_cases.editor_postprocess import (
    apply_chromatic_if_enabled,
    apply_lms_opponent_if_enabled,
    apply_simultaneous_if_enabled,
)

def _small_bgr(h: int = 16, w: int = 16) -> np.ndarray:
    rng = np.random.default_rng(42)
    return rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)

class TestEditorIO(unittest.TestCase):
    def test_decode_missing_returns_none(self) -> None:
        self.assertIsNone(eio.decode_bgr_from_path(Path("/nonexistent/path/___no_file___.png")))

    def test_encode_decode_roundtrip_png(self) -> None:
        bgr = _small_bgr(12, 10)
        fd, raw = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        path = Path(raw)
        try:
            self.assertTrue(eio.encode_bgr_to_path(bgr, path))
            loaded = eio.decode_bgr_from_path(path)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.shape, bgr.shape)
            loaded_exif = eio.decode_bgr_from_path(
                path, apply_exif_orientation=True)
            self.assertIsNotNone(loaded_exif)
            assert loaded_exif is not None
            self.assertEqual(loaded_exif.shape, bgr.shape)
        finally:
            path.unlink(missing_ok=True)

    def test_encode_unsupported_suffix_uses_png_encoding(self) -> None:
        bgr = np.zeros((4, 4, 3), dtype=np.uint8)
        fd, raw = tempfile.mkstemp(suffix=".weird_ext")
        os.close(fd)
        path = Path(raw)
        try:
            self.assertTrue(eio.encode_bgr_to_path(bgr, path))
            self.assertTrue(path.stat().st_size > 0)
        finally:
            path.unlink(missing_ok=True)

class TestColorTail(unittest.TestCase):
    def test_rgb_offsets_disabled_identity(self) -> None:
        bgr = _small_bgr()
        out = apply_rgb_offsets_if_enabled(bgr, {})
        self.assertTrue(np.array_equal(out, bgr))

    def test_rgb_offsets_applies_bgr_order(self) -> None:
        bgr = np.zeros((2, 2, 3), dtype=np.uint8)
        out = apply_rgb_offsets_if_enabled(
            bgr,
            {"do_rgb": True, "r_val": 10, "g_val": 20, "b_val": 30},
        )
        self.assertEqual(int(out[0, 0, 0]), 30)
        self.assertEqual(int(out[0, 0, 1]), 20)
        self.assertEqual(int(out[0, 0, 2]), 10)

    def test_gamma_changes_pixels(self) -> None:
        bgr = np.full((4, 4, 3), 128, dtype=np.uint8)
        out = apply_gamma_grayscale_padding(bgr, {"do_gamma": True, "gamma_val": 2.0})
        self.assertEqual(out.shape, bgr.shape)
        self.assertFalse(np.array_equal(out, bgr))

    def test_grayscale_three_channels(self) -> None:
        bgr = _small_bgr(8, 8)
        out = apply_gamma_grayscale_padding(bgr, {"do_grayscale": True})
        self.assertEqual(out.shape, bgr.shape)
        g0 = int(out[0, 0, 0])
        self.assertEqual(int(out[0, 0, 1]), g0)
        self.assertEqual(int(out[0, 0, 2]), g0)

    def test_padding_expands_canvas(self) -> None:
        bgr = np.zeros((4, 6, 3), dtype=np.uint8)
        out = apply_gamma_grayscale_padding(
            bgr,
            {"do_padding": True, "pad_width": 20, "pad_height": 12, "pad_color": [0, 0, 255]},
        )
        self.assertEqual(out.shape, (12, 20, 3))

    def test_pipeline_steps(self) -> None:
        bgr = np.zeros((3, 3, 3), dtype=np.uint8)
        r = apply_pipeline_rgb_step(bgr, {"r": 1, "g": 2, "b": 3})
        self.assertEqual(int(r[0, 0, 2]), 1)
        g = apply_pipeline_gamma_step(bgr, {"val": 1.5})
        self.assertEqual(g.shape, bgr.shape)
        gs = apply_pipeline_grayscale_step(bgr)
        self.assertEqual(gs.shape, bgr.shape)
        pad = apply_pipeline_padding_step(bgr, {"width": 10, "height": 8})
        self.assertEqual(pad.shape[:2], (8, 10))

class TestPostprocessGuards(unittest.TestCase):
    def test_chromatic_disabled(self) -> None:
        bgr = _small_bgr()
        out = apply_chromatic_if_enabled(bgr, {"enabled": False})
        self.assertIs(out, bgr)

    def test_simultaneous_disabled(self) -> None:
        bgr = _small_bgr()
        out = apply_simultaneous_if_enabled(bgr, {"enabled": False})
        self.assertIs(out, bgr)

    def test_lms_opponent_disabled(self) -> None:
        bgr = _small_bgr()
        out = apply_lms_opponent_if_enabled(bgr, {"enabled": False})
        self.assertIs(out, bgr)

class TestLegacyTransform(unittest.TestCase):
    def test_default_params_preserves_shape(self) -> None:
        bgr = _small_bgr(10, 12)
        out = apply_legacy_ui_flags(bgr, {})
        self.assertEqual(out.shape, bgr.shape)
        self.assertEqual(out.dtype, np.uint8)

class TestBatchPass1(unittest.TestCase):
    def test_needs_sf_mode0(self) -> None:
        self.assertTrue(
            editor_batch_pass1_needs({"do_sf": True, "sf_batch_mode": 0})
        )

    def test_finalize_sf_after_two_same_shape(self) -> None:
        acc = EditorBatchPass1Acc()
        p = {"do_sf": True, "sf_batch_mode": 0}
        b1 = _small_bgr(8, 8)
        b2 = _small_bgr(8, 8)
        self.assertEqual(editor_batch_pass1_add_image(acc, b1, p), "ok")
        self.assertEqual(editor_batch_pass1_add_image(acc, b2, p), "ok")
        r = editor_batch_pass1_finalize(acc, p)
        self.assertNotEqual(r, "no_spectrum")
        assert isinstance(r, tuple)
        mean_amp, _, _ = r
        self.assertIsNotNone(mean_amp)
        assert mean_amp is not None
        self.assertEqual(mean_amp.shape, (8, 8))

    def test_size_mismatch_keeps_first_spectrum(self) -> None:
        acc = EditorBatchPass1Acc()
        p = {"do_sf": True, "sf_batch_mode": 0}
        self.assertEqual(editor_batch_pass1_add_image(acc, _small_bgr(4, 4), p), "ok")
        self.assertEqual(
            editor_batch_pass1_add_image(acc, _small_bgr(8, 8), p), "sf_size_mismatch"
        )
        r = editor_batch_pass1_finalize(acc, p)
        self.assertNotEqual(r, "no_spectrum")
        assert isinstance(r, tuple)
        self.assertEqual(r[0].shape, (4, 4))

    def test_no_spectrum_when_sf_required_but_empty(self) -> None:
        acc = EditorBatchPass1Acc()
        p = {"do_sf": True, "sf_batch_mode": 0}
        self.assertEqual(editor_batch_pass1_finalize(acc, p), "no_spectrum")

class TestBatchPass2(unittest.TestCase):
    def test_defaults_lab_roundtrip_shape(self) -> None:
        bgr = _small_bgr(14, 18)
        out = apply_batch_pass2_spatial_lab(
            bgr,
            {},
            mean_amp=None,
            global_l_mean=50.0,
            global_l_std=15.0,
        )
        self.assertEqual(out.shape, bgr.shape)
        self.assertEqual(out.dtype, np.uint8)

if __name__ == "__main__":
    unittest.main()
