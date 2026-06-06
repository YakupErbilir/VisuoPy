import unittest
from pathlib import Path

from workers.scenario_runner import FlexibleScenarioRunner

class TestScenarioRunnerAiClassification(unittest.TestCase):
    def test_ai_classification_must_be_terminal_step(self):
        steps = [
            {"tool": "ai_classification", "params": {"dry_run": False}},
            {"tool": "resizer", "params": {}},
        ]
        runner = FlexibleScenarioRunner(steps, Path("."), Path("."))
        runner._is_running = True
        runner._current_step = 0

        logs: list[tuple[str, str]] = []
        finished_calls: list[tuple[bool, list]] = []
        runner.log.connect(lambda m, l: logs.append((m, l)))
        runner.workflow_finished.connect(lambda ok, res: finished_calls.append((ok, res)))

        runner._run_next_step()

        self.assertTrue(any("son adımı" in m for m, _ in logs))
        self.assertEqual(len(finished_calls), 1)
        self.assertFalse(finished_calls[0][0])

if __name__ == "__main__":
    unittest.main()

