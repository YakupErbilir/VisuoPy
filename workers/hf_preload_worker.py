"""Background Hugging Face model cache preload (one repo at a time)."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from application.services.model_cache_service import preload_hf_models

class HfModelPreloadWorker(QObject):
    """
    Runs ``snapshot_download`` for each model id sequentially on a worker thread
    so the UI thread stays responsive between downloads.
    """

    finished = Signal(list, list)
    progress = Signal(str, int, int)

    def __init__(self, model_ids: list[str]) -> None:
        super().__init__()
        self._model_ids = [str(m).strip() for m in model_ids if str(m).strip()]
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        from utils.hf_offline_first import enforce_offline_mode, lift_offline_mode
        loaded: list[str] = []
        errors: list[str] = []
        total = len(self._model_ids)
        lift_offline_mode()
        try:
            for i, mid in enumerate(self._model_ids):
                if self._cancel:
                    break
                self.progress.emit(mid, i + 1, total)
                part_loaded, part_errors = preload_hf_models([mid])
                loaded.extend(part_loaded)
                errors.extend(part_errors)
        finally:
            enforce_offline_mode()
        self.finished.emit(loaded, errors)
