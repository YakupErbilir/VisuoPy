#!/usr/bin/env python3
"""
YOLOv8 → ONNX (Ultralytics). Çıktı ``src/models/yolov8m.onnx`` vb.

  pip install ultralytics onnx
  python tools/export_yolo_onnx.py --variant m
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

def _src_root() -> Path:
    return Path(__file__).resolve().parent.parent

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--variant",
        default="m",
        choices=("n", "s", "m", "l", "x"),
        help="YOLOv8 boyutu (varsayılan: m)",
    )
    p.add_argument(
        "--out-name",
        default=None,
        help="Çıktı dosya adı (varsayılan: yolov8{variant}.onnx)",
    )
    args = p.parse_args()
    v = args.variant
    out_name = args.out_name or f"yolov8{v}.onnx"
    out_dir = _src_root() / "models"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / out_name

    try:
        from ultralytics import YOLO
    except ImportError:
        print("Gerekli: pip install ultralytics onnx", file=sys.stderr)
        return 1

    pt_name = f"yolov8{v}.pt"
    model = YOLO(pt_name)
    path = model.export(format="onnx")
    path = Path(path)
    if not path.is_file():
        print(f"Export başarısız: {path}", file=sys.stderr)
        return 1
    shutil.move(str(path), str(dest))
    print(f"Tamam: {dest}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
