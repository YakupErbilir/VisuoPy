"""IQE: torchvision–BasicSR uyumluluk şimi regresyonu."""

from __future__ import annotations

import unittest

class TestTorchvisionBasicsrShim(unittest.TestCase):
    def test_shim_exposes_rgb_to_grayscale(self) -> None:
        from utils.torchvision_basicsr_shim import register_torchvision_basicsr_shim

        register_torchvision_basicsr_shim()
        import torchvision.transforms.functional_tensor as ft

        self.assertTrue(callable(ft.rgb_to_grayscale))

if __name__ == "__main__":
    unittest.main()
