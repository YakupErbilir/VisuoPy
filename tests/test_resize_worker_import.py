import unittest

class TestResizeWorkerImport(unittest.TestCase):
    def test_reexport_matches_module(self):
        from workers.resize_worker import ResizeWorker as Direct
        from workers.workers import ResizeWorker as Reexport

        self.assertIs(Reexport, Direct)

if __name__ == "__main__":
    unittest.main()
