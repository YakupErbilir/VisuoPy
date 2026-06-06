"""
Presentation shell must not import ``utils.config_manager`` / ``ConfigManager`` directly
(``docs/ARCHITECTURE_BOUNDARIES.md`` — Application persistence & config strategy).
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def _presentation_py_files() -> list[Path]:
    out: list[Path] = [ROOT / "yerb_suite.py", ROOT / "nav_rail.py"]
    panels = ROOT / "panels"
    if panels.is_dir():
        out.extend(sorted(panels.glob("*.py")))
    return out

def _violations_in_tree(tree: ast.AST, path: Path) -> list[str]:
    bad: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                if name == "utils.config_manager" or name.startswith("utils.config_manager."):
                    bad.append(f"{path}: import {name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module
            if mod == "utils.config_manager" or (
                mod and mod.startswith("utils.config_manager.")
            ):
                bad.append(f"{path}: from {mod} import …")
            if mod == "utils":
                for alias in node.names:
                    if alias.name == "ConfigManager":
                        bad.append(f"{path}: from utils import ConfigManager")
    return bad

class TestPresentationConfigImports(unittest.TestCase):
    def test_no_direct_config_manager_import_in_presentation(self) -> None:
        all_violations: list[str] = []
        for path in _presentation_py_files():
            if not path.is_file():
                continue
            src = path.read_text(encoding="utf-8")
            try:
                tree = ast.parse(src, filename=str(path))
            except SyntaxError as e:
                self.fail(f"{path}: {e}")
            all_violations.extend(_violations_in_tree(tree, path))
        self.assertEqual(
            all_violations,
            [],
            "Presentation must use app_config() — forbidden imports:\n"
            + "\n".join(all_violations),
        )

if __name__ == "__main__":
    unittest.main()
