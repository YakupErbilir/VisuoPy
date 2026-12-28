import React, { useEffect, useState } from "react";
import { Download, FolderInput, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { PresetBar } from "../components/common/PresetBar";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

interface DuplicateRow {
  file: string;
  file_path: string;
  original: string;
  original_path?: string;
  kind: string;
  similarity?: number;
  size_bytes: number;
  thumbnail_data_url?: string;
}

function downloadCsv(filename: string, headers: string[], rows: (string | number)[][]): void {
  const esc = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
  const csv = [headers.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const HashView: React.FC = () => {
  const { jobs, trackJob, pushNotification, fileMode } = useWorkbench();
  const { defaultInput } = useDefaultFolders();
  const { dict } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [usePhash, setUsePhash] = useState(true);
  const [phashThreshold, setPhashThreshold] = useState(6);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [removedPaths, setRemovedPaths] = useState<Set<string>>(new Set());
  const [destDir, setDestDir] = useState("");
  const [confirmDel, setConfirmDel] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
  }, [defaultInput]);

  const activeInput = fileMode === "single" ? singleFile : inputDir;
  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const rawDuplicates = Array.isArray(activeJob?.result?.duplicates)
    ? (activeJob.result.duplicates as DuplicateRow[])
    : [];
  const duplicates = rawDuplicates.filter((d) => !removedPaths.has(d.file_path || d.file));

  const getCurrentParams = () => ({
    use_phash: usePhash,
    phash_threshold: phashThreshold,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (typeof p.use_phash === "boolean") setUsePhash(p.use_phash);
    if (typeof p.phash_threshold === "number") setPhashThreshold(p.phash_threshold);
  };

  const handleScan = async () => {
    setErrMsg(null);
    setSelected(new Set());
    setRemovedPaths(new Set());
    setConfirmDel(false);
    try {
      const res = await api.runHash({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        use_phash: usePhash,
        phash_threshold: phashThreshold,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "hash", dict.batch.scanBtn);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const toggleAll = () => {
    if (selected.size === duplicates.length && duplicates.length > 0) {
      setSelected(new Set());
    } else {
      setSelected(new Set(duplicates.map((d) => d.file_path || d.file)));
    }
  };

  const handleAction = async (action: "move" | "delete") => {
    const paths = Array.from(selected);
    if (paths.length === 0) return;
    if (action === "delete" && !confirmDel) {
      setConfirmDel(true);
      return;
    }
    setErrMsg(null);
    setConfirmDel(false);
    try {
      const res = await api.hashAction({
        action,
        file_paths: paths,
        destination_dir: action === "move" ? destDir.trim() : "",
      });
      setRemovedPaths((prev) => {
        const next = new Set(prev);
        for (const p of paths) next.add(p);
        return next;
      });
      setSelected(new Set());
      pushNotification({
        level: res.errors.length > 0 ? "warn" : "success",
        title: dict.panels.hash,
        message: `${action.toUpperCase()}: ${res.acted}`,
        outputDir: action === "move" ? destDir.trim() : undefined,
      });
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const fmtSize = (bytes: number) =>
    bytes >= 1024 * 1024
      ? `${(bytes / (1024 * 1024)).toFixed(2)} MB`
      : `${(bytes / 1024).toFixed(1)} KB`;

  return (
    <div className="flex h-full min-h-0">
      <div className="min-w-0 flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex max-w-[940px] flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
            <div>
              <h2 className="font-display text-[19px] font-semibold">{dict.panels.hash}</h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.guides.hash.summary}
              </p>
            </div>
            <PresetBar
              toolKey="hash"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>

          <FolderPathField
            label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
            value={activeInput}
            onChange={fileMode === "single" ? setSingleFile : setInputDir}
            mode={fileMode === "single" ? "file" : "dir"}
            inspect
          />

          {/* pHash options */}
          <div
            className="flex flex-wrap items-center gap-4 border px-3 py-2.5 text-[12px]"
            style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
          >
            <label className="flex items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={usePhash}
                onChange={(e) => setUsePhash(e.target.checked)}
                className="accent-[var(--accent)]"
              />
              <span>{dict.phase4.usePhash}</span>
            </label>
            {usePhash && (
              <label className="flex items-center gap-2 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.phashThreshold}:</span>
                <input
                  type="range"
                  min={0}
                  max={24}
                  value={phashThreshold}
                  onChange={(e) => setPhashThreshold(Number(e.target.value))}
                  className="w-32 accent-[var(--accent)]"
                />
                <span className="font-mono-num w-6 font-medium">{phashThreshold}</span>
              </label>
            )}
          </div>

          {activeJob?.status === "completed" && activeJob.result && (
            <>
              <div className="grid grid-cols-3 gap-3 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="border p-3" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{dict.batch.scanned}</div>
                  <div className="font-mono-num mt-0.5 text-[22px] font-semibold">
                    {String(activeJob.result.scanned ?? 0)}
                  </div>
                </div>
                <div className="border p-3" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{dict.batch.uniqueFiles}</div>
                  <div className="font-mono-num mt-0.5 text-[22px] font-semibold" style={{ color: "var(--ready-emerald)" }}>
                    {String(activeJob.result.unique_count ?? 0)}
                  </div>
                </div>
                <div className="border p-3" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{dict.batch.duplicatesFound}</div>
                  <div
                    className="font-mono-num mt-0.5 text-[22px] font-semibold"
                    style={{
                      color: duplicates.length > 0 ? "var(--gate-amber)" : "var(--text-primary)",
                    }}
                  >
                    {duplicates.length}
                  </div>
                </div>
              </div>

              {duplicates.length === 0 ? (
                <div
                  className="border p-4 text-[12.5px]"
                  style={{
                    backgroundColor: "var(--ready-emerald-soft)",
                    borderColor: "var(--ready-emerald)",
                    color: "var(--ready-emerald)",
                  }}
                >
                  {dict.batch.noDuplicates}
                </div>
              ) : (
                <div className="flex flex-col gap-3">
                  {/* Action toolbar */}
                  <div
                    className="flex flex-wrap items-end justify-between gap-3 border p-3"
                    style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
                  >
                    <div className="min-w-[220px] flex-1">
                      <FolderPathField
                        label={dict.phase4.destFolder}
                        value={destDir}
                        onChange={setDestDir}
                      />
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={toggleAll}
                        className="h-8 border px-2.5 text-[11.5px]"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                      >
                        {dict.phase4.selectAll} ({selected.size}/{duplicates.length})
                      </button>
                      <button
                        type="button"
                        disabled={selected.size === 0 || !destDir.trim()}
                        onClick={() => void handleAction("move")}
                        className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--accent)" }}
                      >
                        <FolderInput className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                        <span>{dict.phase4.moveSelected}</span>
                      </button>
                      <button
                        type="button"
                        disabled={selected.size === 0}
                        onClick={() => void handleAction("delete")}
                        className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
                        style={{
                          backgroundColor: confirmDel ? "var(--danger-crimson)" : "var(--danger-crimson-soft)",
                          borderColor: "var(--danger-crimson)",
                          color: confirmDel ? "#FFFFFF" : "var(--danger-crimson)",
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>{confirmDel ? dict.phase4.confirmDelete : dict.phase4.deleteSelected}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          downloadCsv(
                            "hash_duplicates.csv",
                            ["File", "Original", "Kind", "Similarity_%", "Size_Bytes"],
                            duplicates.map((d) => [d.file, d.original, d.kind, d.similarity ?? 100, d.size_bytes])
                          )
                        }
                        className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11.5px]"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                      >
                        <Download className="h-3.5 w-3.5" />
                        <span>{dict.phase4.exportCsv}</span>
                      </button>
                    </div>
                  </div>

                  <div className="overflow-x-auto border" style={{ borderColor: "var(--border-hairline)" }}>
                    <table className="w-full text-left text-[12px]">
                      <thead style={{ backgroundColor: "var(--bg-surface)" }}>
                        <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                          <th className="w-9 px-3 py-2" />
                          <th className="w-14 px-2 py-2" />
                          <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>
                            {dict.batch.duplicateFile}
                          </th>
                          <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>
                            {dict.batch.originalFile}
                          </th>
                          <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>
                            {dict.batch.hashKind}
                          </th>
                          <th className="px-3 py-2 text-right font-medium" style={{ color: "var(--text-muted)" }}>
                            {dict.phase4.similarity}
                          </th>
                          <th className="px-3 py-2 text-right font-medium" style={{ color: "var(--text-muted)" }}>
                            {dict.batch.fileSize}
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {duplicates.map((row) => {
                          const key = row.file_path || row.file;
                          const checked = selected.has(key);
                          return (
                            <tr
                              key={key}
                              className="border-b last:border-b-0"
                              style={{ borderColor: "var(--border-hairline)" }}
                            >
                              <td className="px-3 py-1.5">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() => {
                                    setConfirmDel(false);
                                    setSelected((prev) => {
                                      const next = new Set(prev);
                                      if (next.has(key)) next.delete(key);
                                      else next.add(key);
                                      return next;
                                    });
                                  }}
                                  className="accent-[var(--accent)]"
                                />
                              </td>
                              <td className="px-2 py-1">
                                {row.thumbnail_data_url ? (
                                  <img
                                    src={row.thumbnail_data_url}
                                    alt={row.file}
                                    className="h-9 w-9 border object-cover"
                                    style={{ borderColor: "var(--border-hairline)" }}
                                  />
                                ) : (
                                  <div className="h-9 w-9 border" style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-canvas)" }} />
                                )}
                              </td>
                              <td className="font-mono-num px-3 py-1.5 font-medium">{row.file}</td>
                              <td className="font-mono-num px-3 py-1.5" style={{ color: "var(--text-secondary)" }}>
                                {row.original}
                              </td>
                              <td className="font-mono-num px-3 py-1.5 uppercase text-[10.5px]" style={{ color: row.kind === "phash" ? "var(--accent)" : "var(--text-muted)" }}>
                                {row.kind}
                              </td>
                              <td className="font-mono-num px-3 py-1.5 text-right">
                                {row.similarity ?? 100}%
                              </td>
                              <td className="font-mono-num px-3 py-1.5 text-right" style={{ color: "var(--text-secondary)" }}>
                                {fmtSize(row.size_bytes)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <aside
        className="flex w-[280px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div className="flex-1 p-4 text-[12px]" style={{ color: "var(--text-secondary)" }}>
          {dict.guides.hash.tips[0]}
        </div>
        <JobRunBar
          job={activeJob}
          label={dict.batch.scanBtn}
          disabled={!inputDir.trim()}
          onRun={() => void handleScan()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
