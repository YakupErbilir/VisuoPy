#!/usr/bin/env python3
"""
Yerel IQE smoke: ``pip install basicsr`` sonrası tek görüntüde gerçek Torch çıkarımı.

Çalıştırma (``src`` kökünden):

  python scripts/smoke_iqe_basicsr.py
  python scripts/smoke_iqe_basicsr.py --restormer

Varsayılan **SwinIR** (PyPI ``basicsr`` içinde ``swinir_arch`` vardır).
``--restormer`` için pakette ``restormer_arch`` gerekir (tam BasicSR kaynak / git kurulumu).

İlk çalıştırmada Hugging Face üzerinden küçük bir ``.pth`` indirilebilir.

Çevre:

  VISUOPY_IQE_SMOKE_CKPT  — mevcut bir ``.pth`` yolunu kullan (indirmeyi atlar).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

def _ensure_src_on_path() -> Path:
    root = Path(__file__).resolve().parents[1]
    return root

def _restormer_forward(bundle: tuple, pil_img):
    import numpy as np

    torch, model, device = bundle
    arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
    ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
    h, w = int(ten.shape[2]), int(ten.shape[3])
    pad_h = (8 - h % 8) % 8
    pad_w = (8 - w % 8) % 8
    if pad_h or pad_w:
        ten = torch.nn.functional.pad(ten, (0, pad_w, 0, pad_h), mode="reflect")
    with torch.no_grad():
        out = model(ten).clamp(0, 1)
    out = out[:, :, :h, :w]
    out_arr = (
        out.squeeze(0).permute(1, 2, 0).detach().cpu().numpy()
    )
    out_arr = (out_arr * 255.0).round().astype("uint8")
    from PIL import Image

    return Image.fromarray(out_arr, mode="RGB")

def _swinir_forward(bundle: tuple, pil_img):
    import numpy as np

    torch, model, device, win = bundle
    arr = np.array(pil_img.convert("RGB"), dtype=np.float32) / 255.0
    ten = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
    h, w = int(ten.shape[2]), int(ten.shape[3])
    pad_h = (win - h % win) % win
    pad_w = (win - w % win) % win
    if pad_h or pad_w:
        ten = torch.nn.functional.pad(ten, (0, pad_w, 0, pad_h), mode="reflect")
    with torch.no_grad():
        out = model(ten).clamp(0, 1)
    out = out[:, :, :h, :w]
    out_arr = (
        out.squeeze(0).permute(1, 2, 0).detach().cpu().numpy()
    )
    out_arr = (out_arr * 255.0).round().astype("uint8")
    from PIL import Image

    return Image.fromarray(out_arr, mode="RGB")

def main() -> int:
    _ensure_src_on_path()
    parser = argparse.ArgumentParser(description="IQE BasicSR Torch inference smoke test")
    parser.add_argument(
        "--restormer",
        action="store_true",
        help="Restormer + deepinv/Restormer ckpt (PyPI basicsr genelde restormer_arch içermez)",
    )
    args = parser.parse_args()

    try:
        from PIL import Image
    except ImportError:
        print("ERROR: Pillow gerekli.", file=sys.stderr)
        return 1

    img = Image.new("RGB", (128, 128), color=(90, 120, 140))

    explicit = os.environ.get("VISUOPY_IQE_SMOKE_CKPT", "").strip()
    if explicit:
        ckpt = Path(explicit)
        if not ckpt.is_file():
            print(f"ERROR: VISUOPY_IQE_SMOKE_CKPT dosyası yok: {ckpt}", file=sys.stderr)
            return 1
    else:
        try:
            from huggingface_hub import hf_hub_download
        except ImportError:
            print("ERROR: huggingface_hub gerekli (pip install huggingface_hub).", file=sys.stderr)
            return 1

        if args.restormer:
            ckpt = Path(
                hf_hub_download(
                    repo_id="deepinv/Restormer",
                    filename="gaussian_color_denoising_sigma25.pth",
                    repo_type="model",
                )
            )
        else:
            ckpt = Path(
                hf_hub_download(
                    repo_id="deepinv/swinir",
                    filename="005_colorDN_DFWB_s128w8_SwinIR-M_noise25.pth",
                    repo_type="model",
                )
            )

    from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
        load_restormer_bundle_from_path,
        load_swinir_bundle_from_path,
    )

    if args.restormer:
        bundle = load_restormer_bundle_from_path(ckpt)
        if bundle is None:
            print(
                "ERROR: Restormer yüklenemedi. PyPI basicsr genelde restormer_arch içermez; "
                "tam BasicSR (kaynak/git) kurun veya varsayılan SwinIR smoke için --restormer vermeyin.",
                file=sys.stderr,
            )
            return 1
        out = _restormer_forward(bundle, img)
        label = "restormer"
    else:
        bundle = load_swinir_bundle_from_path(ckpt)
        if bundle is None:
            print(
                "ERROR: SwinIR yüklenemedi (pip install basicsr, PyTorch ve uyumlu .pth gerekir).",
                file=sys.stderr,
            )
            return 1
        out = _swinir_forward(bundle, img)
        label = "swinir"

    if out.size != img.size:
        print(f"ERROR: çıktı boyutu beklenmiyor: {out.size} vs {img.size}", file=sys.stderr)
        return 1

    print(f"OK — basicSR IQE smoke ({label})")
    print(f"  checkpoint: {ckpt}")
    print(f"  device: {bundle[2]}")
    print(f"  output: RGB {out.size[0]}x{out.size[1]}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
