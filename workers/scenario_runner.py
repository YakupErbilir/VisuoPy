"""
Scenario Runner - Pipeline tabanlı senaryo motoru
Düzeltmeler:
  - size_mode 'pixel' → 'px' (FIX #6)
  - ExcelMappingWorker.progress sinyali eklendi (FIX #12)
  - FlexibleScenarioRunner QTimer.singleShot → exec() ile event loop güvencesi
  - [MİMARİ] Sinyal Dumanı/GUI Freeze önlendi (Sessiz Çalışma Modu entegre edildi)
  - [MİMARİ] EditorWorker stub kaldırıldı, gerçek filtreleme motoruna bağlandı
"""

from pathlib import Path
from typing import List, Dict, Any
import traceback
import logging

from PySide6.QtCore import QObject, QThread, Signal, QTimer, QEventLoop

logger = logging.getLogger(__name__)

from application.contracts.scenario_payloads import (
    scenario_step_outcome,
    scenario_step_started_payload,
    scenario_workflow_finished_payload,
)
from domain.use_cases.analysis_csv_export import write_scenario_analysis_xlsx
from domain.use_cases.analyzer_preprocess import normalize_preprocess_config
from domain.use_cases.analyzer_scenario_params import (
    merge_analyzer_step_params,
    normalize_detection_mode_for_analysis,
)
from domain.use_cases.scenario_input_paths import resolve_scenario_step_input_dir
from domain.use_cases.worker_fs import SUPPORTED_IMAGE_EXTENSIONS, list_supported_image_files
from infrastructure.events import event_bus
from application.services.profile_service import measure_input_bytes
from application.services.settings_service import get_settings

from .file_mode import FileMode, parse_file_mode
from .workers import (
    ResizeWorker,
    RenameWorker,
    AnalysisWorker,
    EditorWorker,
    AiClassificationWorker,
    ImageQualityEnhancerWorker,
)

