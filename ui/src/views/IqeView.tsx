import React, { useEffect, useState } from "react";
import { Eye, Info, Lock } from "lucide-react";
import { api } from "../api/client";
import type { IqePreviewResponse } from "../api/types";
import { BeforeAfterCanvas } from "../components/common/BeforeAfterCanvas";
import { FolderPathField } from "../components/common/FolderPathField";
import { InfoPopover } from "../components/common/InfoPopover";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { PresetBar } from "../components/common/PresetBar";
import { ModelGatePill } from "../components/models/ModelGatePill";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { pickLocalized, useI18n } from "../i18n";

const IQE_ITEMS = [
  { key: "pft_sr", task: "sr" },
  { key: "restormer", task: "restore" },
  { key: "scunet", task: "denoise" },
  { key: "swinir", task: "restore" },
] as const;

type TaskFilter = "all" | "sr" | "denoise" | "deblur";

export const IqeView: React.FC = () => {
  const { modelsByKey, jobs, trackJob, sidecarOnline, fileMode } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict, lang } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);
  const [sampleImage, setSampleImage] = useState("");
  const [taskFilter, setTaskFilter] = useState<TaskFilter>("all");
  const [modelKey, setModelKey] = useState("restormer");
  const [restormerTask, setRestormerTask] = useState<"denoise" | "deblur">("denoise");
  const [tileSize, setTileSize] = useState(512);
  const [overlap, setOverlap] = useState(32);
  const [preclean, setPreclean] = useState(0.0);
  const [upscaleFactor, setUpscaleFactor] = useState(2);
  const [denoiseStrength, setDenoiseStrength] = useState(0.35);
  const [deblurStrength, setDeblurStrength] = useState(0.4);
  const [device, setDevice] = useState<"auto" | "cuda" | "cpu">("auto");
  const [operation, setOperation] = useState<"copy" | "move">("copy");
  const [dryRun, setDryRun] = useState(false);

  const [preview, setPreview] = useState<IqePreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const activeInput = fileMode === "single" ? singleFile : inputDir;
  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const selectedReady = Boolean(modelsByKey[modelKey]?.installed);

  const visibleItems = IQE_ITEMS.filter((it) => {
    if (taskFilter === "all") return true;
    if (taskFilter === "sr") return it.task === "sr" || it.task === "restore";
    if (taskFilter === "denoise") return it.task === "denoise" || it.task === "restore";
    return it.task === "restore";
  });

  const getCurrentParams = () => ({
    model_key: modelKey,
    restormer_task: restormerTask,
    tile_size: tileSize,
    overlap,
    preclean_strength: preclean,
    upscale_factor: upscaleFactor,
    denoise_strength: denoiseStrength,
    deblur_strength: deblurStrength,
    device,
    operation,
    dry_run: dryRun,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (typeof p.model_key === "string") setModelKey(p.model_key);
    if (p.restormer_task === "denoise" || p.restormer_task === "deblur")
      setRestormerTask(p.restormer_task);
    if (typeof p.tile_size === "number") setTileSize(p.tile_size);
    if (typeof p.overlap === "number") setOverlap(p.overlap);
    if (typeof p.preclean_strength === "number") setPreclean(p.preclean_strength);
    if (typeof p.upscale_factor === "number") setUpscaleFactor(p.upscale_factor);
    if (typeof p.denoise_strength === "number") setDenoiseStrength(p.denoise_strength);
    if (typeof p.deblur_strength === "number") setDeblurStrength(p.deblur_strength);
    if (p.device === "auto" || p.device === "cuda" || p.device === "cpu") setDevice(p.device);
    if (p.operation === "copy" || p.operation === "move") setOperation(p.operation);
    if (typeof p.dry_run === "boolean") setDryRun(p.dry_run);
  };

  const handlePreview = async () => {
    setErrMsg(null);
    setPreviewing(true);
    try {
      const res = await api.previewIqe({
        image_path:
          fileMode === "single"
            ? singleFile.trim() || undefined
            : sampleImage.trim() || undefined,
        input_dir: fileMode === "batch" ? inputDir.trim() || undefined : undefined,
        ...getCurrentParams(),
      });
      setPreview(res);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setPreviewing(false);
    }
  };

  const handleRun = async () => {
    setErrMsg(null);
    try {
      const res = await api.runIqe({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        ...getCurrentParams(),
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "iqe", `IQE (${modelKey})`);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const canPreview =
    sidecarOnline &&
    !previewing &&
    selectedReady &&
    (fileMode === "single"
      ? Boolean(singleFile.trim())
      : Boolean(sampleImage.trim() || inputDir.trim()));

  const fieldCls =
    "font-mono-num h-7 w-full border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none";

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Left / Center Fixed Stage */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div
          className="flex shrink-0 flex-col gap-2.5 border-b px-4 py-2.5"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-hairline)",
          }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-[16px] font-semibold">{dict.iqe.title}</h2>
            <PresetBar
              toolKey="image_quality_enhancer"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>

          <div className="grid grid-cols-1 items-end gap-2 md:grid-cols-[1fr_1fr_auto]">
            <FolderPathField
              label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
              value={activeInput}
              onChange={fileMode === "single" ? setSingleFile : setInputDir}
              mode={fileMode === "single" ? "file" : "dir"}
              inspect
            />
            <FolderPathField
              label={dict.batch.outputFolder}
              value={outputDir}
              onChange={setOutputDir}
            />
            <button
              type="button"
              disabled={!canPreview}
              onClick={() => void handlePreview()}
              className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
              style={{
                backgroundColor: "var(--bg-elevated)",
                borderColor: "var(--accent)",
                color: "var(--text-primary)",
              }}
            >
              <Eye className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
              <span>{previewing ? dict.preview.rendering : dict.preview.renderBtn}</span>
            </button>
          </div>
        </div>

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-3">
          <BeforeAfterCanvas
            fillHeight
            beforeUrl={preview?.before_data_url ?? null}
            afterUrl={preview?.after_data_url ?? null}
            sourceFile={preview?.source_file}
            batchJob={activeJob}
            dimensionsLabel={
              preview
                ? `${preview.before_width}×${preview.before_height} → ${preview.after_width}×${preview.after_height}`
                : undefined
            }
            telemetry={
              preview?.runtime ? (
                <span style={{ color: "var(--text-secondary)" }}>
                  {dict.phase3.runtimeBadge}:{" "}
                  <strong style={{ color: "var(--text-primary)" }}>
                    {preview.runtime.backend} ({preview.runtime.device})
                  </strong>
                </span>
              ) : undefined
            }
          />
        </div>
      </div>

      {/* Right Fixed Glass Inspector */}
      <aside
        className="glass-shell flex w-[368px] shrink-0 flex-col overflow-hidden border-l"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        {/* Task Filter Tabs */}
        <div
          className="shrink-0 border-b p-1.5"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <KineticTabs<TaskFilter>
            layoutId="iqe-task-tabs"
            size="sm"
            fullWidth
            value={taskFilter}
            onChange={setTaskFilter}
            items={[
              { id: "all", label: dict.phase3.taskAll },
              { id: "sr", label: dict.iqe.tasks.sr },
              { id: "denoise", label: dict.iqe.tasks.denoise },
              { id: "deblur", label: dict.iqe.tasks.deblur },
            ]}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-4 text-[12px] flex flex-col gap-4">
          {/* Model List */}
          <div className="flex flex-col border-t" style={{ borderColor: "var(--border-hairline)" }}>
            {visibleItems.map(({ key, task }) => {
              const m = modelsByKey[key];
              if (!m) return null;
              const isSelected = modelKey === key && m.installed;
              const sharedNote = pickLocalized(lang, {
                tr: m.shared_repo_note_tr,
                en: m.shared_repo_note_en,
              });
              return (
                <div
                  key={key}
                  className="flex flex-col gap-1.5 border-b py-2.5 px-1.5"
                  style={{
                    borderColor: "var(--border-hairline)",
                    backgroundColor: isSelected ? "var(--bg-elevated)" : "transparent",
                  }}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="radio"
                      name="iqe-model"
                      checked={isSelected}
                      disabled={!m.installed}
                      onChange={() => setModelKey(key)}
                      className="accent-[var(--accent)]"
                    />
                    {!m.installed && <Lock className="h-3.5 w-3.5" style={{ color: "var(--gate-amber)" }} />}
                    <span className="text-[12.5px] font-semibold">{m.display_name}</span>
                    <span className="border px-1 py-0 text-[9.5px]" style={{ borderColor: "var(--border-strong)", color: "var(--text-secondary)" }}>
                      {dict.iqe.tasks[task]}
                    </span>
                    <InfoPopover
                      title={m.display_name}
                      description={pickLocalized(lang, {
                        tr: m.purpose_tr,
                        en: m.purpose_en,
                      })}
                      unit={m.model_id}
                      unitLabel={dict.modelManager.hfRepoId}
                    />
                  </div>
                  {sharedNote && (
                    <div className="inline-flex items-center gap-1 pl-5 text-[10.5px]" style={{ color: "var(--accent)" }}>
                      <Info className="h-3 w-3 shrink-0" />
                      <span>{sharedNote}</span>
                    </div>
                  )}
                  <div className="pl-5">
                    <ModelGatePill modelKey={key} compact />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Restoration Parameters */}
          <div className="flex flex-col gap-3 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
            {modelKey === "restormer" && (
              <div className="flex flex-col gap-1.5 text-[11px]">
                <span style={{ color: "var(--text-muted)" }}>{dict.phase3.restormerTaskLabel}</span>
                <KineticTabs<"denoise" | "deblur">
                  layoutId="restormer-task-tabs"
                  size="sm"
                  fullWidth
                  value={restormerTask}
                  onChange={setRestormerTask}
                  items={[
                    { id: "denoise", label: dict.phase3.restormerDenoise },
                    { id: "deblur", label: dict.phase3.restormerDeblur },
                  ]}
                />
              </div>
            )}
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-muted)" }}>{dict.phase3.upscaleFactor}</span>
                <select value={upscaleFactor} onChange={(e) => setUpscaleFactor(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                  <option value={1}>1×</option>
                  <option value={2}>2×</option>
                  <option value={3}>3×</option>
                  <option value={4}>4×</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-muted)" }}>{dict.phase3.deviceLabel}</span>
                <select value={device} onChange={(e) => setDevice(e.target.value as "auto" | "cuda" | "cpu")} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                  <option value="auto">Auto</option>
                  <option value="cuda">CUDA GPU</option>
                  <option value="cpu">CPU</option>
                </select>
              </label>
            </div>

            <label className="flex flex-col gap-1 text-[11px]">
              <span style={{ color: "var(--text-muted)" }}>
                {dict.phase3.denoiseStrength}: <strong className="font-mono-num">{denoiseStrength.toFixed(2)}</strong>
              </span>
              <input type="range" min={0} max={1} step={0.05} value={denoiseStrength} onChange={(e) => setDenoiseStrength(Number(e.target.value))} className="accent-[var(--accent)]" />
            </label>

            <label className="flex flex-col gap-1 text-[11px]">
              <span style={{ color: "var(--text-muted)" }}>
                {dict.phase3.deblurStrength}: <strong className="font-mono-num">{deblurStrength.toFixed(2)}</strong>
              </span>
              <input type="range" min={0} max={1} step={0.05} value={deblurStrength} onChange={(e) => setDeblurStrength(Number(e.target.value))} className="accent-[var(--accent)]" />
            </label>

            <div className="grid grid-cols-3 gap-2 text-[11px]">
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-muted)" }}>{dict.ext.tileSize}</span>
                <input type="number" step={64} min={0} value={tileSize} onChange={(e) => setTileSize(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-muted)" }}>{dict.ext.overlap}</span>
                <input type="number" min={0} value={overlap} onChange={(e) => setOverlap(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-muted)" }}>{dict.ext.preclean}</span>
                <input type="number" step={0.1} min={0} max={1} value={preclean} onChange={(e) => setPreclean(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px]">
              <select value={operation} onChange={(e) => setOperation(e.target.value as "copy" | "move")} className="h-7 border bg-[var(--bg-canvas)] px-2" style={{ borderColor: "var(--border-hairline)" }}>
                <option value="copy">{dict.ext.operationCopy}</option>
                <option value="move">{dict.ext.operationMove}</option>
              </select>
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} className="accent-[var(--accent)]" />
                <span>{dict.ext.dryRun}</span>
              </label>
            </div>

            {fileMode === "batch" && (
              <FolderPathField
                label={dict.preview.sampleImage}
                value={sampleImage}
                onChange={setSampleImage}
                mode="file"
              />
            )}
          </div>

          {activeJob?.status === "completed" && activeJob.result && (
            <div className="border p-2.5 text-[11.5px]" style={{ backgroundColor: "var(--ready-emerald-soft)", borderColor: "var(--ready-emerald)", color: "var(--ready-emerald)" }}>
              {dict.batch.processedLabel}:{" "}
              <span className="font-mono-num font-semibold">{String(activeJob.result.processed ?? 0)}</span>
            </div>
          )}
        </div>

        <JobRunBar
          job={activeJob}
          disabled={!activeInput.trim() || !outputDir.trim() || !selectedReady}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
