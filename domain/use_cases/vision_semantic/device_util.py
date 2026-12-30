from __future__ import annotations

import logging
import os

_logger = logging.getLogger(__name__)

def pick_torch_device(explicit: str | None = None) -> str:
    """
    Tek Torch cihaz seçimi: mümkünse ``cuda``, Apple'da ``mps``, aksi ``cpu``.

    Analyzer (RT-DETR, SigLIP, BLIP, EMOTIC, PerceptCLIP), IQE sağlayıcıları ve AI sınıflandırma
    bu seçimi paylaşır; ``VISUOPY_TORCH_DEVICE`` ile cpu/cuda/mps zorlanabilir.
    """
    if explicit:
        e = explicit.strip().lower()
        if e in ("cpu", "cuda", "mps"):
            if e == "cuda":
                try:
                    import torch

                    if torch.cuda.is_available():
                        return "cuda"
                except Exception as e:
                    _logger.warning("CUDA probe failed, falling back to CPU: %s", e)
                return "cpu"
            if e == "mps":
                try:
                    import torch

                    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
                        return "mps"
                except Exception as e:
                    _logger.warning("MPS probe failed, falling back to CPU: %s", e)
                return "cpu"
            return "cpu"
    force = os.environ.get("VISUOPY_TORCH_DEVICE", "").strip().lower()
    if force in ("cpu", "cuda", "mps"):
        return pick_torch_device(force)
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except Exception as e:
        _logger.warning("Torch device auto-detection failed, falling back to CPU: %s", e)
    return "cpu"

def torch_runtime_summary() -> dict[str, str]:
    """Torch kurulumu ve ``pick_torch_device(None)`` ile seçilen cihaz (CUDA/MPS/CPU)."""
    info: dict[str, str] = {
        "device": "cpu",
        "selected_device": "cpu",
        "torch_version": "unavailable",
        "cuda_available": "false",
        "cuda_version": "none",
        "reason": "torch import failed",
    }
    try:
        import torch

        info["torch_version"] = str(getattr(torch, "__version__", "unknown"))
        cuda_ok = bool(torch.cuda.is_available())
        info["cuda_available"] = "true" if cuda_ok else "false"
        info["cuda_version"] = str(getattr(torch.version, "cuda", None) or "none")
        sel = pick_torch_device(None)
        info["selected_device"] = sel
        if cuda_ok:
            info["device"] = "cuda"
            info["reason"] = "cuda runtime available"
            return info
        if "+cpu" in info["torch_version"]:
            info["device"] = sel
            info["reason"] = "cpu-only torch build installed"
            return info
        info["device"] = sel
        info["reason"] = "cuda not available in current runtime"
        return info
    except Exception as e:
        info["reason"] = f"torch import failed: {e}"
        try:
            info["selected_device"] = pick_torch_device(None)
        except Exception:
            info["selected_device"] = "cpu"
        return info

_ACCEL_ORT_PROVIDERS = frozenset(
    {
        "CUDAExecutionProvider",
        "TensorrtExecutionProvider",
        "DmlExecutionProvider",
        "ROCMExecutionProvider",
        "CoreMLExecutionProvider",
    }
)

def onnxruntime_runtime_summary() -> dict[str, str]:
    """ONNX Runtime sürümü ve kayıtlı execution provider listesi (analiz ONNX yolu ile uyumlu teşhis)."""
    out: dict[str, str] = {
        "version": "unavailable",
        "available_providers": "none",
        "gpu_acceleration_possible": "false",
    }
    try:
        import onnxruntime as ort

        out["version"] = str(getattr(ort, "__version__", "unknown"))
        provs = list(ort.get_available_providers())
        out["available_providers"] = ", ".join(provs) if provs else "none"
        out["gpu_acceleration_possible"] = (
            "true" if provs and _ACCEL_ORT_PROVIDERS.intersection(provs) else "false"
        )
    except Exception as e:
        out["version"] = f"unavailable ({e})"
    return out

def log_compute_runtime_bootstrap(logger: logging.Logger | None = None, *, level: int = logging.INFO) -> None:
    """
    Uygulama açılışında bir kez: Torch (CUDA/MPS/CPU) ve ONNX Runtime provider özeti.
    EXE ortamında sorun ayıklama için ``session_log`` içinde politika görünür kalır.
    """
    log = logger or logging.getLogger("visuopy.runtime")
    ts = torch_runtime_summary()
    ort = onnxruntime_runtime_summary()
    log.log(
        level,
        "Runtime compute policy — torch_selected=%s torch=%s cuda=%s (%s) | onnxruntime=%s providers=[%s] gpu_ort=%s",
        ts.get("selected_device", "?"),
        ts.get("torch_version", "?"),
        ts.get("cuda_available", "?"),
        ts.get("reason", "?"),
        ort.get("version", "?"),
        ort.get("available_providers", "?"),
        ort.get("gpu_acceleration_possible", "?"),
    )
    if os.environ.get("VISUOPY_TORCH_DEVICE", "").strip():
        log.log(
            level,
            "VISUOPY_TORCH_DEVICE override aktif: %r",
            os.environ.get("VISUOPY_TORCH_DEVICE", "").strip(),
        )
