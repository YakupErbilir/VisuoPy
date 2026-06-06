"""ScenarioStepRunner uses workers.file_mode.FileMode (same as ResizeWorker et al.)."""

import unittest

class TestScenarioRunnerFileMode(unittest.TestCase):
    def test_reexports_same_enum_as_workers_package(self):
        from workers.file_mode import FileMode as FromModule
        from workers.scenario_runner import FileMode as FromRunner

        self.assertIs(FromRunner, FromModule)

if __name__ == "__main__":
    unittest.main()
