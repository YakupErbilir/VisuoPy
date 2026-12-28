import React, { useEffect, useMemo, useState } from "react";
import * as Switch from "@radix-ui/react-switch";
import { Cpu, Lock, Search, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { FolderPathField } from "../components/common/FolderPathField";
import { InfoPopover } from "../components/common/InfoPopover";
import { JobRunBar } from "../components/common/JobRunBar";
import { PresetBar } from "../components/common/PresetBar";
import { ModelGatePill } from "../components/models/ModelGatePill";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

interface MetricDef {
  key: string;
  helpKey?:
    | "luminance"
    | "rmsContrast"
    | "sfSlope"
    | "blurMetric"
    | "saliency"
    | "colorHarmony"
    | "fftSpectrum";
}

const METRIC_GROUPS: {
  id: "groupOptical" | "groupFreq" | "groupColor" | "groupAttention";
  items: MetricDef[];
}[] = [
  {
    id: "groupOptical",
    items: [
      { key: "mean_luminance", helpKey: "luminance" },
      { key: "rms_contrast", helpKey: "rmsContrast" },
      { key: "brightness_uniformity" },
      { key: "laplacian_var", helpKey: "blurMetric" },
      { key: "quality_score" },
      { key: "noise_estimate" },
      { key: "psnr" },
    ],
  },
  {
    id: "groupFreq",
    items: [
      { key: "sf_slope", helpKey: "sfSlope" },
      { key: "fft_spectrum", helpKey: "fftSpectrum" },
      { key: "entropy" },
      { key: "edge_density" },
      { key: "symmetry" },
      { key: "texture_analysis" },
      { key: "gradient_magnitude" },
    ],
  },
  {
    id: "groupColor",
    items: [
      { key: "color_means" },
      { key: "hue_sat", helpKey: "colorHarmony" },
      { key: "color_variance" },
      { key: "dominant_colors" },
      { key: "color_harmony" },
      { key: "chroma_dist" },
    ],
  },
  {
    id: "groupAttention",
    items: [
      { key: "saliency", helpKey: "saliency" },
      { key: "aspect_ratio" },
      { key: "exif" },
      { key: "face_count" },
    ],
  },
];

const ALL_DET_KEYS = METRIC_GROUPS.flatMap((g) => g.items.map((i) => i.key));

const AI_FEATURE_MAP = [
  { id: "scene_siglip", modelKey: "siglip" },
  { id: "object_detection", modelKey: "rtdetr" },
  { id: "emotion_emotic", modelKey: "emotic" },
  { id: "emotion_perceptclip", modelKey: "perceptclip" },
  { id: "caption_blip", modelKey: "blip" },
] as const;

const LabSwitch: React.FC<{
  checked: boolean;
  disabled?: boolean;
  onCheckedChange: (val: boolean) => void;
  label: string;
}> = ({ checked, disabled, onCheckedChange, label }) => (
  <Switch.Root
    checked={checked && !disabled}
    disabled={disabled}
    onCheckedChange={onCheckedChange}
    aria-label={label}
    className="ui-radius-pill relative inline-flex h-5 w-9 shrink-0 items-center border transition-all disabled:cursor-not-allowed disabled:opacity-40"
    style={{
      background: checked && !disabled ? "var(--accent-gradient)" : "var(--bg-canvas)",
      borderColor: checked && !disabled ? "var(--accent)" : "var(--border-strong)",
      boxShadow:
        checked && !disabled
          ? "0 0 10px -2px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 110%), transparent)"
          : undefined,
    }}
  >
    <Switch.Thumb
      className="block h-3.5 w-3.5 transition-transform"
      style={{
        backgroundColor: checked && !disabled ? "#FFFFFF" : "var(--text-muted)",
        transform: checked && !disabled ? "translateX(17px)" : "translateX(2px)",
      }}
    />
  </Switch.Root>
);

export const AnalyzerView: React.FC = () => {
  const { modelsByKey, jobs, trackJob, fileMode } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict, fmt } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);
  const [exportFormat, setExportFormat] = useState<"csv" | "xlsx" | "both">("both");
  const activeInput = fileMode === "single" ? singleFile : inputDir;

  // Preprocessing & AI tuning
  const [applyExif, setApplyExif] = useState(true);
  const [maxEdge, setMaxEdge] = useState(0);
  const [imagePpd, setImagePpd] = useState(30);
  const [siglipPrompts, setSiglipPrompts] = useState("");
  const [detThreshold, setDetThreshold] = useState(0.35);
  const [metricSearch, setMetricSearch] = useState("");

  const [detEnabled, setDetEnabled] = useState<Record<string, boolean>>({
    mean_luminance: true,
    rms_contrast: true,
    sf_slope: true,
    laplacian_var: true,
  });

  const [aiEnabled, setAiEnabled] = useState<Record<string, boolean>>({});
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const selectedDetKeys = ALL_DET_KEYS.filter((k) => detEnabled[k]);
  const selectedAiKeys = AI_FEATURE_MAP.filter(
    (f) => modelsByKey[f.modelKey]?.installed && aiEnabled[f.id]
  ).map((f) => f.id);
  const allSelectedMetrics = [...selectedDetKeys, ...selectedAiKeys];
  const totalSelected = allSelectedMetrics.length;

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const previewRows = Array.isArray(activeJob?.result?.preview_rows)
    ? (activeJob.result.preview_rows as Record<string, unknown>[])
    : [];
  const columns = Array.isArray(activeJob?.result?.columns)
    ? (activeJob.result.columns as string[])
    : [];
  const exportPaths = Array.isArray(activeJob?.result?.export_paths)
    ? (activeJob.result.export_paths as string[])
    : [];

  const summaryKpis = useMemo(() => {
    if (previewRows.length === 0) return null;
    const avgCol = (col: string): string | null => {
      const vals = previewRows
        .map((r) => Number(r[col]))
        .filter((v) => Number.isFinite(v));
      if (vals.length === 0) return null;
      return (vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(3);
    };
    return {
      processed: Number(activeJob?.result?.processed ?? previewRows.length),
      failed: Number(activeJob?.result?.failed ?? 0),
      cols: columns.length,
      avgL: avgCol("Mean_Luminance"),
      avgRms: avgCol("RMS_Contrast"),
    };
  }, [previewRows, columns, activeJob]);

  const setAllDet = (val: boolean) => {
    const next: Record<string, boolean> = {};
    for (const k of ALL_DET_KEYS) next[k] = val;
    setDetEnabled(next);
  };

  const handleRun = async () => {
    setErrMsg(null);
    const parsedPrompts = siglipPrompts
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      const res = await api.runAnalyzer({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        metrics: allSelectedMetrics,
        siglip_scene_labels: parsedPrompts.length > 0 ? parsedPrompts : undefined,
        apply_exif_orientation: applyExif,
        max_edge: maxEdge,
        image_ppd: imagePpd,
        detection_threshold: detThreshold,
        export_format: exportFormat,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "analyzer", dict.panels.analyzer);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const q = metricSearch.trim().toLowerCase();

  return (
    <div className="flex h-full min-h-0">
      <div className="min-w-0 flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex max-w-[940px] flex-col gap-5">
          <div
            className="flex flex-wrap items-start justify-between gap-3 border-b pb-4"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <div>
              <h2 className="font-display text-[19px] font-semibold">
                {dict.analyzer.title}
              </h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.analyzer.subtitle}
              </p>
            </div>
            <PresetBar
              toolKey="analyzer"
              getCurrentParams={() => ({
                metrics: allSelectedMetrics,
                export_format: exportFormat,
                apply_exif_orientation: applyExif,
                max_edge: maxEdge,
                image_ppd: imagePpd,
                detection_threshold: detThreshold,
                siglip_prompts: siglipPrompts,
              })}
              onApplyPreset={(p) => {
                if (Array.isArray(p.metrics)) {
                  const set = new Set(p.metrics.map(String));
                  const detNext: Record<string, boolean> = {};
                  for (const k of ALL_DET_KEYS) detNext[k] = set.has(k);
                  setDetEnabled(detNext);
                  const aiNext: Record<string, boolean> = {};
                  for (const f of AI_FEATURE_MAP) aiNext[f.id] = set.has(f.id);
                  setAiEnabled(aiNext);
                }
                if (
                  p.export_format === "csv" ||
                  p.export_format === "xlsx" ||
                  p.export_format === "both"
                ) {
                  setExportFormat(p.export_format);
                }
                if (typeof p.apply_exif_orientation === "boolean") setApplyExif(p.apply_exif_orientation);
                if (typeof p.max_edge === "number") setMaxEdge(p.max_edge);
                if (typeof p.image_ppd === "number") setImagePpd(p.image_ppd);
                if (typeof p.detection_threshold === "number") setDetThreshold(p.detection_threshold);
                if (typeof p.siglip_prompts === "string") setSiglipPrompts(p.siglip_prompts);
              }}
            />
          </div>

          {/* Paths & Export Format */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[1fr_1fr_150px]">
            <FolderPathField
              label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
              value={activeInput}
              onChange={fileMode === "single" ? setSingleFile : setInputDir}
              mode={fileMode === "single" ? "file" : "dir"}
              inspect
            />
            <FolderPathField label={dict.batch.outputFolder} value={outputDir} onChange={setOutputDir} />
            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.batch.exportFormat}</span>
              <select
                value={exportFormat}
                onChange={(e) => setExportFormat(e.target.value as "csv" | "xlsx" | "both")}
                className="font-mono-num h-8 border bg-[var(--bg-canvas)] px-2 text-[12px]"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <option value="both">{dict.batch.exportBoth}</option>
                <option value="csv">CSV</option>
                <option value="xlsx">XLSX</option>
              </select>
            </label>
          </div>

          {/* Preprocessing bar */}
          <div
            className="flex flex-wrap items-center gap-4 border px-3 py-2 text-[12px]"
            style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
          >
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={applyExif}
                onChange={(e) => setApplyExif(e.target.checked)}
                className="accent-[var(--accent)]"
              />
              <span>{dict.phase3.applyExif}</span>
            </label>
            <label className="flex items-center gap-2">
              <span style={{ color: "var(--text-secondary)" }}>{dict.phase3.maxEdge}:</span>
              <input
                type="number"
                min={0}
                max={8192}
                step={64}
                value={maxEdge}
                onChange={(e) => setMaxEdge(Math.max(0, Number(e.target.value)))}
                className="font-mono-num h-7 w-20 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                style={{ borderColor: "var(--border-hairline)" }}
              />
            </label>
            <label className="flex items-center gap-2">
              <span style={{ color: "var(--text-secondary)" }}>{dict.phase3.ppdLabel}:</span>
              <input
                type="number"
                min={1}
                max={200}
                step={1}
                value={imagePpd}
                onChange={(e) => setImagePpd(Math.max(1, Number(e.target.value)))}
                className="font-mono-num h-7 w-20 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                style={{ borderColor: "var(--border-hairline)" }}
              />
            </label>
          </div>

          {/* Deterministic metrics */}
          <section className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4" style={{ color: "var(--ready-emerald)" }} />
                <h3 className="font-display text-[14px] font-semibold">
                  {dict.analyzer.deterministicSection}
                </h3>
                <span
                  className="border px-1.5 py-0 text-[10px] font-medium"
                  style={{
                    backgroundColor: "var(--ready-emerald-soft)",
                    borderColor: "var(--ready-emerald)",
                    color: "var(--ready-emerald)",
                  }}
                >
                  {selectedDetKeys.length}/{ALL_DET_KEYS.length}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <div
                  className="flex h-7 items-center gap-1.5 border bg-[var(--bg-canvas)] px-2"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <Search className="h-3 w-3" style={{ color: "var(--text-muted)" }} />
                  <input
                    value={metricSearch}
                    onChange={(e) => setMetricSearch(e.target.value)}
                    placeholder={dict.phase3.metricSearch}
                    className="w-32 bg-transparent text-[11.5px] outline-none"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => setAllDet(true)}
                  className="h-7 border px-2 text-[11px]"
                  style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                >
                  {dict.phase3.selectAll}
                </button>
                <button
                  type="button"
                  onClick={() => setAllDet(false)}
                  className="h-7 border px-2 text-[11px]"
                  style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
                >
                  {dict.phase3.selectNone}
                </button>
              </div>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {METRIC_GROUPS.map((group) => {
                const visible = group.items.filter((item) => {
                  if (!q) return true;
                  const lbl = (dict.phase3.metricLabels[item.key] || item.key).toLowerCase();
                  return lbl.includes(q) || item.key.includes(q);
                });
                if (visible.length === 0) return null;
                return (
                  <div
                    key={group.id}
                    className="border p-3"
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    <div
                      className="mb-2 border-b pb-1.5 text-[11.5px] font-semibold uppercase tracking-[0.04em]"
                      style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
                    >
                      {dict.phase3[group.id]}
                    </div>
                    <div className="flex flex-col divide-y" style={{ borderColor: "var(--border-hairline)" }}>
                      {visible.map((item) => {
                        const title = dict.phase3.metricLabels[item.key] || item.key;
                        const helpMeta = item.helpKey ? dict.analyzer.metrics[item.helpKey] : null;
                        const isOn = Boolean(detEnabled[item.key]);
                        return (
                          <div key={item.key} className="flex items-center justify-between gap-2 py-2">
                            <div className="flex min-w-0 items-center gap-1.5">
                              <span className="truncate text-[12px] font-medium">{title}</span>
                              {helpMeta && (
                                <InfoPopover
                                  title={helpMeta.title}
                                  description={helpMeta.description}
                                  unit={helpMeta.unit}
                                  unitLabel={dict.common.unit}
                                />
                              )}
                            </div>
                            <LabSwitch
                              checked={isOn}
                              onCheckedChange={(val) =>
                                setDetEnabled((prev) => ({ ...prev, [item.key]: val }))
                              }
                              label={title}
                            />
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Optional AI metrics (strictly gated) */}
          <section>
            <div className="mb-1 flex items-center gap-2">
              <Cpu className="h-4 w-4" style={{ color: "var(--accent)" }} />
              <h3 className="font-display text-[14px] font-semibold">
                {dict.analyzer.aiSection}
              </h3>
            </div>
            <p className="mb-3 text-[12px]" style={{ color: "var(--text-muted)" }}>
              {dict.analyzer.aiDesc}
            </p>

            <div className="border-t" style={{ borderColor: "var(--border-hairline)" }}>
              {AI_FEATURE_MAP.map((feat) => {
                const meta = dict.analyzer.aiFeatures[feat.id];
                const model = modelsByKey[feat.modelKey];
                const ready = Boolean(model?.installed);
                const isOn = ready && Boolean(aiEnabled[feat.id]);

                return (
                  <div
                    key={feat.id}
                    className="flex flex-col gap-2 border-b py-3 px-1"
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <div className="flex items-center gap-2">
                          {!ready && (
                            <Lock
                              className="h-3.5 w-3.5 shrink-0"
                              style={{ color: "var(--gate-amber)" }}
                            />
                          )}
                          <span
                            className="truncate text-[13px] font-medium"
                            style={{
                              color: ready ? "var(--text-primary)" : "var(--text-secondary)",
                            }}
                          >
                            {meta.title}
                          </span>
                          <InfoPopover title={meta.title} description={meta.description} />
                        </div>
                        <ModelGatePill modelKey={feat.modelKey} />
                      </div>

                      <LabSwitch
                        checked={isOn}
                        disabled={!ready}
                        onCheckedChange={(val) =>
                          setAiEnabled((prev) => ({ ...prev, [feat.id]: val }))
                        }
                        label={meta.title}
                      />
                    </div>

                    {feat.id === "scene_siglip" && isOn && (
                      <label className="flex flex-col gap-1 pl-1 text-[11.5px]">
                        <span style={{ color: "var(--text-muted)" }}>
                          {dict.phase3.customSiglipPrompts}
                        </span>
                        <input
                          value={siglipPrompts}
                          onChange={(e) => setSiglipPrompts(e.target.value)}
                          placeholder={dict.phase3.siglipPlaceholder}
                          className="h-8 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none"
                          style={{ borderColor: "var(--border-hairline)" }}
                        />
                      </label>
                    )}

                    {feat.id === "object_detection" && isOn && (
                      <label className="flex items-center gap-3 pl-1 text-[11.5px]">
                        <span style={{ color: "var(--text-muted)" }}>
                          {dict.phase3.rtdetrThreshold}:
                        </span>
                        <input
                          type="range"
                          min={0.05}
                          max={0.95}
                          step={0.05}
                          value={detThreshold}
                          onChange={(e) => setDetThreshold(Number(e.target.value))}
                          className="w-40 accent-[var(--accent)]"
                        />
                        <span className="font-mono-num font-medium">
                          {detThreshold.toFixed(2)}
                        </span>
                      </label>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          {/* Summary KPI Strip + Results Table */}
          {summaryKpis && (
            <section className="flex flex-col gap-3">
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
                <div className="border p-2.5" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.batch.processedLabel}</div>
                  <div className="font-mono-num text-[18px] font-semibold" style={{ color: "var(--ready-emerald)" }}>
                    {summaryKpis.processed}
                  </div>
                </div>
                <div className="border p-2.5" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.common.errors}</div>
                  <div className="font-mono-num text-[18px] font-semibold" style={{ color: summaryKpis.failed > 0 ? "var(--danger-crimson)" : "var(--text-primary)" }}>
                    {summaryKpis.failed}
                  </div>
                </div>
                <div className="border p-2.5" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase3.kpiCols}</div>
                  <div className="font-mono-num text-[18px] font-semibold">{summaryKpis.cols}</div>
                </div>
                <div className="border p-2.5" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase3.kpiAvgL}</div>
                  <div className="font-mono-num text-[18px] font-semibold">{summaryKpis.avgL ?? "—"}</div>
                </div>
                <div className="border p-2.5" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase3.kpiAvgRms}</div>
                  <div className="font-mono-num text-[18px] font-semibold">{summaryKpis.avgRms ?? "—"}</div>
                </div>
              </div>

              <h3 className="font-display text-[14px] font-semibold">
                {dict.batch.resultsTableTitle} ({previewRows.length})
              </h3>
              <div className="overflow-x-auto border" style={{ borderColor: "var(--border-hairline)" }}>
                <table className="w-full text-left text-[11.5px]">
                  <thead style={{ backgroundColor: "var(--bg-surface)" }}>
                    <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                      {columns.map((col) => (
                        <th
                          key={col}
                          className="whitespace-nowrap px-2.5 py-2 font-medium"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {previewRows.slice(0, 40).map((row, rIdx) => (
                      <tr
                        key={rIdx}
                        className="border-b last:border-b-0"
                        style={{ borderColor: "var(--border-hairline)" }}
                      >
                        {columns.map((col) => (
                          <td
                            key={col}
                            className="font-mono-num whitespace-nowrap px-2.5 py-1.5"
                            style={{ color: col === "Filename" ? "var(--text-primary)" : "var(--text-secondary)" }}
                          >
                            {row[col] === undefined || row[col] === null ? "—" : String(row[col])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </div>

      {/* Right Inspector */}
      <aside
        className="flex w-[310px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div
          className="flex h-[44px] shrink-0 items-center border-b px-4"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <span className="font-display text-[13px] font-semibold">
            {dict.analyzer.inspectorTitle}
          </span>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          <div className="flex items-baseline justify-between border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
            <span className="text-[12px]" style={{ color: "var(--text-secondary)" }}>
              {fmt(dict.analyzer.selectedCount, { count: totalSelected })}
            </span>
            <span className="font-mono-num text-[18px] font-semibold">{totalSelected}</span>
          </div>

          <div className="mt-4 flex flex-col gap-2 text-[12px]" style={{ color: "var(--text-secondary)" }}>
            <div className="flex justify-between">
              <span>{dict.analyzer.deterministicSection}</span>
              <span className="font-mono-num font-medium" style={{ color: "var(--ready-emerald)" }}>
                {selectedDetKeys.length}
              </span>
            </div>
            <div className="flex justify-between">
              <span>{dict.analyzer.aiSection}</span>
              <span className="font-mono-num font-medium" style={{ color: "var(--accent)" }}>
                {selectedAiKeys.length}
              </span>
            </div>
          </div>

          {exportPaths.length > 0 && (
            <div
              className="mt-4 border p-2.5 text-[11px]"
              style={{
                backgroundColor: "var(--ready-emerald-soft)",
                borderColor: "var(--ready-emerald)",
              }}
            >
              <div className="font-semibold" style={{ color: "var(--ready-emerald)" }}>
                {dict.batch.exportedFiles}
              </div>
              {exportPaths.map((p) => (
                <div key={p} className="font-mono-num selectable mt-1 break-all" style={{ color: "var(--text-secondary)" }}>
                  {p}
                </div>
              ))}
            </div>
          )}

          <div
            className="mt-5 border-l-2 p-2.5 text-[11.5px]"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--ready-emerald)",
              color: "var(--text-secondary)",
            }}
          >
            {dict.analyzer.offlineNotice}
          </div>
        </div>

        <JobRunBar
          job={activeJob}
          label={`${dict.common.run} (${totalSelected})`}
          disabled={!activeInput.trim() || !outputDir.trim() || totalSelected === 0}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
