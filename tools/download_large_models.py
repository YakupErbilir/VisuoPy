#!/usr/bin/env python3
"""
Daha büyük ONNX modellerini üretir (PyTorch/Ultralytics ağırlıkları internetten indirilir).

Çalıştır (``src`` klasöründen):

  pip install ultralytics onnx torch torchvision
  python tools/download_large_models.py

Çıktılar ``src/models/``:
  - yolov8x.onnx (nesne tespiti)
  - deeplabv3_resnet101.onnx (segmentasyon)
  - convnext_base_imagenet.onnx (ImageNet HQ sınıflandırma)

Mevcut daha küçük dosyaların üzerine yazmamak için ``--force`` kullanmadıkça
dosya varsa atlanır (``--overwrite`` ile değiştirilebilir).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

def _src_root() -> Path:
    return Path(__file__).resolve().parent.parent

def _run_py(script: str, args: list[str]) -> int:
    root = _src_root()
    cmd = [sys.executable, str(root / "tools" / script), *args]
    print("+", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(root))

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--overwrite",
        action="store_true",
        help="Hedef .onnx zaten varsa yeniden üret",
    )
    p.add_argument("--skip-yolo", action="store_true")
    p.add_argument("--skip-seg", action="store_true")
    p.add_argument("--skip-hq", action="store_true")
    args = p.parse_args()

    root = _src_root()
    models = root / "models"
    models.mkdir(parents=True, exist_ok=True)

    targets = [
        ("yolo", not args.skip_yolo, "yolov8x.onnx", "export_yolo_onnx.py", ["--variant", "x"]),
        ("seg", not args.skip_seg, "deeplabv3_resnet101.onnx", "export_deeplab_resnet101_onnx.py", []),
        (
            "hq",
            not args.skip_hq,
            "convnext_base_imagenet.onnx",
            "export_imagenet_quality_onnx.py",
            ["--model", "convnext_base", "--out", str(models / "convnext_base_imagenet.onnx")],
        ),
    ]

    for _name, enabled, fname, script, sargs in targets:
        if not enabled:
            continue
        dest = models / fname
        if dest.is_file() and not args.overwrite:
            print(f"Atlandi (zaten var): {dest}")
            continue
        rc = _run_py(script, sargs)
        if rc != 0:
            print(f"Hata: {script} cikis {rc}", file=sys.stderr)
            return rc

    print("Tamam. Analyzer GPU algiladiginda bu dosyalar oncelikli secilir.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
