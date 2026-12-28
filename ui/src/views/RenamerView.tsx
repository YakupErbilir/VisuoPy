import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, ListFilter, Plus, RotateCcw, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { ExcelInspectResponse, RenamerRule } from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { PresetBar } from "../components/common/PresetBar";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

const ALL_EXTS = [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"] as const;

function downloadCsv(filename: string, headers: string[], rows: string[][]): void {
  const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const csv = [headers.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const RenamerView: React.FC = () => {
  const { jobs, trackJob, sidecarOnline, fileMode, pushNotification } = useWorkbench();
  const { defaultInput } = useDefaultFolders();
  const { dict } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [mode, setMode] = useState<"rules" | "excel">("rules");
  const [separator, setSeparator] = useState("_");
  const [enabledExts, setEnabledExts] = useState<string[]>([...ALL_EXTS]);
  const [rules, setRules] = useState<RenamerRule[]>([
    { tip: "text", val: "stim" },
    { tip: "number", val: "1" },
  ]);

  // Excel mode state
  const [excelPath, setExcelPath] = useState("");
  const [excelMeta, setExcelMeta] = useState<ExcelInspectResponse | null>(null);
  const [excelSheet, setExcelSheet] = useState("");
  const [oldCol, setOldCol] = useState("old_name");
  const [newCol, setNewCol] = useState("new_name");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
  }, [defaultInput]);

  const getCurrentParams = () => ({
    mode,
    separator,
    exts: enabledExts,
    rules,
    excel_path: excelPath,
    excel_sheet_name: excelSheet,
    excel_old_col: oldCol,
    excel_new_col: newCol,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (p.mode === "rules" || p.mode === "excel") setMode(p.mode);
    if (typeof p.separator === "string") setSeparator(p.separator);
    if (typeof p.sep === "string") setSeparator(p.sep);
    if (Array.isArray(p.exts) && p.exts.length > 0) setEnabledExts(p.exts.map(String));
    if (Array.isArray(p.rules) && p.rules.length > 0) setRules(p.rules as RenamerRule[]);
    if (typeof p.excel_path === "string") setExcelPath(p.excel_path);
    if (typeof p.excel_sheet_name === "string") setExcelSheet(p.excel_sheet_name);
    if (typeof p.excel_old_col === "string") setOldCol(p.excel_old_col);
    if (typeof p.excel_new_col === "string") setNewCol(p.excel_new_col);
  };

  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [undoBusy, setUndoBusy] = useState(false);

  const activeInput = fileMode === "single" ? singleFile : inputDir;
  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const previewRows = Array.isArray(activeJob?.result?.preview)
    ? (activeJob.result.preview as { old: string; new: string }[])
    : [];
  const appliedPairs = Array.isArray(activeJob?.result?.applied_pairs)
    ? (activeJob.result.applied_pairs as { old_path: string; new_path: string }[])
    : [];

  useEffect(() => {
    if (mode !== "excel" || !excelPath.trim() || !sidecarOnline) {
      setExcelMeta(null);
      return;
    }
    let active = true;
    const t = window.setTimeout(() => {
      api
        .inspectExcel(excelPath.trim())
        .then((res) => {
          if (!active) return;
          setExcelMeta(res);
          const firstSheet = res.sheets[0] ?? "";
          setExcelSheet((curr) => (curr && res.sheets.includes(curr) ? curr : firstSheet));
          const cols = res.columns[firstSheet] ?? [];
          if (cols.length >= 2) {
            setOldCol((curr) => (cols.includes(curr) ? curr : cols[0] ?? "old_name"));
            setNewCol((curr) => (cols.includes(curr) ? curr : cols[1] ?? "new_name"));
          }
        })
        .catch(() => {
          if (active) setExcelMeta(null);
        });
    }, 300);
    return () => {
      active = false;
      window.clearTimeout(t);
    };
  }, [mode, excelPath, sidecarOnline]);

  const runMode = async (dryRun: boolean) => {
    setErrMsg(null);
    try {
      const res = await api.runRenamer({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        mode,
        rules,
        separator,
        exts: enabledExts,
        excel_path: mode === "excel" ? excelPath.trim() : "",
        excel_sheet_name: mode === "excel" ? excelSheet : "",
        excel_old_col: mode === "excel" ? oldCol : "old_name",
        excel_new_col: mode === "excel" ? newCol : "new_name",
        dry_run: dryRun,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "renamer", dryRun ? dict.batch.previewBtn : dict.batch.applyBtn);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleGenerateTemplate = async () => {
    if (!inputDir.trim()) return;
    setErrMsg(null);
    try {
      const res = await api.createRenamerTemplate({ input_dir: inputDir.trim() });
      setExcelPath(res.path);
      pushNotification({
        level: "success",
        title: dict.phase4.templateCreated,
        message: `${res.path} (${res.rows})`,
        outputDir: inputDir.trim(),
      });
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleUndo = async () => {
    if (appliedPairs.length === 0) return;
    setUndoBusy(true);
    setErrMsg(null);
    try {
      const res = await api.undoRenamer(appliedPairs);
      pushNotification({
        level: res.errors.length > 0 ? "warn" : "success",
        title: dict.phase4.undoLast,
        message: `Restored ${res.restored}`,
      });
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setUndoBusy(false);
    }
  };

  const sheetCols = excelMeta?.columns[excelSheet] ?? [];

  return (
    <div className="flex h-full min-h-0">
      <div className="min-w-0 flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex max-w-[860px] flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
            <div>
              <h2 className="font-display text-[19px] font-semibold">{dict.panels.renamer}</h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.guides.renamer.summary}
              </p>
            </div>
            <PresetBar
              toolKey="renamer"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-[1fr_140px]">
            <FolderPathField
              label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
              value={activeInput}
              onChange={fileMode === "single" ? setSingleFile : setInputDir}
              mode={fileMode === "single" ? "file" : "dir"}
              inspect
            />
            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.batch.separator}</span>
              <input
                value={separator}
                onChange={(e) => setSeparator(e.target.value)}
                disabled={mode !== "rules"}
                className="font-mono-num h-8 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none disabled:opacity-45"
                style={{ borderColor: "var(--border-hairline)" }}
              />
            </label>
          </div>

          {/* Extension Filter Pills */}
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span style={{ color: "var(--text-muted)" }}>{dict.phase4.extensions}:</span>
            {ALL_EXTS.map((ext) => {
              const on = enabledExts.includes(ext);
              return (
                <button
                  key={ext}
                  type="button"
                  onClick={() =>
                    setEnabledExts((prev) =>
                      prev.includes(ext)
                        ? prev.length > 1
                          ? prev.filter((x) => x !== ext)
                          : prev
                        : [...prev, ext]
                    )
                  }
                  className="font-mono-num border px-2 py-0.5"
                  style={{
                    backgroundColor: on ? "var(--bg-elevated)" : "transparent",
                    borderColor: on ? "var(--accent)" : "var(--border-hairline)",
                    color: on ? "var(--text-primary)" : "var(--text-muted)",
                  }}
                >
                  {ext}
                </button>
              );
            })}
          </div>

          {/* Mode tabs */}
          <KineticTabs<"rules" | "excel">
            layoutId="renamer-mode-tabs"
            value={mode}
            onChange={setMode}
            items={[
              { id: "rules", label: dict.phase4.modeRules, icon: ListFilter, color: "var(--group-analysis)" },
              { id: "excel", label: dict.phase4.modeExcel, icon: FileSpreadsheet, color: "var(--group-system)" },
            ]}
          />

          {mode === "rules" ? (
            <div className="flex flex-col gap-2 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-semibold">{dict.batch.addRule}</span>
                <button
                  type="button"
                  onClick={() => setRules((prev) => [...prev, { tip: "text", val: "" }])}
                  className="inline-flex h-7 items-center gap-1 border px-2.5 text-[11.5px]"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-strong)",
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  {dict.batch.addRule}
                </button>
              </div>

              {rules.map((rule, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <select
                    value={rule.tip}
                    onChange={(e) =>
                      setRules((prev) =>
                        prev.map((r, i) =>
                          i === idx ? { ...r, tip: e.target.value as RenamerRule["tip"] } : r
                        )
                      )
                    }
                    className="h-8 w-40 border bg-[var(--bg-surface)] px-2 text-[12px]"
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    <option value="text">{dict.batch.ruleText}</option>
                    <option value="number">{dict.batch.ruleNumber}</option>
                    <option value="letter">{dict.batch.ruleLetter}</option>
                    <option value="regex">{dict.batch.ruleRegex}</option>
                  </select>
                  <input
                    value={rule.val}
                    onChange={(e) =>
                      setRules((prev) =>
                        prev.map((r, i) => (i === idx ? { ...r, val: e.target.value } : r))
                      )
                    }
                    className="font-mono-num h-8 flex-1 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none"
                    style={{ borderColor: "var(--border-hairline)" }}
                  />
                  <button
                    type="button"
                    disabled={rules.length <= 1}
                    onClick={() => setRules((prev) => prev.filter((_, i) => i !== idx))}
                    className="h-8 border px-2 disabled:opacity-35"
                    style={{
                      borderColor: "var(--border-hairline)",
                      color: "var(--danger-crimson)",
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex flex-col gap-3 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-[240px] flex-1">
                  <FolderPathField
                    label={dict.ext.excelPath}
                    value={excelPath}
                    onChange={setExcelPath}
                    mode="file"
                    placeholder="C:/stimuli/renamer_template.xlsx"
                  />
                </div>
                <button
                  type="button"
                  disabled={!inputDir.trim() || !sidecarOnline}
                  onClick={() => void handleGenerateTemplate()}
                  className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-strong)",
                  }}
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" style={{ color: "var(--ready-emerald)" }} />
                  <span>{dict.phase4.generateTemplate}</span>
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-3 text-[11.5px]">
                <label className="flex flex-col gap-1">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase4.excelSheet}</span>
                  {excelMeta ? (
                    <select value={excelSheet} onChange={(e) => setExcelSheet(e.target.value)} className="h-8 border bg-[var(--bg-canvas)] px-2" style={{ borderColor: "var(--border-hairline)" }}>
                      {excelMeta.sheets.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                  ) : (
                    <input value={excelSheet} onChange={(e) => setExcelSheet(e.target.value)} className="h-8 border bg-[var(--bg-canvas)] px-2 outline-none" style={{ borderColor: "var(--border-hairline)" }} />
                  )}
                </label>
                <label className="flex flex-col gap-1">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase4.oldCol}</span>
                  {sheetCols.length > 0 ? (
                    <select value={oldCol} onChange={(e) => setOldCol(e.target.value)} className="h-8 border bg-[var(--bg-canvas)] px-2" style={{ borderColor: "var(--border-hairline)" }}>
                      {sheetCols.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  ) : (
                    <input value={oldCol} onChange={(e) => setOldCol(e.target.value)} className="font-mono-num h-8 border bg-[var(--bg-canvas)] px-2 outline-none" style={{ borderColor: "var(--border-hairline)" }} />
                  )}
                </label>
                <label className="flex flex-col gap-1">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase4.newCol}</span>
                  {sheetCols.length > 0 ? (
                    <select value={newCol} onChange={(e) => setNewCol(e.target.value)} className="h-8 border bg-[var(--bg-canvas)] px-2" style={{ borderColor: "var(--border-hairline)" }}>
                      {sheetCols.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  ) : (
                    <input value={newCol} onChange={(e) => setNewCol(e.target.value)} className="font-mono-num h-8 border bg-[var(--bg-canvas)] px-2 outline-none" style={{ borderColor: "var(--border-hairline)" }} />
                  )}
                </label>
              </div>
            </div>
          )}

          {/* Preview table */}
          {previewRows.length > 0 && (
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() =>
                    downloadCsv(
                      "renamer_report.csv",
                      ["Old Name", "New Name"],
                      previewRows.map((r) => [r.old, r.new])
                    )
                  }
                  className="inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11.5px]"
                  style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>{dict.phase4.exportCsv}</span>
                </button>
              </div>
              <div className="border" style={{ borderColor: "var(--border-hairline)" }}>
                <table className="w-full text-left text-[12px]">
                  <thead style={{ backgroundColor: "var(--bg-surface)" }}>
                    <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                      <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>
                        {dict.batch.oldName}
                      </th>
                      <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>
                        {dict.batch.newName}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {previewRows.slice(0, 60).map((row, i) => (
                      <tr
                        key={i}
                        className="border-b last:border-b-0"
                        style={{ borderColor: "var(--border-hairline)" }}
                      >
                        <td className="font-mono-num px-3 py-1.5" style={{ color: "var(--text-secondary)" }}>
                          {row.old}
                        </td>
                        <td className="font-mono-num px-3 py-1.5 font-medium" style={{ color: "var(--text-primary)" }}>
                          {row.new}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      <aside
        className="flex w-[280px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div className="flex flex-1 flex-col gap-2.5 p-4">
          <button
            type="button"
            disabled={!activeInput.trim() || !sidecarOnline || (mode === "excel" && !excelPath.trim())}
            onClick={() => void runMode(true)}
            className="h-9 w-full border text-[12px] font-medium disabled:opacity-45"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
            }}
          >
            {dict.batch.previewBtn}
          </button>

          {appliedPairs.length > 0 && (
            <button
              type="button"
              disabled={undoBusy}
              onClick={() => void handleUndo()}
              className="inline-flex h-9 w-full items-center justify-center gap-1.5 border text-[12px] font-medium disabled:opacity-45"
              style={{
                borderColor: "var(--gate-amber)",
                color: "var(--gate-amber)",
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>{dict.phase4.undoLast} ({appliedPairs.length})</span>
            </button>
          )}
        </div>

        <JobRunBar
          job={activeJob}
          label={dict.batch.applyBtn}
          disabled={!activeInput.trim() || (mode === "excel" && !excelPath.trim())}
          onRun={() => void runMode(false)}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
