"""Register BasicSR compatibility with torchvision 0.26+ (removed ``functional_tensor``)."""

from __future__ import annotations

import sys
import types

def register_torchvision_basicsr_shim() -> None:
    """
    BasicSR 1.4.x ``degradations`` imports
    ``torchvision.transforms.functional_tensor.rgb_to_grayscale``; that submodule
    was removed. Delegate to ``torchvision.transforms.functional`` if missing.
    """
    if "torchvision.transforms.functional_tensor" in sys.modules:
        return
    try:
        import torchvision.transforms.functional_tensor  # noqa: F401

        return
    except ModuleNotFoundError:
        pass
    import torchvision.transforms.functional as TF

    mod = types.ModuleType("torchvision.transforms.functional_tensor")
    mod.rgb_to_grayscale = TF.rgb_to_grayscale
    sys.modules["torchvision.transforms.functional_tensor"] = mod
