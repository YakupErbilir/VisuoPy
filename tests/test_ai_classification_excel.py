from pathlib import Path

import pandas as pd
import pytest

from domain.use_cases.ai_classification_excel import (
    load_excel_label_map,
    resolve_label_from_excel_map,
)

def test_load_excel_label_map_reads_rows(tmp_path: Path):
    xlsx = tmp_path / "map.xlsx"
    df = pd.DataFrame(
        {
            "filename": ["img1.jpg", "IMG2.JPG", ""],
            "label": ["Cats", "Dogs", "Ignored"],
        }
    )
    df.to_excel(xlsx, index=False)

    mapping, warnings = load_excel_label_map(str(xlsx))

    assert warnings == []
    assert mapping["img1.jpg"] == "Cats"
    assert mapping["img2.jpg"] == "Dogs"

def test_load_excel_label_map_duplicate_warns(tmp_path: Path):
    xlsx = tmp_path / "map.xlsx"
    df = pd.DataFrame(
        {
            "filename": ["img1.jpg", "img1.jpg"],
            "label": ["Cats", "Animals"],
        }
    )
    df.to_excel(xlsx, index=False)

    mapping, warnings = load_excel_label_map(str(xlsx))

    assert mapping["img1.jpg"] == "Animals"
    assert len(warnings) == 1

def test_load_excel_label_map_missing_cols_raises(tmp_path: Path):
    xlsx = tmp_path / "map.xlsx"
    pd.DataFrame({"name": ["a.jpg"], "class": ["A"]}).to_excel(xlsx, index=False)
    with pytest.raises(ValueError):
        load_excel_label_map(str(xlsx))

def test_resolve_label_from_excel_map_uses_fallback():
    label = resolve_label_from_excel_map("x.png", {"a.jpg": "A"}, "unclassified")
    assert label == "unclassified"

