import unittest

class TestAnalysisWorkerImport(unittest.TestCase):
    def test_reexport_matches_module(self):
        from workers.analysis_worker import AnalysisWorker as Direct
        from workers.workers import AnalysisWorker as Reexport

        self.assertIs(Reexport, Direct)

    def test_file_mode_single_source(self):
        from workers.file_mode import FileMode as F1
        from workers.workers import FileMode as F2

        self.assertIs(F1, F2)

if __name__ == "__main__":
    unittest.main()
