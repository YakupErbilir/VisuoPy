import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, ListFilter, Lock, Plus, ScanEye, Sparkles, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import type { ExcelInspectResponse } from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { PresetBar } from "../components/common/PresetBar";
import { ModelGatePill } from "../components/models/ModelGatePill";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

interface RuleRow {
  id: number;
  kind: "contains" | "regex";
  pattern: string;
  target: string;
}

interface AssignmentRow {
  file: string;
  label: string;
  target: string;
}

function downloadCsv(filename: string, headers: string[], rows: string[][]) {
  const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const lines = [headers.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))];
  const blob = new Blob([`\uFEFF${lines.join("\n")}`], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const AiClassificationView: React.FC = () => {
  const { modelsByKey, jobs, trackJob, fileMode } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);

  const activeInput = fileMode === "single" ? singleFile : inputDir;
  const [mode, setMode] = useState<"rules" | "excel" | "ai" | "rtdetr">("rules");

  // Structured rules builder
  const [ruleRows, setRuleRows] = useState<RuleRow[]>([
    { id: 1, kind: "contains", pattern: "", target: "" },
  ]);
  const [nextRuleId, setNextRuleId] = useState(2);

  // Excel mapping state
  const [excelPath, setExcelPath] = useState("");
  const [excelMeta, setExcelMeta] = useState<ExcelInspectResponse | null>(null);
  const [excelSheet, setExcelSheet] = useState("");
  const [excelKeyCol, setExcelKeyCol] = useState("filename");
  const [excelLabelCol, setExcelLabelCol] = useState("label");

  // AI / SigLIP label chips
  const [labelChips, setLabelChips] = useState<string[]>([
    "person",
    "animal",
    "object",
    "landscape",
  ]);
  const [chipDraft, setChipDraft] = useState("");
  const [minConfidence, setMinConfidence] = useState(0.35);

  const [fallback, setFallback] = useState("unclassified");
  const [operation, setOperation] = useState<"copy" | "move">("copy");
  const [dryRun, setDryRun] = useState(true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const siglipReady = Boolean(modelsByKey["siglip"]?.installed);
  const rtdetrReady = Boolean(modelsByKey["rtdetr"]?.installed);
  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const counts = (activeJob?.result?.counts_by_label ?? null) as Record<string, number> | null;
  const assignments = (activeJob?.result?.assignments ?? []) as AssignmentRow[];

  useEffect(() => {
    const trimmed = excelPath.trim();
    if (mode !== "excel" || !trimmed) {
      setExcelMeta(null);
      return;
    }
    let cancelled = false;
    api
      .inspectExcel(trimmed)
      .then((meta) => {
        if (cancelled) return;
        setExcelMeta(meta);
        const firstSheet = meta.sheets[0] ?? "";
        setExcelSheet((prev) => (prev && meta.sheets.includes(prev) ? prev : firstSheet));
        const cols = meta.columns[firstSheet] ?? [];
        if (cols.length >= 1) {
          setExcelKeyCol((prev) => (prev && cols.includes(prev) ? prev : cols[0] ?? "filename"));
        }
        if (cols.length >= 2) {
          setExcelLabelCol((prev) => (prev && cols.includes(prev) ? prev : cols[1] ?? "label"));
        }
      })
      .catch(() => {
        if (!cancelled) setExcelMeta(null);
      });
    return () => {
      cancelled = true;
    };
  }, [excelPath, mode]);

  const handleSheetChange = (sheet: string) => {
    setExcelSheet(sheet);
    const cols = excelMeta?.columns[sheet] ?? [];
    if (cols.length >= 1 && !cols.includes(excelKeyCol)) {
      setExcelKeyCol(cols[0] ?? "filename");
    }
    if (cols.length >= 2 && !cols.includes(excelLabelCol)) {
      setExcelLabelCol(cols[1] ?? "label");
    }
  };

  const addRuleRow = () => {
    setRuleRows((prev) => [
      ...prev,
      { id: nextRuleId, kind: "contains", pattern: "", target: "" },
    ]);
    setNextRuleId((n) => n + 1);
  };

  const updateRuleRow = (id: number, patch: Partial<Omit<RuleRow, "id">>) => {
    setRuleRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  };

  const removeRuleRow = (id: number) => {
    setRuleRows((prev) => (prev.length > 1 ? prev.filter((r) => r.id !== id) : prev));
  };

  const serializedRulesText = ruleRows
    .filter((r) => r.pattern.trim() && r.target.trim())
    .map((r) =>
      r.kind === "regex"
        ? `re:${r.pattern.trim()} => ${r.target.trim()}`
        : `${r.pattern.trim()} => ${r.target.trim()}`
    )
    .join("\n");

  const addChip = () => {
    const clean = chipDraft.trim();
    if (!clean) return;
    if (!labelChips.includes(clean)) {
      setLabelChips((prev) => [...prev, clean]);
    }
    setChipDraft("");
  };

  const removeChip = (lbl: string) => {
    setLabelChips((prev) => prev.filter((c) => c !== lbl));
  };

  const handleRun = async () => {
    setErrMsg(null);
    try {
      const res = await api.runAiClassification({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        mode,
        rules_text: serializedRulesText,
        excel_path: excelPath.trim(),
        excel_sheet_name: excelSheet || undefined,
        excel_key_col: excelKeyCol || undefined,
        excel_label_col: excelLabelCol || undefined,
        ai_labels: labelChips.join(", "),
        min_confidence: mode === "ai" || mode === "rtdetr" ? minConfidence : undefined,
        fallback_label: fallback,
        operation,
        dry_run: dryRun,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "ai_classification", dict.aiClassification.title);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const getCurrentParams = () => ({
    mode,
    rules_text: serializedRulesText,
    excel_path: excelPath.trim(),
    excel_sheet_name: excelSheet,
    excel_key_col: excelKeyCol,
    excel_label_col: excelLabelCol,
    ai_labels: labelChips.join(", "),
    min_confidence: minConfidence,
    fallback_label: fallback,
    operation,
    dry_run: dryRun,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (p.mode === "rules" || p.mode === "excel" || p.mode === "ai" || p.mode === "rtdetr") {
      setMode(p.mode);
    }
    if (typeof p.rules_text === "string" && p.rules_text.trim()) {
      const parsed: RuleRow[] = [];
      let id = 1;
      for (const rawLine of p.rules_text.split(/\r?\n/)) {
        const line = rawLine.trim();
        if (!line || !line.includes("=>")) continue;
        const [lhs, rhs] = line.split("=>", 2);
        const pat = (lhs ?? "").trim();
        const tgt = (rhs ?? "").trim();
        if (!pat || !tgt) continue;
        if (pat.toLowerCase().startsWith("re:")) {
          parsed.push({ id: id++, kind: "regex", pattern: pat.slice(3).trim(), target: tgt });
        } else {
          parsed.push({ id: id++, kind: "contains", pattern: pat, target: tgt });
        }
      }
      if (parsed.length > 0) {
        setRuleRows(parsed);
        setNextRuleId(id);
      }
    }
    if (typeof p.excel_path === "string") setExcelPath(p.excel_path);
    if (typeof p.excel_sheet_name === "string") setExcelSheet(p.excel_sheet_name);
    if (typeof p.excel_key_col === "string") setExcelKeyCol(p.excel_key_col);
    if (typeof p.excel_label_col === "string") setExcelLabelCol(p.excel_label_col);
    if (typeof p.ai_labels === "string") {
      const list = p.ai_labels.split(",").map((s) => s.trim()).filter(Boolean);
      if (list.length > 0) setLabelChips(list);
    }
    if (typeof p.min_confidence === "number") setMinConfidence(p.min_confidence);
    if (typeof p.fallback_label === "string") setFallback(p.fallback_label);
    if (p.operation === "copy" || p.operation === "move") setOperation(p.operation);
    if (typeof p.dry_run === "boolean") setDryRun(p.dry_run);
  };

  const handleExportCsv = () => {
    if (assignments.length === 0) return;
    downloadCsv(
      "classification_assignments.csv",
      ["file", "label", "target"],
      assignments.map((a) => [a.file, a.label, a.target])
    );
  };

  const canRun =
    Boolean(activeInput.trim()) &&
    Boolean(outputDir.trim()) &&
    (mode !== "ai" || siglipReady) &&
    (mode !== "rtdetr" || rtdetrReady);

  const activeColumns = excelSheet ? excelMeta?.columns[excelSheet] ?? [] : [];
  const inputCls =
    "font-mono-num h-8 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none disabled:opacity-45";

  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex w-full max-w-[900px] flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
            <div>
              <h2 className="font-display text-[19px] font-semibold">
                {dict.aiClassification.title}
              </h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.aiClassification.subtitle}
              </p>
            </div>
            <PresetBar
              toolKey="ai_classification"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <FolderPathField
              label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
              value={activeInput}
              onChange={fileMode === "single" ? setSingleFile : setInputDir}
              mode={fileMode === "single" ? "file" : "dir"}
              inspect
            />
            <FolderPathField label={dict.batch.outputFolder} value={outputDir} onChange={setOutputDir} />
          </div>

          {/* 4 Kinetic Mode tabs */}
          <KineticTabs<"rules" | "excel" | "ai" | "rtdetr">
            layoutId="aicls-mode-tabs"
            value={mode}
            onChange={setMode}
            items={[
              { id: "rules", label: dict.phase4.modeRules, icon: ListFilter, color: "var(--group-analysis)" },
              { id: "excel", label: dict.phase4.modeExcel, icon: FileSpreadsheet, color: "var(--group-system)" },
              {
                id: "ai",
                label: dict.ext.modeAi,
                icon: siglipReady ? Sparkles : Lock,
                color: siglipReady ? "var(--accent)" : "var(--gate-amber)",
              },
              {
                id: "rtdetr",
                label: dict.phase4.modeRtdetr,
                icon: rtdetrReady ? ScanEye : Lock,
                color: rtdetrReady ? "var(--group-stimulus)" : "var(--gate-amber)",
              },
            ]}
          />

          {/* Structured Rule Row Builder */}
          {mode === "rules" && (
            <div className="flex flex-col gap-2">
              <div className="flex flex-col gap-1.5">
                {ruleRows.map((row) => (
                  <div
                    key={row.id}
                    className="grid grid-cols-[120px_1fr_1fr_auto] items-center gap-2"
                  >
                    <select
                      value={row.kind}
                      onChange={(e) =>
                        updateRuleRow(row.id, {
                          kind: e.target.value as "contains" | "regex",
                        })
                      }
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      <option value="contains">{dict.phase4.ruleContains}</option>
                      <option value="regex">{dict.phase4.ruleRegex}</option>
                    </select>
                    <input
                      value={row.pattern}
                      onChange={(e) => updateRuleRow(row.id, { pattern: e.target.value })}
                      placeholder={dict.phase4.patternPlaceholder}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <input
                      value={row.target}
                      onChange={(e) => updateRuleRow(row.id, { target: e.target.value })}
                      placeholder={dict.phase4.targetPlaceholder}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <button
                      type="button"
                      onClick={() => removeRuleRow(row.id)}
                      disabled={ruleRows.length <= 1}
                      className="inline-flex h-8 w-8 items-center justify-center border disabled:opacity-35"
                      style={{
                        borderColor: "var(--border-hairline)",
                        color: "var(--text-muted)",
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <button
                type="button"
                onClick={addRuleRow}
                className="inline-flex h-8 w-fit items-center gap-1.5 border px-3 text-[12px] font-medium"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--border-strong)",
                  color: "var(--text-primary)",
                }}
              >
                <Plus className="h-3.5 w-3.5" />
                <span>{dict.phase4.addRuleRow}</span>
              </button>
            </div>
          )}

          {/* Excel Mapping */}
          {mode === "excel" && (
            <div className="flex flex-col gap-3">
              <FolderPathField
                label={dict.ext.excelPath}
                value={excelPath}
                onChange={setExcelPath}
                mode="file"
                placeholder="C:/labels/mapping.xlsx"
              />
              {excelMeta && excelMeta.sheets.length > 0 && (
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {dict.phase4.excelSheet}
                    </span>
                    <select
                      value={excelSheet}
                      onChange={(e) => handleSheetChange(e.target.value)}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      {excelMeta.sheets.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.keyCol}</span>
                    <select
                      value={excelKeyCol}
                      onChange={(e) => setExcelKeyCol(e.target.value)}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      {activeColumns.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {dict.phase4.labelCol}
                    </span>
                    <select
                      value={excelLabelCol}
                      onChange={(e) => setExcelLabelCol(e.target.value)}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      {activeColumns.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
            </div>
          )}

          {/* SigLIP Mode */}
          {mode === "ai" && (
            <div className="flex flex-col gap-3">
              <ModelGatePill modelKey="siglip" />
              <div className="flex flex-col gap-1.5 text-[12px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.ext.aiLabels}</span>
                <div
                  className="flex flex-wrap gap-1.5 border p-2"
                  style={{
                    backgroundColor: "var(--bg-canvas)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  {labelChips.map((chip) => (
                    <span
                      key={chip}
                      className="inline-flex items-center gap-1 border px-2 py-0.5 text-[11.5px]"
                      style={{
                        backgroundColor: "var(--bg-elevated)",
                        borderColor: "var(--border-strong)",
                      }}
                    >
                      <span>{chip}</span>
                      <button
                        type="button"
                        disabled={!siglipReady}
                        onClick={() => removeChip(chip)}
                        className="opacity-70 hover:opacity-100 disabled:opacity-30"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                  <input
                    disabled={!siglipReady}
                    value={chipDraft}
                    onChange={(e) => setChipDraft(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addChip();
                      }
                    }}
                    placeholder={dict.phase4.addLabelPlaceholder}
                    className="min-w-[160px] flex-1 bg-transparent px-1 text-[12px] outline-none disabled:opacity-45"
                  />
                  <button
                    type="button"
                    disabled={!siglipReady || !chipDraft.trim()}
                    onClick={addChip}
                    className="inline-flex h-6 items-center gap-1 border px-2 text-[11px] font-medium disabled:opacity-40"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    <Plus className="h-3 w-3" />
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* RT-DETR Mode */}
          {mode === "rtdetr" && (
            <div className="flex flex-col gap-3">
              <ModelGatePill modelKey="rtdetr" />
            </div>
          )}

          {/* Min Confidence for AI / RT-DETR */}
          {(mode === "ai" || mode === "rtdetr") && (
            <label className="flex max-w-[360px] flex-col gap-1 text-[11.5px]">
              <div className="flex justify-between">
                <span style={{ color: "var(--text-secondary)" }}>
                  {dict.phase4.minConfidence}
                </span>
                <span className="font-mono-num">{minConfidence.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0}
                max={0.95}
                step={0.05}
                value={minConfidence}
                onChange={(e) => setMinConfidence(Number(e.target.value))}
                className="h-6 accent-[var(--accent)]"
              />
            </label>
          )}

          <div
            className="flex flex-wrap items-center gap-4 border-t pt-4 text-[12px]"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <label className="flex items-center gap-2">
              <span style={{ color: "var(--text-secondary)" }}>{dict.ext.fallbackLabel}:</span>
              <input
                value={fallback}
                onChange={(e) => setFallback(e.target.value)}
                className="font-mono-num h-7 w-36 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                style={{ borderColor: "var(--border-hairline)" }}
              />
            </label>
            <select
              value={operation}
              onChange={(e) => setOperation(e.target.value as "copy" | "move")}
              className="h-7 border bg-[var(--bg-canvas)] px-2 text-[12px]"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <option value="copy">{dict.ext.operationCopy}</option>
              <option value="move">{dict.ext.operationMove}</option>
            </select>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
                className="accent-[var(--accent)]"
              />
              <span>{dict.ext.dryRun}</span>
            </label>
          </div>

          {counts && Object.keys(counts).length > 0 && (
            <div
              className="flex flex-col gap-3 border p-4"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-hairline)",
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-display text-[13px] font-semibold">
                  {dict.ext.assignmentsTitle}
                </div>
                {assignments.length > 0 && (
                  <button
                    type="button"
                    onClick={handleExportCsv}
                    className="inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-strong)",
                    }}
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>{dict.phase4.exportCsv}</span>
                  </button>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {Object.entries(counts).map(([lbl, cnt]) => (
                  <span
                    key={lbl}
                    className="font-mono-num border px-2 py-1 text-[11.5px]"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-strong)",
                    }}
                  >
                    {lbl}: <strong>{cnt}</strong>
                  </span>
                ))}
              </div>

              {assignments.length > 0 && (
                <div
                  className="max-h-[280px] overflow-auto border"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <table className="w-full border-collapse text-left text-[11.5px]">
                    <thead
                      className="sticky top-0"
                      style={{ backgroundColor: "var(--bg-elevated)" }}
                    >
                      <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                        <th className="px-2.5 py-1.5 font-semibold">{dict.phase5.colFile}</th>
                        <th className="px-2.5 py-1.5 font-semibold">{dict.phase5.colLabel}</th>
                        <th className="px-2.5 py-1.5 font-semibold">{dict.phase5.colTarget}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {assignments.map((row, idx) => (
                        <tr
                          key={`${row.file}-${idx}`}
                          className="border-b"
                          style={{ borderColor: "var(--border-hairline)" }}
                        >
                          <td className="font-mono-num px-2.5 py-1">{row.file}</td>
                          <td className="px-2.5 py-1 font-medium">{row.label}</td>
                          <td
                            className="font-mono-num px-2.5 py-1 text-[10.5px]"
                            style={{ color: "var(--text-muted)" }}
                          >
                            {row.target}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <aside
        className="flex w-[280px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div className="flex-1 p-4 text-[12px]" style={{ color: "var(--text-secondary)" }}>
          {dict.guides.ai_classification.tips[0]}
        </div>
        <JobRunBar
          job={activeJob}
          disabled={!canRun}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
