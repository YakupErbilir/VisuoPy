"""Unit tests for scenario step input path resolution (no Qt)."""

import tempfile
import unittest
from pathlib import Path

from domain.use_cases.scenario_input_paths import resolve_scenario_step_input_dir

class TestScenarioInputPaths(unittest.TestCase):
    def setUp(self):
        self.original = Path(tempfile.mkdtemp())
        self.out0 = self.original / "step0_out"
        self.out0.mkdir()

    def test_original(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=2,
            input_source="original",
            original_dir=self.original,
            step_outputs={0: self.out0},
        )
        self.assertEqual(p, self.original)
        self.assertEqual(w, [])

    def test_previous_step_zero(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source="previous",
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.original)
        self.assertEqual(w, [])

    def test_previous_uses_prior_output(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=1,
            input_source="previous",
            original_dir=self.original,
            step_outputs={0: self.out0},
        )
        self.assertEqual(p, self.out0)
        self.assertEqual(w, [])

    def test_step_ref_resolved(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=2,
            input_source="step_0",
            original_dir=self.original,
            step_outputs={0: self.out0},
        )
        self.assertEqual(p, self.out0)
        self.assertEqual(w, [])

    def test_step_ref_missing_warns(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=1,
            input_source="step_5",
            original_dir=self.original,
            step_outputs={0: self.out0},
        )
        self.assertEqual(p, self.original)
        self.assertEqual(len(w), 1)
        self.assertIn("step_5", w[0])

    def test_invalid_step_source_warns(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source="step_",
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.original)
        self.assertTrue(any("Hatalı" in x for x in w))

    def test_path_prefix_existing(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source=f"path:{self.out0}",
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.out0)
        self.assertEqual(w, [])

    def test_path_prefix_missing_warns(self):
        missing = self.original / "nope"
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source=f"path:{missing}",
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.original)
        self.assertTrue(any("bulunamadı" in x for x in w))

    def test_unknown_source_warns(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source="alien",
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.original)
        self.assertTrue(any("Bilinmeyen" in x for x in w))

    def test_default_none_is_previous(self):
        p, w = resolve_scenario_step_input_dir(
            step_index=0,
            input_source=None,
            original_dir=self.original,
            step_outputs={},
        )
        self.assertEqual(p, self.original)
        self.assertEqual(w, [])

if __name__ == "__main__":
    unittest.main()
