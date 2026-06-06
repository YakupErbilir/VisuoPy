"""
Hash worker: MD5/SHA-256 + optional perceptual hash duplicate detection.
"""

from __future__ import annotations

import shutil
import sys
import traceback
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, Signal

from application.services.graceful_degradation import notify_graceful_degradation
from utils.translations import tr
from domain.use_cases.hash_logic import (
    compute_md5_sha256_hex,
    exact_duplicate_match,
    find_phash_near_duplicate,
    phash_similarity_percent,
    register_unique_hashes,
)
from domain.use_cases.worker_fs import SUPPORTED_IMAGE_EXTENSIONS

from .file_mode import FileMode

SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTENSIONS

class HashWorker(QObject):
    log = Signal(str, str)
    progress = Signal(int, int)
    finished = Signal(list)
    error = Signal(str)

    def __init__(
        self,
        path: str,
        mode: FileMode,
        action: str,
        use_phash: bool,
        phash_threshold: int,
    ):
        super().__init__()
        self._path = path
        self._mode = mode
        self._action = action
        self._use_phash = use_phash
        self._threshold = phash_threshold
        self._cancel = False

        self._imagehash_available = False
        try:
            import imagehash

            self._imagehash = imagehash
            self._imagehash_available = True
        except ImportError:
            pass

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self._process()
        except Exception:
            self.error.emit(traceback.format_exc())
            self.finished.emit([])

    def _process(self):
        path = Path(self._path)
        if self._mode == FileMode.SINGLE:
            files = [path] if path.is_file() else []
        else:
            files = [
                f
                for f in sorted(path.iterdir())
                if f.is_file() and not f.name.startswith(".")
            ]

        total = len(files)
        if total == 0:
            self.log.emit(tr("log_no_files_found"), "warn")
            self.finished.emit([])
            return

        if self._use_phash and not self._imagehash_available:
            notify_graceful_degradation(
                "hash",
                "imagehash_missing",
                feature="perceptual_hash",
            )

        self.log.emit(tr("log_scanning_files").format(total), "info")

        md5_map: dict[str, Path] = {}
        sha_map: dict[str, Path] = {}
        phash_map: list[tuple] = []
        report = []
        dup_folder = path.parent / "ayiklanan_kopyalar"
        created_dir = False

        for idx, f in enumerate(files):
            if self._cancel:
                self.log.emit(tr("log_cancelled"), "warn")
                break
            self.progress.emit(idx + 1, total)

            try:
                md5_val, sha_val = compute_md5_sha256_hex(f)
            except Exception as e:
                self.log.emit(tr("log_hash_error").format(f.name, e), "err")
                continue

            is_dup = False
            orig = None
            score = "—"
            dup_type = "—"

            matched, kind, orig_path = exact_duplicate_match(
                md5_val, sha_val, md5_map, sha_map
            )
            if matched and kind is not None and orig_path is not None:
                is_dup = True
                orig = orig_path
                score = (
                    tr("hash_score_sha256")
                    if kind == "sha256"
                    else tr("hash_score_md5")
                )
                dup_type = tr("dup_exact_copy")
            else:
                if (
                    self._use_phash
                    and self._imagehash_available
                    and f.suffix.lower() in SUPPORTED_EXTS
                ):
                    try:
                        ph = self._imagehash.phash(Image.open(f))
                        ph_dup, ph_orig, ph_dist = find_phash_near_duplicate(
                            ph, phash_map, self._threshold
                        )
                        if ph_dup and ph_orig is not None and ph_dist is not None:
                            is_dup = True
                            orig = ph_orig
                            sim = phash_similarity_percent(ph_dist)
                            score = tr("hash_score_phash").format(sim=sim, dist=ph_dist)
                            dup_type = tr("dup_visual_similar")
                        else:
                            phash_map.append((ph, f))
                    except Exception as e:
                        self.log.emit(tr("phash_error").format(name=f.name, error=e), "warn")

            if is_dup and orig is not None:
                action_status = tr("action_reported")
                if self._action in ("move", "delete"):
                    try:
                        if not created_dir and self._action == "move":
                            dup_folder.mkdir(exist_ok=True)
                            created_dir = True
                        if self._action == "move":
                            shutil.move(str(f), str(dup_folder / f.name))
                            action_status = tr("action_moved")
                        elif self._action == "delete":
                            f.unlink()
                            action_status = tr("action_deleted")
                    except Exception as e:
                        action_status = tr("action_error").format(error=e)

                report.append(
                    {
                        tr("col_original"): orig.name,
                        tr("col_copy"): f.name,
                        tr("col_type"): dup_type,
                        tr("col_md5"): md5_val,
                        tr("col_sha256"): sha_val,
                        tr("col_similarity"): score,
                        tr("col_action"): action_status,
                    }
                )
                self.log.emit(
                    tr("log_duplicate_found").format(
                        dup_type=dup_type,
                        name=f.name,
                        orig=orig.name,
                        score=score,
                    ),
                    "warn",
                )
            else:
                register_unique_hashes(md5_map, sha_map, md5_val, sha_val, f)

        self.log.emit(tr("hash_scan_complete").format(len(report)), "ok")
        self.finished.emit(report)