class ScenarioStepRunner(QObject):
    """Tek bir senaryo adımını çalıştırır."""

    log      = Signal(str, str)
    progress = Signal(int, int)
    finished = Signal(bool, dict)

    def __init__(self, step_config: dict, input_dir: Path, output_dir: Path):
        super().__init__()
        self.step_config = step_config
        self.input_dir   = Path(input_dir)
        self.output_dir  = Path(output_dir)
        self._worker     = None

    def run(self):
        tool   = self.step_config.get("tool", "")
        params = self.step_config.get("params", {})
        self.log.emit(f"[STEP] {tool} başlatılıyor...", "info")
        try:
            dispatch = {
                "resizer":  self._run_resizer,
                "renamer":  self._run_renamer,
                "analyzer": self._run_analyzer,
                "editor":   self._run_editor,
                "ai_classification": self._run_ai_classification,
                "image_quality_enhancer": self._run_image_quality_enhancer,
            }
            fn = dispatch.get(tool)
            if fn is None:
                raise ValueError(f"Bilinmeyen tool: {tool}")
            fn(params)
        except Exception as e:
            self.log.emit(f"{tool} hatası: {e}\n{traceback.format_exc()}", "err")
            self.finished.emit(False, {"error": str(e)})

    def _run_resizer(self, params: dict):
        worker_params = params.copy()
        worker_params["input_path"] = str(self.input_dir)
        worker_params["output_dir"] = str(self.output_dir)
        worker_params["mode"]       = parse_file_mode(
            params.get("mode"), default=FileMode.BATCH
        )
        worker_params.setdefault("size_mode",     "px")
        worker_params.setdefault("width",         800)
        worker_params.setdefault("height",        600)
        worker_params.setdefault("ratio",         100)
        worker_params.setdefault("vert_to_hor",   False)
        worker_params.setdefault("hor_to_vert",   False)
        worker_params.setdefault("rotate_deg",    0)
        worker_params.setdefault("resize_method", "stretch")
        worker_params.setdefault("format",        "JPEG")
        worker_params.setdefault("quality",       85)

        self._worker = ResizeWorker(worker_params)
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        
        # Signal bağlantıları
        self._worker.log.connect(lambda m, l: self.log.emit(f"[RESIZE] {m}", l))
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(
            lambda ok, fail: self._on_worker_done(ok, ok + fail, "resizer"))
        
        # Thread başladığında worker.run() çağrılacak
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        
        self._thread.start()

    def _run_renamer(self, params: dict):
        import shutil

        files = list_supported_image_files(self.input_dir)
        for f in files:
            shutil.copy2(f, self.output_dir / f.name)

        rules = params.get("rules", []) or [
            {"tip": "text",   "val": ""},
            {"tip": "number", "val": "1"},
        ]
        sep        = params.get("sep", "_")
        exts       = set(params.get("exts", [])) or set(SUPPORTED_IMAGE_EXTENSIONS)

        # [DÜZELTME] Thread ile asenkron çalıştır
        self._worker = RenameWorker(
            folder=str(self.output_dir),
            mode=FileMode.BATCH,
            single_file="",
            rules=rules,
            separator=sep,
            selected_exts=exts,
            dry_run=False,
        )
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        
        # [MİMARİ] Arayüz donmasını engellemek için sadece HATA loglarını ilet
        self._worker.log.connect(lambda m, l: self.log.emit(f"[RENAME] {m}", l) if l == "err" else None)
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(
            lambda count, _ul, _ex: self._on_worker_done(count, len(files), "renamer"))
        
        # Thread yönetimi
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        
        self._thread.start()

    def _run_analyzer(self, params: dict):
        params = merge_analyzer_step_params(params)
        mode = parse_file_mode(params.get("mode"), default=FileMode.BATCH)
        metrics = set(params.get("metrics", ["mean_luminance", "rms_contrast", "entropy"]))
        pp = normalize_preprocess_config(params.get("preprocess"))

        # [DÜZELTME] Thread ile asenkron çalıştır
        det_mode = normalize_detection_mode_for_analysis(params.get("detection_mode"))
        det_thr = params.get("detection_threshold", 0.35)
        self._worker = AnalysisWorker(
            str(self.input_dir),
            mode,
            metrics,
            preprocess=pp,
            detection_mode=det_mode,
            detection_threshold=det_thr,
            siglip_focus_profile=params.get("siglip_focus_profile", "default"),
            siglip_custom_prompts=params.get("siglip_custom_prompts"),
        )
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        
        # [MİMARİ] Arayüz donmasını engellemek için sadece HATA loglarını ilet
        self._worker.log_message.connect(lambda m, l: self.log.emit(f"[ANALYZE] {m}", l) if l == "err" else None)
        self._worker.progress.connect(lambda pct: self.progress.emit(pct, 100))
        self._worker.finished.connect(
            lambda results: self._on_analyzer_done(results))
        
        # Thread yönetimi
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        
        self._thread.start()

    def _on_analyzer_done(self, results: list):
        self._export_analysis_excel(results)

        def _emit():
            self._on_worker_done(len(results), max(len(results), 1), "analyzer")

        if hasattr(self, '_thread') and self._thread and self._thread.isRunning():
            self._thread.finished.connect(_emit)
        else:
            _emit()

    def _export_analysis_excel(self, results: list):
        try:
            # Analyzer step should not break image-chain folders:
            # write Excel next to current processed images (step input dir).
            xlsx_path = write_scenario_analysis_xlsx(self.input_dir, results)
            self.log.emit(f"Excel kaydedildi: {xlsx_path.name}", "ok")
        except Exception as e:
            self.log.emit(f"Excel dışa aktarma hatası: {e}", "err")

    def _run_editor(self, params: dict):
        wp = params.copy()
        wp["folder_path"] = str(self.input_dir)
        wp["out_dir"]     = str(self.output_dir)

        if not self.input_dir.exists():
            self._on_worker_done(0, 0, "editor")
            return

        files = list_supported_image_files(self.input_dir)
        total = len(files)

        # [DÜZELTME] Thread ile asenkron çalıştır
        self._worker = EditorWorker(FileMode.BATCH, False, wp)
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        
        # [MİMARİ] Arayüz donmasını engellemek için sadece HATA loglarını ilet
        self._worker.log_message.connect(lambda m, l: self.log.emit(f"[EDITOR] {m}", l) if l == "err" else None)
        self._worker.progress.connect(lambda pct: self.progress.emit(pct, 100))
        self._worker.finished.connect(
            lambda ok: self._on_worker_done(total if ok else 0, total, "editor"))
        self._worker.error.connect(lambda e: self.log.emit(f"HATA: {e}", "err"))
        
        # Thread yönetimi
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        
        self._thread.start()

    def _on_worker_done(self, success_count: int, total_count: int, tool: str):
        success = success_count > 0 or total_count == 0
        self.log.emit(f"✓ {tool} tamamlandı: {success_count}/{total_count}", "ok")
        payload = {
            "tool":      tool,
            "processed": success_count,
            "total":     total_count,
        }

        def _emit():
            self.finished.emit(success, payload)

        if hasattr(self, '_thread') and self._thread and self._thread.isRunning():
            self._thread.finished.connect(_emit)
        else:
            _emit()

    def _run_ai_classification(self, params: dict):
        wp = params.copy()
        wp["input_dir"] = str(self.input_dir)
        wp["output_dir"] = str(self.output_dir)
        self._worker = AiClassificationWorker(wp)
        self._thread = QThread()
        self._worker.moveToThread(self._thread)

        self._worker.log_message.connect(lambda m, l: self.log.emit(f"[AI-CLS] {m}", l))
        self._worker.progress.connect(lambda pct: self.progress.emit(pct, 100))
        self._worker.error.connect(lambda e: self.log.emit(f"AI Classification hatası: {e}", "err"))
        self._worker.finished.connect(self._on_ai_classification_done)

        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _on_ai_classification_done(self, result: dict):
        processed = int(result.get("processed", 0))
        total = int(result.get("total", 0))
        success = bool(result.get("ok", False))
        payload = {
            "tool": "ai_classification",
            "processed": processed,
            "total": total,
            "errors": int(result.get("errors", 0)),
            "dry_run": bool(result.get("dry_run", False)),
            "report_path": str(result.get("report_path", "")),
            "manifest_path": str(result.get("manifest_path", "")),
        }

        def _emit():
            self.finished.emit(success, payload)

        if hasattr(self, '_thread') and self._thread and self._thread.isRunning():
            self._thread.finished.connect(_emit)
        else:
            _emit()

    def _run_image_quality_enhancer(self, params: dict):
        wp = params.copy()
        wp["input_dir"] = str(self.input_dir)
        wp["output_dir"] = str(self.output_dir)
        self._worker = ImageQualityEnhancerWorker(wp)
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._worker.log_message.connect(lambda m, l: self.log.emit(f"[IQE] {m}", l))
        self._worker.progress.connect(lambda pct: self.progress.emit(pct, 100))
        self._worker.error.connect(lambda e: self.log.emit(f"IQE hatası: {e}", "err"))
        self._worker.finished.connect(self._on_iqe_done)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _on_iqe_done(self, result: dict):
        success = bool(result.get("ok", False))
        payload = {
            "tool": "image_quality_enhancer",
            "processed": int(result.get("processed", 0)),
            "total": int(result.get("total", 0)),
            "errors": int(result.get("errors", 0)),
            "dry_run": bool(result.get("dry_run", False)),
            "cache_missing": bool(result.get("cache_missing", False)),
        }

        def _emit():
            self.finished.emit(success, payload)

        if hasattr(self, '_thread') and self._thread and self._thread.isRunning():
            self._thread.finished.connect(_emit)
        else:
            _emit()

    def cancel(self):
        if self._worker and hasattr(self._worker, "cancel"):
            self._worker.cancel()
        if hasattr(self, "_thread") and self._thread:
            self._thread.quit()
            self._thread.wait(1000)

