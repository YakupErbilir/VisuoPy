"""Unit tests for ``utils.json_safe``."""

import json
import unittest
from pathlib import Path

import utils.config_manager as config_manager
from utils.json_safe import json_safe_deep, preset_params_to_json_safe
from workers.file_mode import FileMode

class TestJsonSafe(unittest.TestCase):
    def test_alias_matches_canonical(self):
        self.assertIs(preset_params_to_json_safe, json_safe_deep)

    def test_config_manager_reexports_same_functions(self):
        self.assertIs(config_manager.json_safe_deep, json_safe_deep)
        self.assertIs(config_manager.preset_params_to_json_safe, preset_params_to_json_safe)

    def test_json_dump_roundtrip(self):
        raw = {
            "mode": FileMode.SINGLE,
            "n": 1,
            "f": 0.5,
            "b": True,
            "p": Path("a/b"),
            "exts": {".jpg", ".png"},
            "nested": {"x": FileMode.BATCH},
            "rules": [{"tip": "text", "val": "x"}],
        }
        safe = json_safe_deep(raw)
        json.dumps(safe)
        self.assertEqual(safe["mode"], "single")
        self.assertEqual(safe["nested"]["x"], "batch")
        self.assertEqual(Path(safe["p"]), Path("a/b"))
        self.assertIsInstance(safe["exts"], list)
        self.assertEqual(set(safe["exts"]), {".jpg", ".png"})

    def test_does_not_mutate_input(self):
        d = {"k": FileMode.BATCH}
        json_safe_deep(d)
        self.assertIs(d["k"], FileMode.BATCH)

    def test_unknown_type_raises(self):
        class O:
            pass

        with self.assertRaises(TypeError):
            json_safe_deep({"x": O()})

    def test_scenario_like_nested_params(self):
        scenario = {
            "name": "S",
            "steps": [
                {
                    "tool": "resizer",
                    "preset": "p",
                    "params": {"mode": FileMode.BATCH, "width": 100},
                }
            ],
            "in_dir": "/in",
            "out_dir": "/out",
        }
        safe = json_safe_deep(scenario)
        json.dumps(safe)
        self.assertEqual(safe["steps"][0]["params"]["mode"], "batch")

    def test_profile_like_with_presets(self):
        profile = {
            "name": "u",
            "presets": {"editor": {"p1": {"mode": FileMode.SINGLE}}},
            "saved_scenarios": [],
            "notes": [],
        }
        safe = json_safe_deep(profile)
        json.dumps(safe)
        self.assertEqual(safe["presets"]["editor"]["p1"]["mode"], "single")

    def test_all_exports(self):
        import utils.json_safe as js

        self.assertEqual(set(js.__all__), {"json_safe_deep", "preset_params_to_json_safe"})

    def test_utils_package_reexports(self):
        import utils

        self.assertIs(utils.json_safe_deep, json_safe_deep)
        self.assertIs(utils.preset_params_to_json_safe, preset_params_to_json_safe)

if __name__ == "__main__":
    unittest.main()
