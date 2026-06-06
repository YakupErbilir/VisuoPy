"""Integration-like smoke matrix for core feature workflows."""

from __future__ import annotations

import sys
import tempfile
import unittest
import os
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QObject, Signal

from workers.analysis_worker import AnalysisWorker
from workers.editor_worker import EditorWorker
from workers.file_mode import FileMode
from workers.hash_worker import HashWorker
from workers.resize_worker import ResizeWorker
from workers.scenario_runner import FlexibleScenarioRunner

def _mk_rgb(path: Path, color: tuple[int, int, int], size: tuple[int, int] = (64, 48)) -> None:
    Image.new("RGB", size, color).save(path)

def _mk_corrupt_image(path: Path) -> None:
    # valid extension, invalid payload
    path.write_bytes(b"\x89PNG\r\n\x1a\nNOT_A_REAL_IMAGE")

class _DummyStepRunner(QObject):
    log = Signal(str, str)
    progress = Signal(int, int)
    finished = Signal(bool, dict)

    def __init__(self, step_config: dict, input_dir: Path, output_dir: Path):
        super().__init__()
        self.step_config = step_config
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)

    def run(self):
        self.finished.emit(
            True,
            {
                "tool": self.step_config.get("tool", ""),
                "processed": 1,
                "total": 1,
            },
        )

    def cancel(self):
        return

