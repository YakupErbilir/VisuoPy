"""scenario_profile_stub — profil JSON'unda senaryo gövdesi tutulmaz."""

import json
import os
import tempfile
import unittest

from utils.config_manager import (
    migrate_users_saved_scenarios_to_stubs,
    rewrite_existing_profile_json_files,
    scenario_profile_stub,
    upsert_saved_scenario_stub_in_users,
)

class TestScenarioProfileStub(unittest.TestCase):
    def test_omits_steps_and_keeps_meta(self):
        full = {
            "name": "MyScenario",
            "steps": [{"type": "x", "i": i} for i in range(50)],
            "in_dir": "/in",
            "out_dir": "/out",
            "created_at": "2026-01-01",
            "updated_at": "2026-01-02",
            "step_count": 50,
            "owner": "u1",
        }
        stub = scenario_profile_stub(full, "u1")
        self.assertNotIn("steps", stub)
        self.assertEqual(stub["name"], "MyScenario")
        self.assertEqual(stub["step_count"], 50)
        self.assertEqual(stub["in_dir"], "/in")
        self.assertEqual(stub["out_dir"], "/out")
        self.assertEqual(stub["owner"], "u1")

    def test_step_count_from_steps_when_missing(self):
        stub = scenario_profile_stub({"name": "n", "steps": [1, 2, 3]}, "u")
        self.assertEqual(stub["step_count"], 3)

    def test_upsert_appends_and_replaces_by_name(self):
        users = {"alice": {"saved_scenarios": []}}
        full = {"name": "S1", "steps": [{"a": 1}], "step_count": 1, "owner": "alice"}
        self.assertTrue(upsert_saved_scenario_stub_in_users(users, "alice", full))
        self.assertEqual(len(users["alice"]["saved_scenarios"]), 1)
        self.assertNotIn("steps", users["alice"]["saved_scenarios"][0])
        full2 = {"name": "S1", "steps": [{"a": 1}, {"b": 2}], "step_count": 2, "owner": "alice"}
        self.assertTrue(upsert_saved_scenario_stub_in_users(users, "alice", full2))
        self.assertEqual(len(users["alice"]["saved_scenarios"]), 1)
        self.assertEqual(users["alice"]["saved_scenarios"][0]["step_count"], 2)

    def test_upsert_unknown_owner_noop(self):
        self.assertFalse(
            upsert_saved_scenario_stub_in_users({}, "ghost", {"name": "n", "steps": []})
        )

    def test_migration_strips_steps(self):
        users = {
            "u": {
                "saved_scenarios": [
                    {
                        "name": "a",
                        "steps": [{"x": 1}],
                        "step_count": 1,
                        "in_dir": "",
                        "out_dir": "",
                    },
                    {"name": "b", "step_count": 0},
                ]
            }
        }
        self.assertTrue(migrate_users_saved_scenarios_to_stubs(users))
        self.assertNotIn("steps", users["u"]["saved_scenarios"][0])
        self.assertEqual(users["u"]["saved_scenarios"][0]["name"], "a")
        self.assertEqual(users["u"]["saved_scenarios"][1]["name"], "b")

    def test_migration_idempotent_without_steps(self):
        users = {"u": {"saved_scenarios": [{"name": "a", "step_count": 1}]}}
        self.assertFalse(migrate_users_saved_scenarios_to_stubs(users))

    def test_rewrite_profile_json_writes_migrated_stub(self):
        with tempfile.TemporaryDirectory() as d:
            users = {
                "alice": {
                    "name": "alice",
                    "saved_scenarios": [{"name": "s", "steps": [1, 2], "step_count": 2}],
                }
            }
            path = os.path.join(d, "alice.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(users["alice"], f)
            self.assertTrue(migrate_users_saved_scenarios_to_stubs(users))
            saves: list[tuple[str, dict]] = []

            def save(name: str, data: dict) -> None:
                saves.append((name, data))

            n = rewrite_existing_profile_json_files(d, users, save)
            self.assertEqual(n, 1)
            self.assertEqual(saves[0][0], "alice")
            self.assertNotIn("steps", saves[0][1]["saved_scenarios"][0])

    def test_rewrite_skips_missing_profile_file(self):
        with tempfile.TemporaryDirectory() as d:
            users = {"bob": {"name": "bob"}}
            self.assertEqual(rewrite_existing_profile_json_files(d, users, lambda n, d: None), 0)

if __name__ == "__main__":
    unittest.main()
