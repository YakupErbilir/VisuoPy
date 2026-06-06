"""Translation table coverage and shape tests."""

from __future__ import annotations

import unittest

import utils.translations as t

class TestTranslationsCoverage(unittest.TestCase):
    def test_kurdish_table_covers_all_turkish_keys(self) -> None:
        missing = sorted(set(t._TRANSLATIONS_TR.keys()) - set(t._TRANSLATIONS_KU.keys()))
        self.assertEqual(missing, [], f"Missing Kurdish keys: {missing[:10]}")

    def test_english_table_covers_all_turkish_keys(self) -> None:
        missing = sorted(set(t._TRANSLATIONS_TR.keys()) - set(t._TRANSLATIONS_EN.keys()))
        self.assertEqual(missing, [], f"Missing English keys: {missing[:10]}")

    def test_language_catalog_is_consistent(self) -> None:
        table_langs = set(t._TRANSLATION_TABLE.keys())
        label_langs = set(t._LANGUAGE_LABELS.keys())
        self.assertEqual(table_langs, label_langs)
        for code, lang_table in t._TRANSLATION_TABLE.items():
            self.assertIsInstance(code, str)
            self.assertIsInstance(lang_table, dict)

if __name__ == "__main__":
    unittest.main()
