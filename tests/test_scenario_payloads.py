"""Unit tests for scenario event payload builders (no Qt)."""

import unittest
from pathlib import Path

from application.contracts.scenario_payloads import (
    scenario_step_outcome,
    scenario_step_started_payload,
    scenario_workflow_finished_payload,
)

class TestScenarioPayloads(unittest.TestCase):
    def test_step_started_payload(self):
        inp = Path("scenario_in")
        outp = Path("scenario_out") / "step0"
        p = scenario_step_started_payload(
            step_index=0,
            tool="resizer",
            input_path=inp,
            output_path=outp,
        )
        self.assertEqual(p["source"], "scenario")
        self.assertEqual(p["step_index"], 0)
        self.assertEqual(p["tool"], "resizer")
        self.assertEqual(p["input_path"], str(inp))
        self.assertEqual(p["output_path"], str(outp))

    def test_step_outcome_success(self):
        p = scenario_step_outcome(
            step_index=1,
            tool="editor",
            success=True,
            detail={"processed": 3, "total": 3},
            input_path=Path("/a"),
            output_path=Path("/b"),
        )
        self.assertTrue(p["success"])
        self.assertIsNone(p["error"])
        self.assertEqual(p["processed"], 3)
        self.assertEqual(p["total"], 3)

    def test_step_outcome_failure_extracts_error(self):
        p = scenario_step_outcome(
            step_index=0,
            tool="analyzer",
            success=False,
            detail={"error": ValueError("boom"), "processed": 0, "total": 1},
            input_path=Path("."),
            output_path=Path("."),
        )
        self.assertFalse(p["success"])
        self.assertIn("boom", p["error"] or "")

    def test_workflow_finished_payload(self):
        p = scenario_workflow_finished_payload(
            workflow_success=True,
            step_count=2,
            ok_count=2,
            cancelled=False,
        )
        self.assertEqual(p["source"], "scenario")
        self.assertTrue(p["workflow_success"])
        self.assertEqual(p["step_count"], 2)
        self.assertEqual(p["ok_count"], 2)
        self.assertFalse(p["cancelled"])

if __name__ == "__main__":
    unittest.main()
