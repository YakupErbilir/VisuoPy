from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from application.services.model_cache_service import model_cache_dir_for
from workers.image_quality_enhancer_worker import ImageQualityEnhancerWorker

class TestImageQualityEnhancerWorkerRuntime(unittest.TestCase):
    def _prepare_input(self, root: Path) -> tuple[Path, Path]:
        in_dir = root / "in"
        out_dir = root / "out"
        in_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        img = Image.new("RGB", (16, 16), color=(120, 120, 120))
        img.save(in_dir / "a.png")
        return in_dir, out_dir

    def _ensure_cache(self, model_id: str) -> None:
        model_cache_dir_for(model_id).mkdir(parents=True, exist_ok=True)

    def test_runtime_paths_for_phase2_models(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir, out_dir = self._prepare_input(root)
            env = {
                "HF_HUB_CACHE": str(root / "hf_cache"),
                "YERB_IQE_PFTSR_MODEL": "local/pftsr",
                "YERB_IQE_RESTORMER_MODEL": "local/restormer",
                "YERB_IQE_SCUNET_MODEL": "local/scunet",
                "YERB_IQE_FFTFORMER_MODEL": "local/fftformer",
                "YERB_IQE_SWINIR_MODEL": "local/swinir",
            }
            with patch.dict(os.environ, env, clear=False):
                for model in (
                    "local/pftsr",
                    "local/restormer",
                    "local/scunet",
                    "local/fftformer",
                    "local/swinir",
                ):
                    self._ensure_cache(model)
                cases = [
                    ("super_resolution", "pft_sr"),
                    ("denoise", "restormer"),
                    ("denoise", "scunet"),
                    ("deblur", "fftformer"),
                    ("deblur", "swinir"),
                ]
                for task, model_key in cases:
                    w = ImageQualityEnhancerWorker(
                        {
                            "input_dir": str(in_dir),
                            "output_dir": str(out_dir),
                            "task": task,
                            "model_key": model_key,
                            "operation_mode": "copy",
                            "dry_run": False,
                            "upscale_factor": 2,
                            "denoise_strength": 0.4,
                            "deblur_strength": 0.4,
                        }
                    )
                    result = w._process()
                    self.assertTrue(result["ok"])
                    self.assertEqual(result["processed"], 1)
                    self.assertEqual(result["model_key"], model_key)

if __name__ == "__main__":
    unittest.main()
