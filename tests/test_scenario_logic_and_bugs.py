"""Tests for scenario validation/sanitization logic and audited bug fixes."""

from __future__ import annotations

import logging
from pathlib import Path

import openpyxl

from application.services.calculator_service import CalculatorService
from domain.use_cases.renamer_report_export import export_renamer_report
from domain.use_cases.scenario_validation import (
    is_current_ui_preset,
    sanitize_scenario_step_params,
    validate_scenario_steps,
)
from infrastructure.events.event_bus import EventBus
from utils.config_manager import ConfigManager


def test_is_current_ui_preset_sentinels():
    assert is_current_ui_preset("") is True
    assert is_current_ui_preset(None) is True
    assert is_current_ui_preset("(Current UI Settings)") is True
    assert is_current_ui_preset("(Mevcut Arayüz Ayarları)") is True
    assert is_current_ui_preset("(Mevcut arayüz)") is True
    assert is_current_ui_preset("Özel Etiket", current_label="Özel Etiket") is True
    assert is_current_ui_preset("MyPreset", current_label="Özel Etiket") is False


def test_sanitize_ai_classification_rules(tmp_path: Path):
    excel_file = tmp_path / "labels.xlsx"
    excel_file.write_bytes(b"placeholder")

    # move + dry_run sanitized to copy + False; non-terminal rejected
    rep = sanitize_scenario_step_params(
        "ai_classification",
        {
            "mode": "single",
            "operation_mode": "move",
            "dry_run": True,
            "method": "excel",
            "excel_path": str(excel_file),
            "folder_path": "C:/secret",
            "input_file": "C:/secret/a.png",
        },
        step_index=0,
        total_steps=2,
    )
    assert rep.params["mode"] == "batch"
    assert rep.params["operation_mode"] == "copy"
    assert rep.params["dry_run"] is False
    assert "folder_path" not in rep.params
    assert "input_file" not in rep.params
    assert any("son adımı olmalıdır" in e for e in rep.errors)
    assert any("Kopyala" in w for w in rep.warnings)
    assert any("Dry-run" in w for w in rep.warnings)

    # missing excel file -> error
    rep_missing = sanitize_scenario_step_params(
        "ai_classification",
        {"method": "excel", "excel_path": str(tmp_path / "nope.xlsx")},
        step_index=0,
        total_steps=1,
    )
    assert any("Excel" in e for e in rep_missing.errors)

    # missing ai labels -> error
    rep_ai = sanitize_scenario_step_params(
        "ai_classification",
        {"method": "ai", "ai_labels": "   "},
        step_index=0,
        total_steps=1,
    )
    assert any("etiket" in e for e in rep_ai.errors)

    # empty rule lines -> warning only
    rep_rule = sanitize_scenario_step_params(
        "ai_classification",
        {"method": "rule", "rule_lines": ""},
        step_index=0,
        total_steps=1,
    )
    assert rep_rule.errors == []
    assert any("fallback" in w for w in rep_rule.warnings)


def test_sanitize_iqe_allows_intermediate_step_and_forces_safe_copy():
    rep = sanitize_scenario_step_params(
        "image_quality_enhancer",
        {"operation_mode": "move", "dry_run": True, "model_key": "aura_sr"},
        step_index=0,
        total_steps=2,
    )
    assert rep.errors == []
    assert rep.params["operation_mode"] == "copy"
    assert rep.params["dry_run"] is False
    assert len(rep.warnings) >= 2


def test_sanitize_smart_studio_inpaint_and_non_chainable_formats():
    rep = sanitize_scenario_step_params(
        "smart_studio",
        {
            "enable_inpaint": True,
            "enable_bg_remove": False,
            "enable_canvas_fit": True,
            "output_format": "pdf",
        },
        step_index=0,
        total_steps=2,
    )
    assert rep.params["enable_inpaint"] is False
    assert any("Inpainting" in w for w in rep.warnings)
    assert any("PDF" in e for e in rep.errors)

    # Terminal PDF is allowed
    rep_term = sanitize_scenario_step_params(
        "smart_studio",
        {"enable_bg_remove": False, "enable_canvas_fit": True, "output_format": "pdf"},
        step_index=1,
        total_steps=2,
    )
    assert rep_term.errors == []


