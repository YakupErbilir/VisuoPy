"""Smoke: workers package and barrel re-exports stay consistent."""

import unittest

class TestWorkersBarrelSmoke(unittest.TestCase):
    def test_barrel_matches_submodules(self):
        from workers.file_mode import FileMode as FileModeDirect
        from workers.workers import FileMode as FileModeBarrel

        self.assertIs(FileModeBarrel, FileModeDirect)

    def test_supported_exts_nonempty(self):
        from workers.workers import SUPPORTED_EXTS

        self.assertGreater(len(SUPPORTED_EXTS), 0)

if __name__ == "__main__":
    unittest.main()