class TestFeatureWorkflowMatrix(unittest.TestCase):
    @staticmethod
    def _stress_image_count() -> int:
        raw = os.getenv("YERB_WORKFLOW_STRESS_IMAGES", "120")
        try:
            n = int(raw)
        except ValueError:
            n = 120
        return max(20, min(400, n))

    @staticmethod
    def _stress_analyzer_editor_count() -> int:
        raw = os.getenv("YERB_ANALYZER_EDITOR_STRESS_IMAGES", "80")
        try:
            n = int(raw)
        except ValueError:
            n = 80
        return max(20, min(250, n))

    def test_hash_finder_detects_exact_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _mk_rgb(root / "a.png", (255, 0, 0))
            # same content => exact duplicate
            _mk_rgb(root / "b.png", (255, 0, 0))
            _mk_rgb(root / "c.png", (0, 255, 0))

            worker = HashWorker(str(root), FileMode.BATCH, "report", False, 8)
            reports: list[list[dict]] = []
            worker.finished.connect(lambda rows: reports.append(rows))
            worker.run()

            self.assertEqual(len(reports), 1)
            self.assertGreaterEqual(len(reports[0]), 1)

    def test_hash_finder_unsupported_single_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "note.txt"
            p.write_text("not an image", encoding="utf-8")
            worker = HashWorker(str(p), FileMode.SINGLE, "report", False, 8)
            reports: list[list[dict]] = []
            worker.finished.connect(lambda rows: reports.append(rows))
            worker.run()
            self.assertEqual(reports, [[]])

    def test_analyzer_runs_metric_combinations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "img.png"
            _mk_rgb(p, (123, 45, 67))

            combos = [
                {"mean_luminance"},
                {"entropy", "rms_contrast"},
            ]
            for metric_set in combos:
                worker = AnalysisWorker(str(p), FileMode.SINGLE, metric_set)
                out: list[list[dict]] = []
                worker.finished.connect(lambda rows: out.append(rows))
                worker.run()
                self.assertEqual(len(out), 1)
                self.assertEqual(len(out[0]), 1)
                row = out[0][0]
                self.assertIn("Filename", row)
                if "mean_luminance" in metric_set:
                    self.assertIn("Mean_Luminance", row)
                if "entropy" in metric_set:
                    self.assertIn("Visual_Complexity_Entropy", row)

    def test_analyzer_unsupported_single_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "doc.txt"
            p.write_text("hello", encoding="utf-8")
            worker = AnalysisWorker(str(p), FileMode.SINGLE, {"mean_luminance"})
            out: list[list[dict]] = []
            worker.finished.connect(lambda rows: out.append(rows))
            worker.run()
            self.assertEqual(out, [[]])

    def test_analyzer_batch_skips_corrupt_image_and_processes_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _mk_rgb(root / "ok.png", (11, 22, 33))
            _mk_corrupt_image(root / "broken.png")
            worker = AnalysisWorker(str(root), FileMode.BATCH, {"mean_luminance"})
            out: list[list[dict]] = []
            worker.finished.connect(lambda rows: out.append(rows))
            worker.run()
            self.assertEqual(len(out), 1)
            self.assertEqual(len(out[0]), 2)
            filenames = {row["Filename"] for row in out[0]}
            self.assertEqual(filenames, {"ok.png", "broken.png"})
            error_rows = [r for r in out[0] if "Error" in r]
            self.assertEqual(len(error_rows), 1)
            self.assertEqual(error_rows[0]["Filename"], "broken.png")

    def test_resizer_runs_single_and_saves_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in.png"
            out_dir = root / "out"
            out_dir.mkdir()
            _mk_rgb(src, (5, 100, 200), size=(80, 60))

            params = {
                "input_path": str(src),
                "output_dir": str(out_dir),
                "mode": FileMode.SINGLE,
                "size_mode": "px",
                "width": 40,
                "height": 30,
                "ratio": 100,
                "vert_to_hor": False,
                "hor_to_vert": False,
                "rotate_deg": 0,
                "resize_method": "fit",
                "format": "PNG",
                "quality": 90,
            }
            worker = ResizeWorker(params)
            done: list[tuple[int, int]] = []
            worker.finished.connect(lambda ok, fail: done.append((ok, fail)))
            worker.run()

            self.assertEqual(len(done), 1)
            self.assertEqual(done[0][0], 1)
            outputs = list(out_dir.glob("*.png"))
            self.assertGreaterEqual(len(outputs), 1)

    def test_resizer_single_corrupt_image_counts_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "broken.png"
            out_dir = root / "out"
            out_dir.mkdir()
            _mk_corrupt_image(src)
            params = {
                "input_path": str(src),
                "output_dir": str(out_dir),
                "mode": FileMode.SINGLE,
                "size_mode": "px",
                "width": 40,
                "height": 30,
                "ratio": 100,
                "vert_to_hor": False,
                "hor_to_vert": False,
                "rotate_deg": 0,
                "resize_method": "fit",
                "format": "PNG",
                "quality": 90,
            }
            worker = ResizeWorker(params)
            done: list[tuple[int, int]] = []
            worker.finished.connect(lambda ok, fail: done.append((ok, fail)))
            worker.run()
            self.assertEqual(done, [(0, 1)])

    def test_resizer_permission_error_in_save_counts_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in.png"
            out_dir = root / "out"
            out_dir.mkdir()
            _mk_rgb(src, (100, 10, 5), size=(40, 40))
            params = {
                "input_path": str(src),
                "output_dir": str(out_dir),
                "mode": FileMode.SINGLE,
                "size_mode": "px",
                "width": 30,
                "height": 30,
                "ratio": 100,
                "vert_to_hor": False,
                "hor_to_vert": False,
                "rotate_deg": 0,
                "resize_method": "fit",
                "format": "PNG",
                "quality": 90,
            }
            worker = ResizeWorker(params)
            done: list[tuple[int, int]] = []
            worker.finished.connect(lambda ok, fail: done.append((ok, fail)))
            with patch("workers.resize_worker.Image.Image.save", side_effect=PermissionError("locked")):
                worker.run()
            self.assertEqual(done, [(0, 1)])

    def test_editor_preview_and_batch_work(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = root / "single.png"
            _mk_rgb(p, (80, 120, 40))

            # preview mode
            wp = EditorWorker(
                FileMode.SINGLE,
                True,
                {
                    "single_path": str(p),
                    "pipeline": [{"type": "sf", "params": {"val": 0.0}}],
                },
            )
            preview_hits: list[object] = []
            preview_done: list[bool] = []
            wp.preview_ready.connect(lambda qimg: preview_hits.append(qimg))
            wp.finished.connect(lambda ok: preview_done.append(bool(ok)))
            wp.run()
            self.assertTrue(preview_hits)
            self.assertEqual(preview_done, [True])

            # batch mode
            in_dir = root / "batch_in"
            out_dir = root / "batch_out"
            in_dir.mkdir()
            out_dir.mkdir()
            _mk_rgb(in_dir / "a.png", (1, 2, 3))
            _mk_rgb(in_dir / "b.png", (3, 2, 1))
            wb = EditorWorker(
                FileMode.BATCH,
                False,
                {
                    "folder_path": str(in_dir),
                    "out_dir": str(out_dir),
                },
            )
            batch_done: list[bool] = []
            wb.finished.connect(lambda ok: batch_done.append(bool(ok)))
            wb.run()
            self.assertEqual(batch_done, [True])
            self.assertEqual(len(list(out_dir.glob("*.png"))), 2)

    def test_editor_preview_invalid_path_fails_gracefully(self) -> None:
        worker = EditorWorker(
            FileMode.SINGLE,
            True,
            {
                "single_path": "C:/not/exist/image.png",
                "pipeline": [],
            },
        )
        done: list[bool] = []
        worker.finished.connect(lambda ok: done.append(bool(ok)))
        worker.run()
        self.assertEqual(done, [False])

    def test_editor_batch_skips_corrupt_image(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "batch_in"
            out_dir = root / "batch_out"
            in_dir.mkdir()
            out_dir.mkdir()
            _mk_rgb(in_dir / "ok.png", (9, 9, 9))
            _mk_corrupt_image(in_dir / "broken.png")
            worker = EditorWorker(
                FileMode.BATCH,
                False,
                {"folder_path": str(in_dir), "out_dir": str(out_dir)},
            )
            done: list[bool] = []
            worker.finished.connect(lambda ok: done.append(bool(ok)))
            worker.run()
            self.assertEqual(done, [True])
            self.assertEqual(len(list(out_dir.glob("*.png"))), 1)

    def test_scenario_runner_executes_step_order_for_presets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            input_dir = root / "input"
            input_dir.mkdir()
            _mk_rgb(input_dir / "x.png", (1, 1, 1))
            output_base = root / "workflow"
            output_base.mkdir()

            steps = [
                {"tool": "resizer", "params": {}, "input_source": "original"},
                {"tool": "editor", "params": {}, "input_source": "previous"},
            ]

            runner = FlexibleScenarioRunner(steps, input_dir, output_base)
            done: list[tuple[bool, list]] = []
            runner.workflow_finished.connect(lambda ok, results: done.append((bool(ok), results)))

            with patch("workers.scenario_runner.ScenarioStepRunner", _DummyStepRunner):
                with patch("workers.scenario_runner.QTimer.singleShot", lambda _ms, fn: fn()):
                    runner.start()

            self.assertEqual(len(done), 1)
            self.assertTrue(done[0][0])
            self.assertEqual(len(done[0][1]), 2)
            self.assertTrue(done[0][1][1]["input"].endswith("01_resizer"))

    def test_scenario_runner_cancel_publishes_cancel_event(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            input_dir = root / "input"
            input_dir.mkdir()
            output_base = root / "workflow"
            output_base.mkdir()
            runner = FlexibleScenarioRunner([], input_dir, output_base)
            with patch("workers.scenario_runner.event_bus.publish") as mock_publish:
                runner.cancel()
            mock_publish.assert_called_once_with(
                "scenario.cancelled",
                {"source": "scenario", "reason": "user"},
            )

    def test_stress_hash_and_resizer_on_large_batch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "inp"
            out = root / "out"
            inp.mkdir()
            out.mkdir()
            n = self._stress_image_count()
            for i in range(n):
                _mk_rgb(inp / f"img_{i}.png", (i % 255, (i * 3) % 255, (i * 7) % 255), size=(32, 32))

            hw = HashWorker(str(inp), FileMode.BATCH, "report", False, 8)
            hash_done: list[list[dict]] = []
            hw.finished.connect(lambda rows: hash_done.append(rows))
            hw.run()
            self.assertEqual(len(hash_done), 1)

            rw = ResizeWorker(
                {
                    "input_path": str(inp),
                    "output_dir": str(out),
                    "mode": FileMode.BATCH,
                    "size_mode": "px",
                    "width": 20,
                    "height": 20,
                    "ratio": 100,
                    "vert_to_hor": False,
                    "hor_to_vert": False,
                    "rotate_deg": 0,
                    "resize_method": "fit",
                    "format": "PNG",
                    "quality": 90,
                }
            )
            resize_done: list[tuple[int, int]] = []
            rw.finished.connect(lambda ok, fail: resize_done.append((ok, fail)))
            rw.run()
            self.assertEqual(len(resize_done), 1)
            self.assertEqual(resize_done[0][0], n)
            self.assertEqual(resize_done[0][1], 0)

    def test_stress_analyzer_and_editor_on_large_batch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "inp"
            out = root / "out"
            inp.mkdir()
            out.mkdir()
            n = self._stress_analyzer_editor_count()
            for i in range(n):
                _mk_rgb(inp / f"img_{i}.png", ((i * 5) % 255, (i * 9) % 255, (i * 11) % 255), size=(40, 30))

            aw = AnalysisWorker(str(inp), FileMode.BATCH, {"mean_luminance", "entropy"})
            analyzed: list[list[dict]] = []
            aw.finished.connect(lambda rows: analyzed.append(rows))
            aw.run()
            self.assertEqual(len(analyzed), 1)
            self.assertEqual(len(analyzed[0]), n)

            ew = EditorWorker(
                FileMode.BATCH,
                False,
                {
                    "folder_path": str(inp),
                    "out_dir": str(out),
                },
            )
            edone: list[bool] = []
            ew.finished.connect(lambda ok: edone.append(bool(ok)))
            ew.run()
            self.assertEqual(edone, [True])
            self.assertEqual(len(list(out.glob("*.png"))), n)

if __name__ == "__main__":
    unittest.main()
