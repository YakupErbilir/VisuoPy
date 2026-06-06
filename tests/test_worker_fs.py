"""Tests for domain/use_cases/worker_fs.py. Run from src: python -m unittest tests.test_worker_fs -v"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from domain.use_cases import worker_fs as wf

class TestWorkerFs(unittest.TestCase):
    def test_safe_temp_path_under_tempdir(self) -> None:
        p = wf.safe_temp_path("yerb_worker_fs_test.txt")
        self.assertTrue(p.startswith(tempfile.gettempdir()))
        self.assertTrue(p.endswith("yerb_worker_fs_test.txt"))

    def test_list_supported_image_files_filters(self) -> None:
        d = Path(tempfile.mkdtemp())
        try:
            (d / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (d / "skip.txt").write_text("x")
            (d / ".hidden.jpg").write_bytes(b"x")
            (d / "b.JPEG").write_bytes(b"x")
            names = {f.name for f in wf.list_supported_image_files(d)}
            self.assertEqual(names, {"a.png", "b.JPEG"})
        finally:
            for f in d.iterdir():
                f.unlink(missing_ok=True)
            try:
                d.rmdir()
            except OSError:
                pass

    def test_list_non_dir_returns_empty(self) -> None:
        self.assertEqual(wf.list_supported_image_files(Path("/nonexistent_yerb_fs_xxx")), [])

    def test_analysis_image_paths_single(self) -> None:
        d = Path(tempfile.mkdtemp())
        try:
            img = d / "x.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            self.assertEqual(wf.analysis_image_paths(img, folder_mode=False), [img])
            self.assertEqual(wf.analysis_image_paths(d / "nope.txt", folder_mode=False), [])
        finally:
            try:
                for f in d.iterdir():
                    f.unlink(missing_ok=True)
                d.rmdir()
            except OSError:
                pass

    def test_analysis_image_paths_folder_skips_dotfiles_like_list_supported(self) -> None:
        d = Path(tempfile.mkdtemp())
        try:
            (d / "a.png").write_bytes(b"x")
            (d / ".dot.webp").write_bytes(b"x")
            paths = wf.analysis_image_paths(d, folder_mode=True)
            listed = wf.list_supported_image_files(d)
            self.assertEqual(paths, listed)
            self.assertEqual({p.name for p in paths}, {"a.png"})
        finally:
            for f in d.iterdir():
                f.unlink(missing_ok=True)
            try:
                d.rmdir()
            except OSError:
                pass

    def test_analysis_folder_not_dir_returns_empty(self) -> None:
        self.assertEqual(
            wf.analysis_image_paths(Path("/nonexistent_analysis_xxx"), folder_mode=True),
            [],
        )

if __name__ == "__main__":
    unittest.main()
