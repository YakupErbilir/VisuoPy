"""
Scenario Execution Dialog
Extracted from MainWindow to enforce Separation of Concerns.
Encapsulates the dialog UI, FlexibleScenarioThread lifecycle, and signal wiring.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
)

from utils.translations import tr
from utils.ui_components import PALETTE, StyledButton, build_glass_log_qss
from workers.scenario_runner import FlexibleScenarioThread

class ScenarioExecutionDialog(QDialog):
    """Modal dialog that runs a scenario workflow and shows live progress / logs."""

    def __init__(
        self,
        parent,
        steps: list,
        in_dir: str,
        out_dir: str,
    ):
        super().__init__(parent)
        self._steps = steps
        self._in_dir = in_dir
        self._out_dir = out_dir
        self._thread: FlexibleScenarioThread | None = None

        self._build_ui()
        self._wire_signals()

    # ── UI Construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        p = PALETTE
        self.setWindowTitle(tr("scenario_title"))
        self.setMinimumSize(620, 440)
        self.setStyleSheet(f"""
            QDialog {{
                background: {p.get('bg_panel', '#0D0D1F')};
                border: 1px solid {p.get('border', '#29324A')};
                border-radius: 12px;
            }}
            QLabel {{
                color: {p.get('text_secondary', '#94A3B8')};
                font-size: 12px;
                background: transparent;
            }}
            QProgressBar {{
                background: {p.get('bg_deep', '#08080F')};
                border: 1px solid {p.get('border', '#29324A')};
                border-radius: 5px;
                height: 8px;
                text-align: center;
                color: {p.get('text_primary', '#E2E8F0')};
                font-size: 11px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {p.get('accent_blue','#38BDF8')},
                    stop:1 {p.get('accent_purple','#818CF8')});
                border-radius: 5px;
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        # Progress label
        self._progress_lbl = QLabel(
            tr("scenario_progress_label").format(current=0, total=len(self._steps))
        )
        self._progress_lbl.setStyleSheet(
            f"color:{p.get('text_primary','#E2E8F0')};font-size:13px;font-weight:600;"
            "background:transparent;"
        )
        layout.addWidget(self._progress_lbl)

        # Progress bar
        self._progress_bar = QProgressBar()
        self._progress_bar.setMaximum(100)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(22)
        layout.addWidget(self._progress_bar)

        # Log area
        self._log_edit = QTextEdit()
        self._log_edit.setReadOnly(True)
        self._log_edit.setStyleSheet(build_glass_log_qss())
        layout.addWidget(self._log_edit)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self._cancel_btn = StyledButton(tr("cancel"), "warning", size="sm")
        self._close_btn = StyledButton(tr("close"), "info", size="sm")
        self._close_btn.setEnabled(False)

        btn_layout.addStretch()
        btn_layout.addWidget(self._cancel_btn)
        btn_layout.addWidget(self._close_btn)
        layout.addLayout(btn_layout)

    # ── Signal Wiring ────────────────────────────────────────────────────────

    def _wire_signals(self):
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        self._close_btn.clicked.connect(self.accept)
        self.finished.connect(self._on_dialog_finished)

    def _bind_thread_signals(self, thread: FlexibleScenarioThread):
        thread.progress.connect(self._on_progress)
        thread.sub_progress.connect(self._on_sub_progress)
        thread.log.connect(self._on_log)
        thread.step_started.connect(self._on_step_started)
        thread.workflow_finished.connect(self._on_workflow_finished)

    # ── Slots ──────────────────────────────────────────────────────────────

    @Slot(int, int)
    def _on_progress(self, current: int, total: int):
        self._progress_lbl.setText(
            tr("scenario_progress_label").format(current=current, total=total)
        )

    @Slot(int, int)
    def _on_sub_progress(self, cur: int, tot: int):
        self._progress_bar.setValue(int(cur / tot * 100) if tot > 0 else 0)

    @Slot(str, str)
    def _on_log(self, msg: str, level: str):
        self._log_edit.append(f"[{level.upper()}] {msg}")

    @Slot(int, str)
    def _on_step_started(self, idx: int, tool: str):
        self._log_edit.append(
            tr("scenario_step_started").format(index=idx + 1, tool=tool)
        )

    @Slot(bool, list)
    def _on_workflow_finished(self, success: bool, results: list):
        self._log_edit.append(
            tr("scenario_finished").format(success="✔" if success else "✘")
        )
        self._cancel_btn.setEnabled(False)
        self._close_btn.setEnabled(True)

    # ── Actions ────────────────────────────────────────────────────────────

    def _on_cancel_clicked(self):
        if self._thread:
            self._thread.cancel()
        self._log_edit.append(tr("scenario_cancelling"))

    def _on_dialog_finished(self):
        """Deferred cleanup so we don't race with thread teardown."""
        def _do_cleanup():
            if self._thread:
                if self._thread.isRunning():
                    self._thread.quit()
                    self._thread.wait(1000)
                self._thread.deleteLater()
                self._thread = None
            try:
                self._log_edit.append(tr("completed"))
            except RuntimeError:
                pass  # Widget already destroyed

        QTimer.singleShot(100, _do_cleanup)

    # ── Execution ──────────────────────────────────────────────────────────

    def run(self) -> int:
        """Create the scenario thread, bind signals, start it, and show modal."""
        self._thread = FlexibleScenarioThread(
            self._steps,
            Path(self._in_dir),
            Path(self._out_dir),
        )
        self._bind_thread_signals(self._thread)
        self._thread.start()
        return self.exec()
