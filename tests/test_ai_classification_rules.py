from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from domain.use_cases.ai_classification_rules import (
    classify_by_rules,
    parse_rule_lines,
    sanitize_folder_name,
    unique_destination_path,
)

class TestAiClassificationRules(unittest.TestCase):
    def test_parse_rule_lines_supports_text_and_regex(self):
        rules = parse_rule_lines(
            """
            cat => Animals
            re:^IMG_\\d+ => Camera
            # comment
            """
        )
        self.assertEqual(len(rules), 2)
        self.assertFalse(rules[0].is_regex)
        self.assertTrue(rules[1].is_regex)

    def test_classify_by_rules_first_match_wins(self):
        rules = parse_rule_lines(
            """
            IMG => Generic
            re:^IMG_\\d+ => Camera
            """
        )
        self.assertEqual(classify_by_rules("IMG_0001.jpg", rules, "Other"), "Generic")
        self.assertEqual(classify_by_rules("dog.png", rules, "Other"), "Other")

    def test_sanitize_folder_name(self):
        self.assertEqual(sanitize_folder_name("A/B:C*D"), "A_B_C_D")
        self.assertEqual(sanitize_folder_name("   "), "unclassified")

    def test_unique_destination_path_increments_suffix(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.jpg").write_bytes(b"x")
            p = unique_destination_path(d, "a.jpg")
            self.assertEqual(p.name, "a (1).jpg")