def test_sanitize_renamer_resizer_editor_rules():
    # Renamer Excel mode blocked
    rep_ren = sanitize_scenario_step_params("renamer", {"rename_mode": 1})
    assert any("Excel" in e for e in rep_ren.errors)

    # Resizer non-positive dimensions blocked
    rep_res = sanitize_scenario_step_params(
        "resizer", {"size_mode": "px", "width": 0, "height": 500}
    )
    assert any("0'dan büyük" in e for e in rep_res.errors)

    # Editor single-mode negative lum & low rms warnings + batch_lum_val recovery
    rep_ed_warn = sanitize_scenario_step_params(
        "editor",
        {
            "mode": "single",
            "do_lum": True,
            "auto_lum": False,
            "lum_val": -20.0,
            "do_rms": True,
            "auto_rms": False,
            "rms_val": 1.0,
        },
    )
    assert rep_ed_warn.params["mode"] == "batch"
    assert any("parlaklık" in w for w in rep_ed_warn.warnings)
    assert any("RMS" in w for w in rep_ed_warn.warnings)

    rep_ed_recover = sanitize_scenario_step_params(
        "editor",
        {
            "mode": "single",
            "do_lum": True,
            "lum_val": -20.0,
            "batch_lum_val": 55.0,
            "do_rms": True,
            "rms_val": 1.0,
            "batch_rms_val": 18.0,
        },
    )
    assert rep_ed_recover.params["lum_val"] == 55.0
    assert rep_ed_recover.params["rms_val"] == 18.0


def test_validate_scenario_steps_global_and_cross_extension(tmp_path: Path):
    empty_rep = validate_scenario_steps([])
    assert empty_rep.ok is False

    same_dir_rep = validate_scenario_steps(
        [{"tool": "resizer", "params": {"width": 100, "height": 100}}],
        in_dir=tmp_path,
        out_dir=tmp_path,
    )
    assert same_dir_rep.ok is False
    assert any("aynı olamaz" in e for e in same_dir_rep.errors)

    out_dir = tmp_path / "out"
    chain_rep = validate_scenario_steps(
        [
            {"tool": "resizer", "params": {"width": 100, "height": 100, "format": "WEBP"}},
            {"tool": "renamer", "params": {"rules": [{"tip": "number", "val": "1"}], "exts": [".jpg"]}},
        ],
        in_dir=tmp_path,
        out_dir=out_dir,
    )
    assert chain_rep.ok is True
    assert any("uzantı" in w.lower() or "renamer" in w.lower() for w in chain_rep.warnings)


def test_calculator_service_maps_darwin_to_macos(monkeypatch):
    import platform

    captured: dict[str, object] = {}

    class _FakeLag:
        def estimate_lag_ms(self, **kwargs):
            captured.update(kwargs)
            return 12.0

        def is_suitable_for_research(self, lag_ms):
            return True, ""

    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    svc = CalculatorService()
    svc._lag = _FakeLag()  # type: ignore[assignment]
    res = svc.estimate_system_lag(vsync=True, dual_monitor=False)
    assert captured["platform"] == "macos"
    assert res.inputs["platform"] == "macos"


def test_config_manager_add_recent_file_guards_corrupt_value(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(ConfigManager, "_instance", None)
    cfg = ConfigManager()
    # Corrupt recent_files & max_recent_files
    cfg.set("recent_files", {"not": "a list"})
    cfg.set("max_recent_files", "bad-int")
    cfg.add_recent_file("C:/test/a.png")
    assert cfg.get_recent_files() == ["C:/test/a.png"]
    monkeypatch.setattr(ConfigManager, "_instance", None)


def test_event_bus_logs_subscriber_exception(caplog):
    bus = EventBus()

    def _boom(_ev):
        raise RuntimeError("subscriber blew up")

    bus.subscribe("unit.test", _boom)
    with caplog.at_level(logging.ERROR):
        bus.publish("unit.test", {"x": 1})
    assert "EventBus subscriber failed" in caplog.text


def test_renamer_report_export_creates_valid_workbook(tmp_path: Path):
    out = tmp_path / "renamer_report.xlsx"
    export_renamer_report(
        str(out),
        [{"old": "a/old.png", "new": "a/new.png"}],
        {"not_found": [], "skipped": [], "errors": []},
        {
            "sheet": "Rename Report",
            "sheet_issues": "Issues",
            "old_name": "Old",
            "new_name": "New",
            "old_path": "Old Path",
            "new_path": "New Path",
        },
    )
    wb = openpyxl.load_workbook(out)
    assert wb.active is not None
    assert wb.active.cell(row=2, column=1).value == "old.png"
    wb.close()
