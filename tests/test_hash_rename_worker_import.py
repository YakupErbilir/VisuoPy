import unittest

class TestHashRenameWorkerImport(unittest.TestCase):
    def test_hash_reexport_matches_module(self):
        from workers.hash_worker import HashWorker as Direct
        from workers.workers import HashWorker as Reexport

        self.assertIs(Reexport, Direct)

    def test_rename_reexport_matches_module(self):
        from workers.rename_worker import RenameWorker as Direct
        from workers.workers import RenameWorker as Reexport

        self.assertIs(Reexport, Direct)

if __name__ == "__main__":
    unittest.main()
