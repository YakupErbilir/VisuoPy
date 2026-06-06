#!/usr/bin/env python3
"""
DeepLabV3-ResNet50 (COCO/VOC ağırlıkları) → ONNX.

Analyzer ``preprocess_seg_input_bgr`` ile uyum: NCHW, ImageNet mean/std, RGB.

  pip install torch torchvision onnx
  python tools/export_deeplab_resnet50_onnx.py

Çıktı: ``src/models/deeplabv3_resnet50.onnx``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

def _src_root() -> Path:
    return Path(__file__).resolve().parent.parent

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--size", type=int, default=512, help="Kare giriş kenarı (px)")
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Çıktı .onnx (varsayılan: models/deeplabv3_resnet50.onnx)",
    )
    p.add_argument("--opset", type=int, default=17)
    args = p.parse_args()

    try:
        import torch
        import torch.nn as nn
        from torchvision.models.segmentation import (
            deeplabv3_resnet50,
            DeepLabV3_ResNet50_Weights,
        )
    except ImportError:
        print("Gerekli: pip install torch torchvision onnx", file=sys.stderr)
        return 1

    src = _src_root()
    out_path = args.out or (src / "models" / "deeplabv3_resnet50.onnx")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    weights = DeepLabV3_ResNet50_Weights.DEFAULT
    base = deeplabv3_resnet50(weights=weights)
    base.eval()

    class SegOut(nn.Module):
        """ONNX tek çıktı: logits [N, C, H, W]"""

        def __init__(self, inner: nn.Module):
            super().__init__()
            self.inner = inner

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            y = self.inner(x)
            if isinstance(y, dict):
                return y["out"]
            return y

    wrapped = SegOut(base)
    wrapped.eval()

    dummy = torch.randn(1, 3, args.size, args.size)
    print(f"Export DeepLabV3-ResNet50 -> {out_path} (input 1x3x{args.size}x{args.size})")

    torch.onnx.export(
        wrapped,
        dummy,
        str(out_path),
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=args.opset,
        do_constant_folding=True,
    )
    print("Tamam.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
