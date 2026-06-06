"""v4 ön-UAT: ana giriş modülü tam import zinciri (alt süreç, headless Qt)."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

class TestYerbSuiteImportSmoke(unittest.TestCase):
    def test_import_yerb_suite_succeeds_offscreen(self) -> None:
        env = os.environ.copy()
        # Windows/Linux: Qt headless; yoksa Qt platform eklentisi hata verebilir
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        proc = subprocess.run(
            [sys.executable, "-c", "import yerb_suite"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=240,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=(proc.stderr or "") + "\n" + (proc.stdout or ""),
        )

if __name__ == "__main__":
    unittest.main()
