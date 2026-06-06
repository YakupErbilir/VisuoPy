import unittest

class TestEditorWorkerImport(unittest.TestCase):
    def test_reexport_matches_module(self):
        from workers.editor_worker import EditorWorker as Direct
        from workers.workers import EditorWorker as Reexport

        self.assertIs(Reexport, Direct)

if __name__ == "__main__":
    unittest.main()
