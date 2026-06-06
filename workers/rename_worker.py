"""
Rename worker: rule-based batch rename with preview and optional dry-run.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from utils.translations import tr
from domain.use_cases.renamer_engine import (
    compute_rename_pairs,
    prepare_renamer_rule_states,
)

from .file_mode import FileMode

# Regex kural ayırıcısı — kullanıcı pattern'inde | kullanabilir, bu çakışmaz
RENAMER_REGEX_SEP = "\x00"

def _rename_report_extras() -> dict:
    return {"skipped": [], "errors": [], "not_found": [], "bytes_input": 0}

class RenameWorker(QObject):
    log = Signal(str, str)
    progress = Signal(int, int)
    preview = Signal(list)
    finished = Signal(int, list, dict)
    error = Signal(str)

    def __init__(
        self,
        folder: str,
        mode: FileMode,
        single_file: str,
        rules: list,
        separator: str,
        selected_exts: set,
        dry_run: bool = False,
    ):
        super().__init__()
        self._folder = folder
        self._mode = mode
        self._single = single_file
        self._rules = rules
        self._sep = separator
        self._exts = selected_exts
        self._dry_run = dry_run
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self):
        try:
            self._process()
        except Exception:
            self.error.emit(traceback.format_exc())
            self.finished.emit(0, [], _rename_report_extras())

    def _process(self):
        if self._mode == FileMode.SINGLE:
            if self._single and os.path.isfile(self._single):
                files = [Path(self._single)]
            else:
                self.log.emit(tr("log_no_files_found"), "warn")
                self.finished.emit(0, [], _rename_report_extras())
                return
        else:
            folder = Path(self._folder)
            files = [
                f
                for f in sorted(folder.iterdir())
                if f.is_file() and f.suffix.lower() in self._exts
            ]

        bytes_input = 0
        for f in files:
            try:
                bytes_input += f.stat().st_size
            except OSError:
                pass

        rule_states, prep_err = prepare_renamer_rule_states(
            self._rules, regex_sep=RENAMER_REGEX_SEP
        )
        if prep_err is not None:
            if prep_err.format_kwargs:
                self.log.emit(
                    tr(prep_err.message_key).format(**prep_err.format_kwargs), "err"
                )
            else:
                self.log.emit(tr(prep_err.message_key), "err")
            self.finished.emit(0, [], _rename_report_extras())
            return

        pairs = compute_rename_pairs(files, rule_states, self._sep)

        self.preview.emit([(str(a.name), str(b.name)) for a, b in pairs])

        if self._dry_run:
            self.log.emit(tr("renamer_preview_ready"), "info")
            self.finished.emit(0, [], _rename_report_extras())
            return

        count = 0
        undo_log = []
        extras = _rename_report_extras()
        extras["bytes_input"] = bytes_input
        total = len(pairs)
        for idx, (old_p, new_p) in enumerate(pairs, 1):
            if self._cancelled:
                self.log.emit(tr("renamer_cancelled"), "warn")
                self.finished.emit(count, undo_log, extras)
                return
            self.progress.emit(idx, total)
            if not new_p.exists():
                try:
                    old_p.rename(new_p)
                    undo_log.append({"new": str(new_p), "old": str(old_p)})
                    count += 1
                    self.log.emit(
                        tr("renamer_success_rename").format(
                            old=old_p.name, new=new_p.name
                        ),
                        "ok",
                    )
                except Exception as e:
                    self.log.emit(
                        tr("renamer_error_rename").format(name=old_p.name, error=e),
                        "err",
                    )
                    extras["errors"].append(
                        {
                            "old_name": old_p.name,
                            "new_name": new_p.name,
                            "detail": str(e),
                        }
                    )
            else:
                self.log.emit(tr("renamer_skipped_exists").format(name=new_p.name), "warn")
                extras["skipped"].append(
                    {
                        "old_name": old_p.name,
                        "new_name": new_p.name,
                        "detail": tr("renamer_report_skip_exists"),
                    }
                )

        self.log.emit(tr("renamer_completed").format(count=count), "ok")
        extras["bytes_input"] = bytes_input
        self.finished.emit(count, undo_log, extras)
