"""Preset/scenario JSON helpers for ``workers.file_mode.FileMode``."""

import unittest

from workers.file_mode import FileMode, file_mode_to_json, parse_file_mode

class TestFileModeCodec(unittest.TestCase):
    def test_roundtrip(self):
        for m in (FileMode.BATCH, FileMode.SINGLE):
            with self.subTest(mode=m):
                s = file_mode_to_json(m)
                self.assertEqual(parse_file_mode(s), m)

    def test_parse_strings(self):
        self.assertEqual(parse_file_mode("batch"), FileMode.BATCH)
        self.assertEqual(parse_file_mode("SINGLE"), FileMode.SINGLE)
        self.assertEqual(parse_file_mode("  single  "), FileMode.SINGLE)

    def test_parse_ints_match_mode_toggle(self):
        self.assertEqual(parse_file_mode(0), FileMode.BATCH)
        self.assertEqual(parse_file_mode(1), FileMode.SINGLE)

    def test_parse_enum_passthrough(self):
        self.assertIs(parse_file_mode(FileMode.SINGLE), FileMode.SINGLE)

    def test_parse_none_uses_default(self):
        self.assertEqual(parse_file_mode(None), FileMode.BATCH)
        self.assertEqual(parse_file_mode(None, default=FileMode.SINGLE), FileMode.SINGLE)

    def test_bool_not_coerced_as_int(self):
        self.assertEqual(parse_file_mode(True), FileMode.BATCH)

if __name__ == "__main__":
    unittest.main()