class FlexibleScenarioRunner(QObject):
    """
    Esnek Senaryo Runner.
    Her adım farklı input_source kullanabilir:
      "original"  → ilk girdi klasörü
      "previous"  → bir önceki adımın çıktısı
      "step_N"    → N. adımın çıktısı (0-indexed)
      "path:..."  → belirli bir yol
    """

    step_started  = Signal(int, str)
    step_finished = Signal(int, bool, str)
    log           = Signal(str, str)
    progress      = Signal(int, int)
    sub_progress  = Signal(int, int)
    workflow_finished = Signal(bool, list)

    def __init__(self, steps: List[dict], input_dir: Path, output_base_dir: Path):
        super().__init__()
        self.steps            = steps
        self.input_dir        = Path(input_dir)
        self.output_base_dir  = Path(output_base_dir)
        self.results          = []
        self._step_outputs    = {}
        self._current_step    = 0
        self._is_running      = False
        self._current_runner  = None
        self._cancel_requested = False
        self._step_delay_ms = 0
        self._stop_on_error = True

    def start(self):
        if self._is_running:
            self.log.emit("Workflow zaten çalışıyor!", "warn")
            return
        s = get_settings()
        try:
            self._step_delay_ms = max(
                0, int(float(s.get("step_delay", 0) or 0) * 1000)
            )
        except (TypeError, ValueError):
            self._step_delay_ms = 0
        self._stop_on_error = bool(s.get("stop_on_error", True))
        self._is_running   = True
        self._current_step = 0
        self.results       = []
        self._step_outputs = {}
        self.log.emit(f"=== Workflow Başladı: {len(self.steps)} adım ===", "info")
        self._run_next_step()

    def _get_input_for_step(self, step_index: int) -> Path:
        source = self.steps[step_index].get("input_source", "previous")
        path, warns = resolve_scenario_step_input_dir(
            step_index=step_index,
            input_source=source,
            original_dir=self.input_dir,
            step_outputs=self._step_outputs,
        )
        for w in warns:
            self.log.emit(w, "warn")
        return path

    def _run_next_step(self):
        if not self._is_running or self._current_step >= len(self.steps):
            self._finish_workflow()
            return

        step = self.steps[self._current_step]
        tool = step.get("tool", "")
        params = step.get("params", {}) or {}

        if tool in {"ai_classification", "image_quality_enhancer"} and self._current_step < len(self.steps) - 1:
            self.log.emit(
                f"{tool} adımı zincirin son adımı olmalıdır.",
                "err",
            )
            self.results.append({
                "step": self._current_step,
                "tool": tool,
                "success": False,
                "result": {"error": f"{tool} must be terminal step"},
            })
            self._finish_workflow()
            return

        step_input  = self._get_input_for_step(self._current_step)
        step_output = self.output_base_dir / f"{self._current_step + 1:02d}_{tool}"
        step_output.mkdir(parents=True, exist_ok=True)
        chain_output = step_input if tool == "analyzer" else step_output
        self._step_outputs[self._current_step] = chain_output

        self.log.emit(
            f"Adım {self._current_step + 1}/{len(self.steps)}: {tool}", "info")
        self.step_started.emit(self._current_step, tool)
        self.progress.emit(self._current_step + 1, len(self.steps))

        event_bus.publish(
            "scenario.step.started",
            scenario_step_started_payload(
                step_index=self._current_step,
                tool=tool,
                input_path=step_input,
                output_path=chain_output,
            ),
        )

        runner = ScenarioStepRunner(step, step_input, step_output)
        self._current_runner = runner
        runner.log.connect(self.log)
        runner.progress.connect(self.sub_progress)
        runner.finished.connect(
            lambda ok, result: self._on_step_done(ok, result, chain_output))
        runner.run()

    def _on_step_done(self, success: bool, result: dict, chain_output: Path):
        if self._current_runner:
            try:
                self._current_runner.log.disconnect(self.log)
            except Exception as e:
                logger.debug("Log disconnect failed: %s", e)
            runner = self._current_runner
            self._current_runner = None

            def _safe_delete():
                try:
                    if hasattr(runner, '_thread') and runner._thread:
                        try:
                            if runner._thread.isRunning():
                                runner._thread.quit()
                                runner._thread.wait(5000)
                        except RuntimeError as e:
                            logger.debug("Thread already deleted during safe delete: %s", e)
                except RuntimeError as e:
                    logger.debug("Thread access failed during safe delete: %s", e)
                try:
                    runner.deleteLater()
                except RuntimeError as e:
                    logger.debug("Runner already deleted during safe delete: %s", e)

            QTimer.singleShot(300, _safe_delete)

        step = self.steps[self._current_step]
        tool = step.get("tool", "")
        step_input = self._get_input_for_step(self._current_step)

        detail = result if isinstance(result, dict) else {}
        envelope = scenario_step_outcome(
            step_index=self._current_step,
            tool=tool,
            success=success,
            detail=detail,
            input_path=step_input,
            output_path=chain_output,
            bytes_input=measure_input_bytes(step_input),
        )
        self.results.append({
            "step":    self._current_step,
            "tool":    tool,
            "success": success,
            "result":  result,
            "input":   str(step_input),
            "output":  str(chain_output),
            "envelope": envelope,
        })
        event_bus.publish("scenario.step.finished", dict(envelope))

        self.step_finished.emit(self._current_step, success, f"{tool} tamamlandı")
        if not success:
            self.log.emit(f"✗ Adım {self._current_step + 1} başarısız!", "err")
            if self._stop_on_error:
                self._finish_workflow()
                return

        self._current_step += 1
        if self._step_delay_ms > 0:
            QTimer.singleShot(self._step_delay_ms, self._run_next_step)
        else:
            self._run_next_step()

    def _finish_workflow(self):
        self._is_running = False
        all_ok = all(r["success"] for r in self.results)
        ok_count = sum(1 for r in self.results if r["success"])
        total_processed = 0
        total_total = 0
        total_errors = 0
        for r in self.results:
            detail = r.get("result", {}) if isinstance(r, dict) else {}
            if not isinstance(detail, dict):
                continue
            p = int(detail.get("processed", 0) or 0)
            t = int(detail.get("total", 0) or 0)
            e = int(detail.get("errors", 0) or 0)
            total_processed += max(0, p)
            total_total += max(0, t)
            total_errors += max(0, e if e > 0 else (t - p))
        level = "ok" if all_ok else "warn"
        self.log.emit(
            f"=== Workflow Bitti: {ok_count}/{len(self.results)} başarılı ===", level)
        wf_payload = scenario_workflow_finished_payload(
            workflow_success=all_ok,
            step_count=len(self.results),
            ok_count=ok_count,
            cancelled=self._cancel_requested,
            processed=total_processed,
            total=total_total,
            errors=total_errors,
        )
        event_bus.publish("scenario.workflow.finished", dict(wf_payload))
        self.workflow_finished.emit(all_ok, self.results)

    def cancel(self):
        self._cancel_requested = True
        self._is_running = False
        if self._current_runner:
            self._current_runner.cancel()
        self.log.emit("Workflow iptal ediliyor...", "warn")
        event_bus.publish("scenario.cancelled", {"source": "scenario", "reason": "user"})

