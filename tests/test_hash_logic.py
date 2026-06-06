"""Tests for domain/use_cases/hash_logic.py. Run from src: python -m unittest tests.test_hash_logic -v"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from domain.use_cases import hash_logic as hl

class _MockPh:
    """Minimal stand-in for imagehash hash (Hamming distance via __sub__)."""

    def __init__(self, bits: int) -> None:
        self.bits = bits

    def __sub__(self, other: "_MockPh") -> int:
        return abs(self.bits - other.bits)

class TestComputeHashes(unittest.TestCase):
    def test_md5_sha256_known_content(self) -> None:
        fd, p = tempfile.mkstemp(suffix=".bin")
        try:
            os.write(fd, b"hello")
            os.close(fd)
            path = Path(p)
            md5_hex, sha_hex = hl.compute_md5_sha256_hex(path)
            self.assertEqual(len(md5_hex), 32)
            self.assertEqual(len(sha_hex), 64)
            # echo -n hello | sha256sum
            self.assertEqual(
                sha_hex,
                "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
            )
        finally:
            try:
                os.unlink(p)
            except OSError:
                pass

class TestExactDuplicate(unittest.TestCase):
    def test_sha256_wins(self) -> None:
        p1 = Path("a.jpg")
        p2 = Path("b.jpg")
        md5_map: dict[str, Path] = {"m1": p1}
        sha_map: dict[str, Path] = {"s1": p1}
        matched, kind, orig = hl.exact_duplicate_match("m1", "s1", md5_map, sha_map)
        self.assertTrue(matched)
        self.assertEqual(kind, "sha256")
        self.assertEqual(orig, p1)

    def test_md5_when_sha_miss(self) -> None:
        p = Path("x.jpg")
        md5_map = {"m": p}
        sha_map: dict[str, Path] = {}
        matched, kind, orig = hl.exact_duplicate_match("m", "newsha", md5_map, sha_map)
        self.assertTrue(matched)
        self.assertEqual(kind, "md5")
        self.assertEqual(orig, p)

    def test_no_match(self) -> None:
        matched, kind, orig = hl.exact_duplicate_match("a", "b", {}, {})
        self.assertFalse(matched)
        self.assertIsNone(kind)
        self.assertIsNone(orig)

class TestRegisterUnique(unittest.TestCase):
    def test_both_maps(self) -> None:
        md5_map: dict[str, Path] = {}
        sha_map: dict[str, Path] = {}
        p = Path("f.png")
        hl.register_unique_hashes(md5_map, sha_map, "md", "sh", p)
        self.assertEqual(md5_map["md"], p)
        self.assertEqual(sha_map["sh"], p)

class TestPhashHelpers(unittest.TestCase):
    def test_similarity_percent(self) -> None:
        self.assertEqual(hl.phash_similarity_percent(0), 100)
        self.assertEqual(hl.phash_similarity_percent(64), 0)

    def test_find_phash_match(self) -> None:
        a = Path("a.png")
        b = Path("b.png")
        ph_new = _MockPh(10)
        entries = [(_MockPh(20), a), (_MockPh(12), b)]
        ok, orig, dist = hl.find_phash_near_duplicate(ph_new, entries, threshold=5)
        self.assertTrue(ok)
        self.assertEqual(orig, b)
        self.assertEqual(dist, 2)

    def test_find_phash_no_match(self) -> None:
        ph_new = _MockPh(0)
        entries = [(_MockPh(100), Path("x.png"))]
        ok, orig, dist = hl.find_phash_near_duplicate(ph_new, entries, threshold=5)
        self.assertFalse(ok)
        self.assertIsNone(orig)
        self.assertIsNone(dist)

if __name__ == "__main__":
    unittest.main()
