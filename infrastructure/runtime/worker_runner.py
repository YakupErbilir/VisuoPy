from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QThread

_perf_log = logging.getLogger("YERB.perf")

class WorkerRunner(QObject):
    """
    Shared worker lifecycle helper to reduce duplicated QThread wiring across panels.
    """

    def __init__(self, owner: QObject) -> None:
        super().__init__(owner)
        self._owner = owner
        self._thread: QThread | None = None
        self._worker: QObject | None = None

    @property
    def thread(self) -> QThread | None:
        return self._thread

    @property
    def worker(self) -> QObject | None:
        return self._worker

    def is_running(self) -> bool:
        if self._thread is None:
            return False
        try:
            return self._thread.isRunning()
        except RuntimeError:
            # QThread C++ object was deleteLater'd; drop stale Python refs
            self._thread = None
            self._worker = None
            return False

    def cancel_and_wait(self) -> None:
        if self._worker and hasattr(self._worker, "cancel"):
            try:
                self._worker.cancel()
            except Exception as e:
                _perf_log.warning("Worker cancel failed: %s", e)

        if self._thread is not None:
            try:
                if self._thread.isRunning():
                    self._thread.quit()
                    self._thread.wait(3000)  # 3 s timeout — never block the main thread indefinitely
            except RuntimeError:
                pass

        self._thread = None
        self._worker = None

    def _clear_thread_refs_after_finish(self, thread: QThread | None = None) -> None:
        """Called when QThread finishes so we do not hold dead QObject wrappers.

        Only clears refs if they still point at the finishing thread; a late
        abandoned thread must not wipe references to a newer running thread.
        """
        if thread is not None and self._thread is not thread:
            return
        self._thread = None
        self._worker = None

    def start(
        self,
        worker: QObject,
        bind_signals: Callable[[QObject], None] | None = None,
        on_thread_finished: Callable[[], None] | None = None,
    ) -> None:
        self.cancel_and_wait()

        worker_name = type(worker).__name__
        _t0 = time.perf_counter()
        _perf_log.info("[START] %s", worker_name)

        thread = QThread(self._owner)
        self._thread = thread
        self._worker = worker
        self._worker.moveToThread(thread)

        if bind_signals:
            bind_signals(self._worker)

        thread.started.connect(self._worker.run)
        if hasattr(self._worker, "finished"):
            self._worker.finished.connect(thread.quit)

        thread.finished.connect(self._worker.deleteLater)

        def _on_done() -> None:
            elapsed = time.perf_counter() - _t0
            _perf_log.info("[DONE ] %s  elapsed=%.2fs", worker_name, elapsed)
            self._clear_thread_refs_after_finish(thread)

        thread.finished.connect(_on_done)
        thread.finished.connect(thread.deleteLater)

        if on_thread_finished:
            thread.finished.connect(on_thread_finished)

        thread.start()

