import os
import unittest
from unittest.mock import MagicMock

from domain.use_cases.analysis_model_loader import (
    apply_analysis_load_effects,
    load_analysis_inference_state,
)

class TestAnalysisModelLoader(unittest.TestCase):
    def test_apply_effects_routes_log_tr_and_graceful(self):
        effects = [
            ("log_tr", "onnx_model_not_found", "warn", {}),
            ("graceful", {"panel": "analyzer", "reason": "yolo_model_missing"}),
        ]
        log = MagicMock()
        graceful = MagicMock()

        def fake_tr(key: str) -> str:
            return f"<{key}>"

        apply_analysis_load_effects(
            effects,
            log_message=log,
            notify_graceful=graceful,
            tr=fake_tr,
        )
        log.emit.assert_called_once_with("<onnx_model_not_found>", "warn")
        graceful.assert_called_once_with(panel="analyzer", reason="yolo_model_missing")

    def test_load_state_uses_injected_onnx_resolver(self):
        calls: list[str] = []

        def fake_resolve() -> str | None:
            calls.append("onnx")
            return None

        old_env = os.environ.pop("YERB_ONNX_MODEL_PATH", None)
        try:
            load_analysis_inference_state(
                {"classification_mobilenet"},
                resolve_onnx_classifier_path=fake_resolve,
                resolve_onnx_classifier_hq_path=lambda: None,
                get_models_base_dir=lambda: "/tmp/models",
            )
        finally:
            if old_env is not None:
                os.environ["YERB_ONNX_MODEL_PATH"] = old_env
        self.assertEqual(calls, ["onnx"])

if __name__ == "__main__":
    unittest.main()
