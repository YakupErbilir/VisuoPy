import csv
import os

from PySide6.QtCore import QEventLoop, QObject, QThread, Signal

from utils.translations import tr
from workers.static_morph_worker import StaticMorphWorker

class BatchMorphWorker(QObject):
    progress = Signal(int, int)
    sub_progress = Signal(int, int)
    finished = Signal(bool, str)
    log = Signal(str, str)

    def __init__(
        self,
        csv_path: str,
        output_dir: str,
        steps: int = 11,
        engine: str = "mediapipe",
        align: bool = False,
        easing: str = "linear",
    ):
        super().__init__()
        self.csv_path = csv_path
        self.output_dir = output_dir
        self.steps = steps
        self.engine = engine
        self.align = align
        self.easing = easing
        self._is_cancelled = False
        self._pair_errors = 0
        self._total_pairs = 0

    def cancel(self) -> None:
        self._is_cancelled = True

    def run(self) -> None:
        try:
            if not os.path.exists(self.csv_path):
                self.finished.emit(False, tr("morph_worker_batch_csv_not_found"))
                return

            pairs: list[tuple[str, str]] = []
            with open(self.csv_path, "r", encoding="utf-8") as f:
                for row in csv.reader(f):
                    if len(row) >= 2:
                        a, b = row[0].strip(), row[1].strip()
                        if a and b:
                            pairs.append((a, b))

            if not pairs:
                self.finished.emit(False, tr("morph_worker_batch_no_pairs"))
                return

            total = len(pairs)
            self._total_pairs = total
            overall_tot = total * self.steps
            self._pair_errors = 0

            def _forward_inner_progress(pair_idx: int):
                def _on_inner(cur: int, tot_inner: int) -> None:
                    if tot_inner <= 0:
                        return
                    overall_cur = pair_idx * self.steps + cur
                    self.progress.emit(overall_cur, overall_tot)
                    self.sub_progress.emit(cur, tot_inner)

                return _on_inner

            for i, (img1, img2) in enumerate(pairs):
                if self._is_cancelled:
                    self.finished.emit(False, tr("morph_worker_cancelled"))
                    return

                csv_dir = os.path.dirname(self.csv_path)
                if not os.path.isabs(img1):
                    img1 = os.path.join(csv_dir, img1)
                if not os.path.isabs(img2):
                    img2 = os.path.join(csv_dir, img2)

                pair_name = (
                    f"pair_{i + 1:03d}_"
                    f"{os.path.basename(img1).split('.')[0]}_"
                    f"{os.path.basename(img2).split('.')[0]}"
                )
                out_dir = os.path.join(self.output_dir, pair_name)

                worker = StaticMorphWorker(
                    img1, img2, out_dir, self.steps, self.engine, self.align, self.easing
                )

                # Run each pair in its own thread so cancellation and
                # signal delivery remain responsive.
                sub_thread = QThread()
                worker.moveToThread(sub_thread)

                worker.progress.connect(_forward_inner_progress(i))
                sub_thread.started.connect(worker.run)
                worker.finished.connect(sub_thread.quit)

                _pair_ok = True
                _pair_msg = ""

                def _capture_result(ok: bool, msg: str) -> None:
                    nonlocal _pair_ok, _pair_msg
                    _pair_ok = ok
                    _pair_msg = msg

                worker.finished.connect(_capture_result)

                loop = QEventLoop()
                sub_thread.finished.connect(loop.quit)
                sub_thread.start()
                loop.exec()

                # Clean up sub-thread references
                sub_thread.wait()
                sub_thread.deleteLater()
                worker.deleteLater()

                if not _pair_ok:
                    self._pair_errors += 1
                    self.log.emit(
                        tr("morph_worker_batch_pair_failed").format(
                            current=i + 1, total=total, msg=_pair_msg
                        ),
                        "err",
                    )
                else:
                    self.log.emit(
                        tr("morph_worker_batch_pair_ok").format(
                            current=i + 1,
                            total=total,
                            img1=os.path.basename(img1),
                            img2=os.path.basename(img2),
                        ),
                        "info",
                    )

            success = self._pair_errors == 0
            msg = (
                self.output_dir
                if success
                else tr("morph_worker_batch_completed_errors").format(
                    errors=self._pair_errors, total=total
                )
            )
            self.finished.emit(success, msg)

        except Exception as e:
            self.log.emit(tr("morph_worker_batch_error").format(error=e), "err")
            self.finished.emit(False, str(e))

