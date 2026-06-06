"""Contract test: panel worker.finished payload must include core metrics."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[1]

PANEL_FILES = [
    SRC_ROOT / "panels" / "hash_panel.py",
    SRC_ROOT / "panels" / "resizer_panel.py",
    SRC_ROOT / "panels" / "renamer_panel.py",
    SRC_ROOT / "panels" / "analyzer_panel.py",
    SRC_ROOT / "panels" / "ai_driven_classification_panel.py",
    SRC_ROOT / "panels" / "image_quality_enhancer_panel.py",
]

REQUIRED_KEYS = {"panel", "processed", "total", "errors"}

def _extract_worker_finished_payload_dict_keys(tree: ast.AST) -> list[set[str]]:
    found: list[set[str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (
            isinstance(fn, ast.Attribute)
            and isinstance(fn.value, ast.Name)
            and fn.value.id == "event_bus"
            and fn.attr == "publish"
        ):
            continue
        if len(node.args) < 2:
            continue
        topic = node.args[0]
        payload = node.args[1]
        if not (isinstance(topic, ast.Constant) and topic.value == "worker.finished"):
            continue
        if not isinstance(payload, ast.Dict):
            continue
        keys: set[str] = set()
        for k in payload.keys:
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                keys.add(k.value)
        found.append(keys)
    return found

class TestWorkerFinishedPayloadContract(unittest.TestCase):
    def test_panels_publish_worker_finished_with_metrics(self) -> None:
        missing_report: list[str] = []
        for file_path in PANEL_FILES:
            src = file_path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(file_path))
            payload_keys_list = _extract_worker_finished_payload_dict_keys(tree)
            self.assertTrue(payload_keys_list, f"{file_path.name}: worker.finished publish not found")
            for idx, keys in enumerate(payload_keys_list, start=1):
                missing = REQUIRED_KEYS - keys
                if missing:
                    missing_report.append(
                        f"{file_path.name} publish#{idx} missing: {', '.join(sorted(missing))}"
                    )
        self.assertFalse(missing_report, "\n".join(missing_report))

if __name__ == "__main__":
    unittest.main()

