"""
Rule-based assignment helpers for AI Driven Image Classification.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

@dataclass(frozen=True)
class RuleSpec:
    pattern: str
    target: str
    is_regex: bool = False

def parse_rule_lines(raw: str) -> list[RuleSpec]:
    """
    Parse user lines into RuleSpec list.

    Supported formats (one per line):
    - ``text => target_folder``
    - ``re:pattern => target_folder``
    """
    specs: list[RuleSpec] = []
    for ln in (raw or "").splitlines():
        line = ln.strip()
        if not line or line.startswith("#"):
            continue
        if "=>" not in line:
            continue
        left, right = line.split("=>", 1)
        pattern = left.strip()
        target = right.strip()
        if not pattern or not target:
            continue
        is_regex = pattern.lower().startswith("re:")
        if is_regex:
            pattern = pattern[3:].strip()
        specs.append(RuleSpec(pattern=pattern, target=target, is_regex=is_regex))
    return specs

def classify_by_rules(filename: str, rules: list[RuleSpec], fallback: str) -> str:
    name = (filename or "").strip()
    for rule in rules:
        if rule.is_regex:
            try:
                if re.search(rule.pattern, name, flags=re.IGNORECASE):
                    return rule.target
            except re.error:
                continue
        else:
            if rule.pattern.lower() in name.lower():
                return rule.target
    return fallback

_WIN_RESERVED_NAMES: frozenset[str] = frozenset(
    {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def sanitize_folder_name(label: str) -> str:
    safe = re.sub(r"[\\/:*?\"<>|]+", "_", (label or "").strip())
    safe = safe.strip(" .")
    if not safe:
        return "unclassified"
    if safe.upper() in _WIN_RESERVED_NAMES:
        return f"{safe}_"
    return safe

def unique_destination_path(dst_dir: Path, filename: str) -> Path:
    dst_dir.mkdir(parents=True, exist_ok=True)
    candidate = dst_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    i = 1
    while True:
        alt = dst_dir / f"{stem} ({i}){suffix}"
        if not alt.exists():
            return alt
        i += 1

