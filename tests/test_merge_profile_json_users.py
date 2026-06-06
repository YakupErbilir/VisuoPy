"""merge_profile_json_files_into_users — diskte olup app_config'ta eksik profiller."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

class TestMergeProfileJsonIntoUsers(unittest.TestCase):
    def test_adds_missing_keys_from_disk(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "orphan.json"), "w", encoding="utf-8") as f:
                json.dump({"name": "orphan", "foo": 1}, f)
            users = {"existing": {"x": 1}}
            changed = merge_profile_json_files_into_users(d, users)
            self.assertTrue(changed)
            self.assertIn("orphan", users)
            self.assertEqual(users["orphan"]["foo"], 1)

    def test_fills_missing_fields_when_user_exists(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "same.json"), "w", encoding="utf-8") as f:
                json.dump(
                    {"name": "same", "disk_only": True, "display_name": "FromDisk"},
                    f,
                )
            users = {"same": {"from_config": True}}
            changed = merge_profile_json_files_into_users(d, users)
            self.assertTrue(changed)
            self.assertEqual(users["same"]["from_config"], True)
            self.assertTrue(users["same"]["disk_only"])
            self.assertEqual(users["same"]["display_name"], "FromDisk")

    def test_existing_scalar_not_overwritten_by_disk(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "same.json"), "w", encoding="utf-8") as f:
                json.dump({"title": "disk", "extra": 2}, f)
            users = {"same": {"title": "ram"}}
            self.assertTrue(merge_profile_json_files_into_users(d, users))
            self.assertEqual(users["same"]["title"], "ram")
            self.assertEqual(users["same"]["extra"], 2)

    def test_nested_dict_fills_missing_subkeys(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "u.json"), "w", encoding="utf-8") as f:
                json.dump(
                    {"presets": {"hash_finder": {"a": 1}, "editor": {"x": 2}}},
                    f,
                )
            users = {"u": {"presets": {"editor": {}}}}
            self.assertTrue(merge_profile_json_files_into_users(d, users))
            self.assertEqual(users["u"]["presets"]["editor"]["x"], 2)
            self.assertEqual(users["u"]["presets"]["hash_finder"]["a"], 1)

    def test_saved_scenarios_merge_by_name_ram_wins_same_name(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "u.json"), "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "saved_scenarios": [
                            {"name": "A", "steps": [], "from_disk": True},
                            {"name": "B", "steps": [1]},
                        ]
                    },
                    f,
                )
            users = {
                "u": {
                    "saved_scenarios": [
                        {"name": "A", "steps": [{"x": 1}], "from_ram": True},
                    ]
                }
            }
            self.assertTrue(merge_profile_json_files_into_users(d, users))
            scenarios = users["u"]["saved_scenarios"]
            self.assertEqual(len(scenarios), 2)
            a = next(s for s in scenarios if s.get("name") == "A")
            self.assertEqual(a.get("from_ram"), True)
            self.assertNotIn("from_disk", a)
            b = next(s for s in scenarios if s.get("name") == "B")
            self.assertEqual(b["steps"], [1])

    def test_notes_merge_appends_only_new_items(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            n1 = {"text": "hello", "date": "2026-01-01"}
            n2 = {"date": "2026-01-01", "text": "hello"}
            n3 = {"text": "other", "date": "2026-02-02"}
            with open(os.path.join(d, "u.json"), "w", encoding="utf-8") as f:
                json.dump({"notes": [n1, n3]}, f)
            users = {"u": {"notes": [n2]}}
            self.assertTrue(merge_profile_json_files_into_users(d, users))
            notes = users["u"]["notes"]
            self.assertEqual(len(notes), 2)
            self.assertEqual(notes[0], n2)
            self.assertEqual(notes[1], n3)

    def test_saved_scenarios_nameless_merged_by_full_dedup(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            anon = {"steps": [1], "in_dir": "/a"}
            with open(os.path.join(d, "u.json"), "w", encoding="utf-8") as f:
                json.dump({"saved_scenarios": [anon]}, f)
            users = {"u": {"saved_scenarios": [{"name": "X", "steps": []}]}}
            self.assertTrue(merge_profile_json_files_into_users(d, users))
            ss = users["u"]["saved_scenarios"]
            self.assertEqual(len(ss), 2)
            self.assertEqual(ss[1], anon)

    def test_saved_scenarios_nameless_duplicate_not_appended(self):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            anon = {"steps": [], "k": 1}
            with open(os.path.join(d, "u.json"), "w", encoding="utf-8") as f:
                json.dump({"saved_scenarios": [anon, anon]}, f)
            users = {"u": {"saved_scenarios": [anon]}}
            self.assertFalse(merge_profile_json_files_into_users(d, users))
            self.assertEqual(len(users["u"]["saved_scenarios"]), 1)

    @patch("builtins.print")
    def test_invalid_json_skipped(self, _print):
        from utils.config_manager import merge_profile_json_files_into_users

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "bad.json"), "w", encoding="utf-8") as f:
                f.write("{ not json")
            users = {}
            changed = merge_profile_json_files_into_users(d, users)
            self.assertFalse(changed)
            self.assertEqual(users, {})

if __name__ == "__main__":
    unittest.main()
