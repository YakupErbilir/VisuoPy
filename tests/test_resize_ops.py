"""Tests for domain/use_cases/resize_ops.py. Run from src: python -m unittest tests.test_resize_ops -v"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PIL import Image

from domain.use_cases import resize_ops as ro

class TestFormatHelpers(unittest.TestCase):
    def test_clean_resize_format(self) -> None:
        self.assertEqual(ro.clean_resize_format("jpeg"), "JPEG")
        self.assertEqual(ro.clean_resize_format(".png"), "PNG")
        self.assertEqual(ro.clean_resize_format(None), "JPEG")

    def test_extension_for_output_format(self) -> None:
        self.assertEqual(ro.extension_for_output_format("PNG"), ".png")
        self.assertEqual(ro.extension_for_output_format("UNKNOWN"), ".jpg")

    def test_should_convert_to_rgb_for_jpeg(self) -> None:
        self.assertTrue(ro.should_convert_to_rgb_for_jpeg("RGBA", "JPEG"))
        self.assertFalse(ro.should_convert_to_rgb_for_jpeg("RGB", "JPEG"))
        self.assertFalse(ro.should_convert_to_rgb_for_jpeg("RGBA", "PNG"))

class TestTransformAndResize(unittest.TestCase):
    def test_fixed_size_stretch(self) -> None:
        img = Image.new("RGB", (100, 50), color=(200, 10, 10))
        out, tw, th = ro.transform_and_resize_pil(
            img,
            vert_to_hor=False,
            hor_to_vert=False,
            rotate_deg=0,
            size_mode="px",
            width=10,
            height=20,
            ratio=100,
            resize_method="stretch",
        )
        self.assertEqual((tw, th), (10, 20))
        self.assertEqual(out.size, (10, 20))

    def test_ratio_mode(self) -> None:
        img = Image.new("RGB", (100, 100), color="gray")
        out, tw, th = ro.transform_and_resize_pil(
            img,
            vert_to_hor=False,
            hor_to_vert=False,
            rotate_deg=0,
            size_mode="ratio",
            width=1,
            height=1,
            ratio=50,
            resize_method="stretch",
        )
        self.assertEqual((tw, th), (50, 50))
        self.assertEqual(out.size, (50, 50))

    def test_crop_mode(self) -> None:
        img = Image.new("RGB", (80, 40), color="blue")
        out, tw, th = ro.transform_and_resize_pil(
            img,
            vert_to_hor=False,
            hor_to_vert=False,
            rotate_deg=0,
            size_mode="px",
            width=20,
            height=20,
            ratio=100,
            resize_method="crop",
        )
        self.assertEqual(out.size, (20, 20))

if __name__ == "__main__":
    unittest.main()
