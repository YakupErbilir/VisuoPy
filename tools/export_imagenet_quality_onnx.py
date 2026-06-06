#!/usr/bin/env python3
"""
ImageNet-1000 ONNX üretimi (kalite sınıflandırma).

Çıktı tensörü, Analyzer'daki ``preprocess_imagenet_nchw_bgr`` ile uyumludur:
NCHW float32, RGB sırası, ImageNet mean/std normalize edilmiş.

Kullanım (src klasöründen):
  python tools/export_imagenet_quality_onnx.py
  python tools/export_imagenet_quality_onnx.py --model efficientnet_v2_m --opset 17

Çıktı varsayılan: ``<src>/models/imagenet_quality.onnx``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

def _src_root() -> Path:
    return Path(__file__).resolve().parent.parent

def _load_classifier(name: str):
    import torch
    import torchvision.models as tvm

    weights_enum = {
        "convnext_tiny": tvm.ConvNeXt_Tiny_Weights,
        "convnext_small": tvm.ConvNeXt_Small_Weights,
        "convnext_base": tvm.ConvNeXt_Base_Weights,
        "efficientnet_v2_s": tvm.EfficientNet_V2_S_Weights,
        "efficientnet_v2_m": tvm.EfficientNet_V2_M_Weights,
    }
    builders = {
        "convnext_tiny": tvm.convnext_tiny,
        "convnext_small": tvm.convnext_small,
        "convnext_base": tvm.convnext_base,
        "efficientnet_v2_s": tvm.efficientnet_v2_s,
        "efficientnet_v2_m": tvm.efficientnet_v2_m,
    }
    if name not in builders:
        raise SystemExit(
            f"Bilinmeyen model: {name}. Seçenekler: {', '.join(sorted(builders))}"
        )
    w = weights_enum[name].IMAGENET1K_V1
    net = builders[name](weights=w)
    net.eval()
    return net

def main() -> int:
    parser = argparse.ArgumentParser(description="Export ImageNet classifier to ONNX")
    parser.add_argument(
        "--model",
        default="convnext_small",
        help="torchvision model adı (varsayılan: convnext_small)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Çıktı .onnx yolu (varsayılan: src/models/imagenet_quality.onnx)",
    )
    parser.add_argument("--size", type=int, default=224, help="Giriş kare kenar (px)")
    parser.add_argument("--opset", type=int, default=17)
    args = parser.parse_args()

    src = _src_root()
    out_path = args.out or (src / "models" / "imagenet_quality.onnx")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        import torch
    except ImportError:
        print("PyTorch gerekli: pip install torch torchvision", file=sys.stderr)
        return 1

    torch.manual_seed(0)
    model = _load_classifier(args.model)

    # Dummy: Analyzer ile aynı normalize edilmiş tensör aralığı
    dummy = torch.randn(1, 3, args.size, args.size)

    class ExportWrapper(torch.nn.Module):
        def __init__(self, inner: torch.nn.Module):
            super().__init__()
            self.inner = inner

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.inner(x)

    wrapped = ExportWrapper(model)
    wrapped.eval()

    print(f"Model: {args.model}, input: (1,3,{args.size},{args.size}) -> {out_path}")

    torch.onnx.export(
        wrapped,
        dummy,
        str(out_path),
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={
            "input": {0: "batch"},
            "logits": {0: "batch"},
        },
        opset_version=args.opset,
        do_constant_folding=True,
    )
    print("Tamam. Analyzer'da 'Görüntüye tek kategori (yüksek doğruluk)' metrikini seç.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
