"""
Resolve scenario step input directories from `input_source` strings.

Used by `FlexibleScenarioRunner`; warnings are returned for the caller to log.
"""

from __future__ import annotations

from pathlib import Path

def resolve_scenario_step_input_dir(
    *,
    step_index: int,
    input_source: str | None,
    original_dir: Path,
    step_outputs: dict[int, Path],
) -> tuple[Path, list[str]]:
    """
    Map a step's ``input_source`` to an input directory.

    ``step_outputs`` maps completed step indices to their output folders.
    Returns ``(path, warnings)`` — same fallbacks as the legacy runner (unknown /
    missing refs → ``original_dir``).
    """
    warnings: list[str] = []
    source = (input_source or "previous").strip()

    if source == "original":
        return original_dir, warnings

    if source == "previous":
        if step_index == 0:
            return original_dir, warnings
        prev = step_index - 1
        return step_outputs.get(prev, original_dir), warnings

    if source.startswith("step_"):
        try:
            ref = int(source.split("_")[1])
            if ref in step_outputs:
                return step_outputs[ref], warnings
            warnings.append(
                f"Uyarı: step_{ref} henüz çalışmadı, orijinal kullanılıyor"
            )
        except (ValueError, IndexError):
            warnings.append(f"Hatalı input_source: {source}")
        return original_dir, warnings

    if source.startswith("path:"):
        p = Path(source[5:])
        if p.exists():
            return p, warnings
        warnings.append(f"Yol bulunamadı: {p}, orijinal kullanılıyor")
        return original_dir, warnings

    warnings.append(f"Bilinmeyen input_source: {source}")
    return original_dir, warnings
