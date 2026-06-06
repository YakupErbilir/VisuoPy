"""
AI Driven image classification worker (single selected method).
"""

from __future__ import annotations

import shutil
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from domain.use_cases.ai_classification_rules import (
    classify_by_rules,
    parse_rule_lines,
    sanitize_folder_name,
    unique_destination_path,
)
from domain.use_cases.ai_classification_ai import choose_best_label, parse_ai_labels
from domain.use_cases.ai_classification_excel import (
    load_excel_label_map,
    resolve_label_from_excel_map,
)
from domain.use_cases.ai_classification_report import (
    write_classification_manifest_json,
    write_classification_report_xlsx,
)
from domain.use_cases.worker_fs import list_supported_image_files
from utils.config_manager import default_vision_siglip_hf_id

class AiClassificationWorker(QObject):
    progress = Signal(int)
    log_message = Signal(str, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, params: dict[str, Any]):
        super().__init__()
        self._params = params
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            result = self._process()
            self.finished.emit(result)
        except Exception:
            self.error.emit(traceback.format_exc())
            self.finished.emit({"ok": False, "processed": 0})

    def _process(self) -> dict[str, Any]:
        input_dir = Path(str(self._params.get("input_dir", "")).strip())
        output_dir = Path(str(self._params.get("output_dir", "")).strip())
        method = str(self._params.get("method", "rule")).strip().lower()
        operation_mode = str(self._params.get("operation_mode", "copy")).strip().lower()
        dry_run = bool(self._params.get("dry_run", False))

        if method not in {"rule", "excel", "ai"}:
            raise ValueError(f"Unsupported method: {method}")
        if operation_mode not in {"copy", "move"}:
            raise ValueError(f"Unsupported operation mode: {operation_mode}")
        if not input_dir.is_dir():
            raise ValueError(f"Input folder not found: {input_dir}")

        output_dir.mkdir(parents=True, exist_ok=True)
        files = list_supported_image_files(input_dir)
        total = len(files)
        if total == 0:
            self.log_message.emit("No supported images found.", "warn")
            return {"ok": True, "processed": 0, "method": method, "mode": operation_mode}

        self.log_message.emit(
            f"AI Classification started: method={method}, mode={operation_mode}, dry_run={dry_run}",
            "info",
        )

        processed = 0
        fallback = sanitize_folder_name(str(self._params.get("fallback_label", "unclassified")))
        rule_specs = parse_rule_lines(str(self._params.get("rule_lines", "")))
        excel_map, excel_warnings = self._load_excel_map_if_needed(method)
        ai_labels = parse_ai_labels(str(self._params.get("ai_labels", "")))
        ai_scorer = self._load_siglip_if_needed(method, ai_labels)
        for w in excel_warnings:
            self.log_message.emit(w, "warn")
        assignments: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        for idx, src in enumerate(files):
            if self._cancel:
                self.log_message.emit("Cancelled.", "warn")
                break

            try:
                target_label = self._target_label_for(
                    src, method, rule_specs, fallback, excel_map, ai_scorer, ai_labels
                )
                target_dir = output_dir / target_label
                dst = unique_destination_path(target_dir, src.name)
                status = "planned" if dry_run else "applied"
                if not dry_run:
                    if operation_mode == "move":
                        shutil.move(str(src), str(dst))
                    else:
                        shutil.copy2(src, dst)
                assignments.append(
                    {
                        "source": str(src),
                        "target": str(dst),
                        "label": target_label,
                        "operation": operation_mode,
                        "status": status,
                    }
                )
                processed += 1
            except Exception as e:
                err_msg = str(e)
                errors.append({"file": str(src), "error": err_msg})
                assignments.append(
                    {
                        "source": str(src),
                        "target": "",
                        "label": fallback,
                        "operation": operation_mode,
                        "status": "error",
                        "error": err_msg,
                    }
                )
                self.log_message.emit(f"Failed: {src.name} ({err_msg})", "err")
            self.progress.emit(int(((idx + 1) / total) * 100))

        report_path = write_classification_report_xlsx(output_dir, assignments)
        method_cfg: dict[str, Any] = {
            "fallback_label": fallback,
            "rules_used": len(rule_specs),
            "excel_map_size": len(excel_map),
            "ai_labels_used": len(ai_labels),
        }
        if method == "ai":
            try:
                method_cfg["ai_decision_threshold"] = max(
                    0.0,
                    min(1.0, float(self._params.get("ai_decision_threshold", 0.0))),
                )
            except (TypeError, ValueError):
                method_cfg["ai_decision_threshold"] = 0.0
        manifest_payload = {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "input_dir": str(input_dir),
            "output_dir": str(output_dir),
            "method": method,
            "operation_mode": operation_mode,
            "dry_run": dry_run,
            "summary": {
                "total": total,
                "processed": processed,
                "errors": len(errors),
                "cancelled": bool(self._cancel),
            },
            "method_config": method_cfg,
            "assignments": assignments,
            "errors": errors,
            "rollback": {
                "supported": not dry_run,
                "hint": "Reverse source/target for applied move/copy records.",
            },
        }
        manifest_path = write_classification_manifest_json(output_dir, manifest_payload)
        self.log_message.emit(f"Report: {report_path.name}", "info")
        self.log_message.emit(f"Manifest: {manifest_path.name}", "info")
        self.log_message.emit(
            f"Classification finished: {processed}/{total} files", "ok"
        )
        return {
            "ok": len(errors) == 0,
            "processed": processed,
            "total": total,
            "method": method,
            "mode": operation_mode,
            "dry_run": dry_run,
            "target_dir": str(output_dir),
            "rules_used": len(rule_specs),
            "excel_map_size": len(excel_map),
            "ai_labels_used": len(ai_labels),
            "errors": len(errors),
            "report_path": str(report_path),
            "manifest_path": str(manifest_path),
        }

    def _target_label_for(
        self,
        src: Path,
        method: str,
        rule_specs: list[Any],
        fallback: str,
        excel_map: dict[str, str],
        ai_scorer: Any | None,
        ai_labels: list[str],
    ) -> str:
        if method == "rule":
            label = classify_by_rules(src.name, rule_specs, fallback)
            return sanitize_folder_name(label)
        if method == "excel":
            label = resolve_label_from_excel_map(src.name, excel_map, fallback)
            return sanitize_folder_name(label)
        if method == "ai":
            label = self._predict_ai_label(src, ai_scorer, ai_labels, fallback)
            return sanitize_folder_name(label)
        return fallback

    def _predict_ai_label(
        self, src: Path, ai_scorer: Any | None, ai_labels: list[str], fallback: str
    ) -> str:
        if ai_scorer is None or not ai_labels:
            return fallback
        try:
            from PIL import Image

            with Image.open(src) as img:
                pil_rgb = img.convert("RGB")
                thr = self._params.get("ai_decision_threshold", 0.0)
                try:
                    thr_f = float(thr)
                except (TypeError, ValueError):
                    thr_f = 0.0
                thr_f = max(0.0, min(1.0, thr_f))
                best = choose_best_label(
                    pil_rgb,
                    scorer=ai_scorer,
                    labels=ai_labels,
                    min_confidence=thr_f,
                )
                return best or fallback
        except Exception as e:
            self.log_message.emit(f"AI label failed for {src.name}: {e}", "warn")
            return fallback

    def _load_excel_map_if_needed(self, method: str) -> tuple[dict[str, str], list[str]]:
        if method != "excel":
            return {}, []
        excel_path = str(self._params.get("excel_path", "")).strip()
        if not excel_path:
            raise ValueError("Excel method selected but excel_path is empty.")
        sheet_name = str(self._params.get("excel_sheet", "")).strip()
        key_col = str(self._params.get("excel_key_col", "filename")).strip() or "filename"
        label_col = str(self._params.get("excel_label_col", "label")).strip() or "label"
        mapping, warnings = load_excel_label_map(
            excel_path,
            sheet_name=sheet_name,
            key_col=key_col,
            label_col=label_col,
        )
        self.log_message.emit(
            f"Excel mapping loaded: {len(mapping)} rows ({Path(excel_path).name})", "info"
        )
        return mapping, warnings

    def _load_siglip_if_needed(self, method: str, labels: list[str]) -> Any | None:
        if method != "ai":
            return None
        if not labels:
            raise ValueError("AI method selected but ai_labels is empty.")
        from domain.use_cases.vision_semantic.device_util import pick_torch_device
        from domain.use_cases.vision_semantic.siglip_scorer import SiglipScorer

        model_id = str(self._params.get("ai_model_id", "")).strip() or default_vision_siglip_hf_id()
        device = pick_torch_device(str(self._params.get("torch_device", "")).strip() or None)
        self.log_message.emit(f"Loading SigLIP model ({model_id}) on {device}...", "info")
        scorer = SiglipScorer(model_id, device)
        self.log_message.emit("SigLIP model ready.", "ok")
        return scorer

