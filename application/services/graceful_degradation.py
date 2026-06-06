"""Tek giriş: `graceful_degradation.applied` olayı (ana pencere merkezi log).

Örnek `reason` değerleri: `onnx_missing`, `onnx_model_missing`, `onnx_load_error`,
`imagehash_missing`, `yolo_model_missing`, `yolo_load_error`, `segmentation_model_missing`,
`segmentation_load_error` (payload'da `skipped_metrics`, `models_dir`, `feature`, `error`, `source` vb.).

Aynı `(panel, reason)` çifti oturum başına yalnızca bir kez yayınlanır (`notify_graceful_degradation` dedupe).
Testler arasında `reset_graceful_notification_state()` çağrılmalıdır.
"""

from __future__ import annotations

from typing import Any

from infrastructure.events.event_bus import event_bus

# Ana log satırında error eki için üst sınır (tek satır, \n → boşluk)
GRACEFUL_LOG_ERROR_MAX_LEN = 120

_seen_pairs: set[tuple[str, str]] = set()

def reset_graceful_notification_state() -> None:
    """Dedupe önbelleğini temizler (testler veya özel yeniden başlatma senaryoları)."""
    _seen_pairs.clear()

def notify_graceful_degradation(panel: str, reason: str, **extra: Any) -> bool:
    """
    `graceful_degradation.applied` yayınlar.

    Dönüş: True yayınlandı, False aynı (panel, reason) bu oturumda zaten gönderildi.
    """
    key = (panel, reason)
    if key in _seen_pairs:
        return False
    _seen_pairs.add(key)
    event_bus.publish(
        "graceful_degradation.applied",
        {"panel": panel, "reason": reason, **extra},
    )
    return True

def format_graceful_master_log_line(panel: str, payload: dict[str, Any]) -> str:
    """Merkezi log için tek satır; `error` varsa kısaltılır."""
    reason = payload.get("reason", "unknown")
    line = f"[{panel}] graceful degradation: {reason}"
    err = payload.get("error")
    if err is None or err == "":
        return line
    err_s = str(err).replace("\n", " ").strip()
    max_len = GRACEFUL_LOG_ERROR_MAX_LEN
    if len(err_s) > max_len:
        err_s = err_s[: max_len - 3] + "..."
    return f"{line} ({err_s})"
