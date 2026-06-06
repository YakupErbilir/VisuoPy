"""
Integration-style checks: scenario paths honor analyzer / AI params;
config_manager HF helpers stay aligned with model_cache_service / app_config.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QObject, QCoreApplication, Signal
from PySide6.QtWidgets import QApplication

from domain.use_cases.scenario_input_paths import resolve_scenario_step_input_dir

class _RecorderStepRunner(QObject):
    """Gerçek işçi yerine yol doğrulaması için ScenarioStepRunner yerine geçer."""

    finished = Signal(bool, dict)
    log = Signal(str, str)
    progress = Signal(int, int)
    instances: list["_RecorderStepRunner"] = []

    def __init__(self, step, inp, outp, parent=None):
        super().__init__(parent)
        self.step = step
        self.step_input = Path(inp)
        self.step_output = Path(outp)
        _RecorderStepRunner.instances.append(self)

    def run(self) -> None:
        self.finished.emit(True, {"processed": 1, "total": 1, "tool": self.step.get("tool")})

    def cancel(self) -> None:
        pass

class TestScenarioStepRunnerAnalyzerParams(unittest.TestCase):
    def test_run_analyzer_forwards_detection_off_to_analysis_worker(self) -> None:
        from workers.scenario_runner import ScenarioStepRunner

        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "in"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            out_dir.mkdir()

            step = {"tool": "analyzer", "params": {"detection_mode": "off"}}
            runner = ScenarioStepRunner(step, in_dir, out_dir)

            with patch("workers.scenario_runner.AnalysisWorker") as aw_cls:
                mock_w = MagicMock()
                aw_cls.return_value = mock_w
                with patch("workers.scenario_runner.QThread") as qth_cls:
                    mock_th = MagicMock()
                    qth_cls.return_value = mock_th
                    runner._run_analyzer({"detection_mode": "off", "metrics": ["mean_luminance"]})

            kwargs = aw_cls.call_args.kwargs
            self.assertEqual(kwargs.get("detection_mode"), "off")
            mock_w.moveToThread.assert_called_once_with(mock_th)
            mock_th.start.assert_called_once()

class TestScenarioStepRunnerAiClassificationParams(unittest.TestCase):
    def test_run_ai_classification_merges_paths_and_preserves_threshold(self) -> None:
        from workers.scenario_runner import ScenarioStepRunner

        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "in"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            out_dir.mkdir()

            step = {"tool": "ai_classification", "params": {}}
            runner = ScenarioStepRunner(step, in_dir, out_dir)

            with patch("workers.scenario_runner.AiClassificationWorker") as aw_cls:
                mock_w = MagicMock()
                aw_cls.return_value = mock_w
                with patch("workers.scenario_runner.QThread") as qth_cls:
                    mock_th = MagicMock()
                    qth_cls.return_value = mock_th
                    runner._run_ai_classification(
                        {
                            "method": "rule",
                            "ai_decision_threshold": 0.55,
                            "dry_run": True,
                        }
                    )

            args, kwargs = aw_cls.call_args
            self.assertEqual(len(args), 1)
            wp = args[0]
            self.assertEqual(wp.get("input_dir"), str(in_dir))
            self.assertEqual(wp.get("output_dir"), str(out_dir))
            self.assertAlmostEqual(float(wp.get("ai_decision_threshold", 0)), 0.55)
            self.assertTrue(wp.get("dry_run"))

class TestConfigManagerModelCacheIntegration(unittest.TestCase):
    def test_resolve_hf_cache_dir_same_object_as_model_cache_service(self) -> None:
        import utils.config_manager as cm
        from application.services import model_cache_service as mcs

        self.assertIs(mcs.resolve_hf_cache_dir, cm.resolve_hf_cache_dir)

    def test_vision_hf_model_ids_use_config_manager_defaults(self) -> None:
        import utils.config_manager as cm
        from application.services import model_cache_service as mcs

        ids = mcs.vision_hf_model_ids()
        self.assertIn(cm.default_vision_emotic_hf_id(), ids)
        self.assertIn(cm.default_vision_perceptclip_hf_id(), ids)
        self.assertIn(cm.default_vision_siglip_hf_id(), ids)
        self.assertIn(cm.default_vision_blip_hf_id(), ids)
        self.assertIn(cm.default_vision_rtdetr_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_aurasr_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_pftsr_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_restormer_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_scunet_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_fftformer_hf_id(), ids)
        self.assertIn(cm.default_vision_iqe_swinir_hf_id(), ids)

class TestAppConfigConfigManagerIntegration(unittest.TestCase):
    def test_get_models_dir_matches_config_manager(self) -> None:
        import utils.config_manager as cm
        from application.services.app_config_service import app_config

        self.assertEqual(app_config().get_models_dir(), cm.get_models_dir())

class TestFlexibleScenarioRunnerChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        _RecorderStepRunner.instances.clear()

    def test_get_input_for_step_matches_resolve_helper(self) -> None:
        from workers.scenario_runner import FlexibleScenarioRunner

        with tempfile.TemporaryDirectory() as td:
            orig = Path(td) / "orig"
            base = Path(td) / "base"
            orig.mkdir()
            base.mkdir()
            chain0 = orig / "step0_chain"
            chain0.mkdir()
            steps = [
                {"tool": "resizer", "params": {}},
                {"tool": "resizer", "params": {}},
            ]
            r = FlexibleScenarioRunner(steps, orig, base)
            r._step_outputs = {0: chain0}
            got = r._get_input_for_step(1)
            exp, _ = resolve_scenario_step_input_dir(
                step_index=1,
                input_source="previous",
                original_dir=orig,
                step_outputs=r._step_outputs,
            )
            self.assertEqual(got, exp)
            self.assertEqual(got, chain0)

    def test_run_next_step_two_resizer_steps_previous_input(self) -> None:
        from workers.scenario_runner import FlexibleScenarioRunner

        with tempfile.TemporaryDirectory() as td:
            orig = Path(td) / "orig"
            base = Path(td) / "base"
            orig.mkdir()
            base.mkdir()
            steps = [
                {"tool": "resizer", "params": {}},
                {"tool": "resizer", "params": {}},
            ]
            with patch(
                "workers.scenario_runner.get_settings",
                return_value={"step_delay": 0, "stop_on_error": True},
            ):
                with patch("workers.scenario_runner.ScenarioStepRunner", _RecorderStepRunner):
                    r = FlexibleScenarioRunner(steps, orig, base)
                    r.start()
                    for _ in range(200):
                        QCoreApplication.processEvents()
                        if len(_RecorderStepRunner.instances) >= 2:
                            break

            self.assertEqual(len(_RecorderStepRunner.instances), 2)
            first, second = _RecorderStepRunner.instances
            self.assertEqual(first.step_input, orig)
            self.assertEqual(first.step_output, base / "01_resizer")
            self.assertEqual(second.step_input, base / "01_resizer")
            self.assertEqual(second.step_output, base / "02_resizer")

    def test_run_next_step_analyzer_then_resizer_previous_uses_analyzer_chain_input(
        self,
    ) -> None:
        """Analyzer zincir çıktısı girdi ile aynı klasör; sonraki adımın girdisi orası olmalı."""
        from workers.scenario_runner import FlexibleScenarioRunner

        with tempfile.TemporaryDirectory() as td:
            orig = Path(td) / "orig"
            base = Path(td) / "base"
            orig.mkdir()
            base.mkdir()
            steps = [
                {"tool": "analyzer", "params": {"metrics": ["mean_luminance"]}},
                {"tool": "resizer", "params": {}},
            ]
            with patch(
                "workers.scenario_runner.get_settings",
                return_value={"step_delay": 0, "stop_on_error": True},
            ):
                with patch("workers.scenario_runner.ScenarioStepRunner", _RecorderStepRunner):
                    r = FlexibleScenarioRunner(steps, orig, base)
                    r.start()
                    for _ in range(200):
                        QCoreApplication.processEvents()
                        if len(_RecorderStepRunner.instances) >= 2:
                            break

            first, second = _RecorderStepRunner.instances[:2]
            self.assertEqual(first.step_input, orig)
            self.assertEqual(first.step_output, base / "01_analyzer")
            self.assertEqual(second.step_input, orig)
            self.assertEqual(second.step_output, base / "02_resizer")

if __name__ == "__main__":
    unittest.main()
