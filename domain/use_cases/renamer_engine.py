"""
Pure rename rule parsing and target path computation (RenameWorker / renamer UI).

Side effects (disk rename, logging) stay in the worker; this module is unit-testable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

@dataclass(frozen=True)
class RenamerRulePrepareError:
    """Translation key for the caller's ``tr()`` (e.g. ``utils.translations.tr``); optional format kwargs."""

    message_key: str
    format_kwargs: dict | None = None

def index_to_letter(n: int) -> str:
    """Sayıyı Excel sütun harfine çevirir (0→A, 1→B, 26→AA)."""
    result = ""
    while n >= 0:
        result = chr((n % 26) + 65) + result
        n = (n // 26) - 1
    return result

def prepare_renamer_rule_states(
    rules: list,
    regex_sep: str = "\x00",
) -> tuple[list | None, RenamerRulePrepareError | None]:
    """
    Build mutable rule state list from UI rule dicts.
    On failure returns (None, RenamerRulePrepareError); caller maps message_key with tr().
    """
    rule_states: list = []
    for r in rules:
        tip = r["tip"]
        val = r["val"]
        if tip == "number":
            try:
                rule_states.append({"tip": "number", "sayac": int(val) if val else 1})
            except ValueError:
                return None, RenamerRulePrepareError("renamer_error_number_rule")
        elif tip == "letter":
            start = 0
            if val and val.strip():
                c = val.strip().upper()[0]
                if "A" <= c <= "Z":
                    start = ord(c) - ord("A")
            rule_states.append({"tip": "letter", "sayac": start})
        elif tip == "regex":
            parts_str = val.split(regex_sep, 1)
            pattern = parts_str[0]
            replacement = parts_str[1] if len(parts_str) > 1 else ""
            try:
                rule_states.append(
                    {
                        "tip": "regex",
                        "pattern": re.compile(pattern),
                        "replacement": replacement,
                    }
                )
            except re.error as e:
                return None, RenamerRulePrepareError("renamer_error_regex", {"error": e})
        else:
            rule_states.append({"tip": "text", "deger": val})
    return rule_states, None

def _sanitize_filename_stem(body: str, fallback: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", body or "").strip(" .")
    return safe or fallback


def compute_rename_pairs(
    files: List[Path],
    rule_states: list,
    separator: str,
) -> List[Tuple[Path, Path]]:
    """For each file, apply rules in order (mutates counters in rule_states) and return (old, new) paths."""
    pairs: List[Tuple[Path, Path]] = []
    for f in files:
        parts: list[str] = []
        for state in rule_states:
            if state["tip"] == "text":
                parts.append(state["deger"])
            elif state["tip"] == "number":
                parts.append(str(state["sayac"]))
                state["sayac"] += 1
            elif state["tip"] == "letter":
                parts.append(index_to_letter(state["sayac"]))
                state["sayac"] += 1
            elif state["tip"] == "regex":
                parts.append(state["pattern"].sub(state["replacement"], f.stem))
        raw_body = separator.join(p for p in parts if p)
        body = _sanitize_filename_stem(raw_body, f.stem)
        new_name = body + f.suffix
        pairs.append((f, f.parent / new_name))
    return pairs
