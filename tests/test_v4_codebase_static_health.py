"""v4 ön-UAT: ana kaynak ağaçlarında sözdizimi doğrulaması (Qt çalıştırmaz)."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_TREES: tuple[tuple[str, Path], ...] = (
    ("panels", ROOT / "panels"),
    ("workers", ROOT / "workers"),
    ("application/services", ROOT / "application" / "services"),
    ("domain/use_cases", ROOT / "domain" / "use_cases"),
    ("infrastructure", ROOT / "infrastructure"),
)

class TestV4CodebaseStaticHealth(unittest.TestCase):
    def test_ast_parse_all_py_under_core_trees(self) -> None:
        failures: list[str] = []
        for label, base in _TREES:
            if not base.is_dir():
                failures.append(f"eksik klasör [{label}]: {base}")
                continue
            for py in sorted(base.rglob("*.py")):
                if "__pycache__" in py.parts:
                    continue
                try:
                    src = py.read_text(encoding="utf-8")
                    ast.parse(src, filename=str(py))
                except SyntaxError as e:
                    rel = py.relative_to(ROOT)
                    failures.append(f"{rel}: {e}")
        self.assertEqual(
            failures,
            [],
            "Sözdizimi hataları:\n" + "\n".join(failures),
        )

if __name__ == "__main__":
    unittest.main()
