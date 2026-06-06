"""Pure-Python tests for IQE loader filename heuristics (no basicsr/torch import required)."""

from __future__ import annotations

import unittest

from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
    dual_pixel_task_from_filename,
    swinir_kwargs_from_filename,
)

class TestBasicsrIqeFilenameHelpers(unittest.TestCase):
    def test_dual_pixel_from_filename(self) -> None:
        self.assertTrue(dual_pixel_task_from_filename("dual_pixel_defocus_deblurring.pth"))
        self.assertFalse(dual_pixel_task_from_filename("motion_deblurring.pth"))

    def test_swinir_kwargs_colordn(self) -> None:
        k = swinir_kwargs_from_filename(
            "005_colorDN_DFWB_s128w8_SwinIR-M_noise25.pth"
        )
        self.assertIsNotNone(k)
        assert k is not None
        self.assertEqual(k["upscale"], 1)
        self.assertEqual(k["window_size"], 8)
        self.assertEqual(k["embed_dim"], 60)

    def test_swinir_kwargs_realsr_rejected(self) -> None:
        self.assertIsNone(
            swinir_kwargs_from_filename(
                "003_realSR_BSRGAN_DFO_s64w8_SwinIR-M_x4_GAN.pth"
            )
        )

if __name__ == "__main__":
    unittest.main()