class FlexibleScenarioThread(QThread):
    """
    FlexibleScenarioRunner'ı ayrı thread'de çalıştırır.
    exec() çağrısı QTimer.singleShot'un düzgün çalışması için event loop başlatır.
    """

    step_started  = Signal(int, str)
    step_finished = Signal(int, bool, str)
    log           = Signal(str, str)
    progress      = Signal(int, int)
    sub_progress  = Signal(int, int)
    workflow_finished = Signal(bool, list)

    def __init__(self, steps: List[dict], input_dir: Path, output_base_dir: Path):
        super().__init__()
        self.steps            = steps
        self.input_dir        = input_dir
        self.output_base_dir  = output_base_dir
        self._runner          = None

    def run(self):
        self._last_success = False
        self._last_results = []

        self._runner = FlexibleScenarioRunner(
            self.steps, self.input_dir, self.output_base_dir)
        self._runner.step_started.connect(self.step_started)
        self._runner.step_finished.connect(self.step_finished)
        self._runner.log.connect(self.log)
        self._runner.progress.connect(self.progress)
        self._runner.sub_progress.connect(self.sub_progress)
        self._runner.workflow_finished.connect(self._on_runner_finished)
        self._runner.start()
        self.exec()   # ← QTimer.singleShot için event loop zorunlu

        # exec() döndükten sonra thread tamamen bitmiş olur;
        # finished sinyalini burada emit et (thread-safe)
        self.workflow_finished.emit(self._last_success, self._last_results)

    def _on_runner_finished(self, success: bool, results: list):
        self._last_success = success
        self._last_results = results
        self.quit()   # event loop'u kapat

    def cancel(self):
        if self._runner:
            self._runner.cancel()
        self.quit()
        self.wait(2000)

# Geriye uyumluluk
ScenarioPipelineThread = FlexibleScenarioThread