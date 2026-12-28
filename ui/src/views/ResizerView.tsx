import React, { useEffect, useRef, useState } from "react";
import { Link2, Unlink2 } from "lucide-react";
import { api } from "../api/client";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { PresetBar } from "../components/common/PresetBar";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

const SIZE_PRESETS: { label: string; w: number; h: number }[] = [
  { label: "SHINE 512", w: 512, h: 512 },
  { label: "512²", w: 512, h: 512 },
  { label: "1024²", w: 1024, h: 1024 },
  { label: "HD 1280×720", w: 1280, h: 720 },
  { label: "FHD 1920×1080", w: 1920, h: 1080 },
  { label: "QHD 2560×1440", w: 2560, h: 1440 },
  { label: "4K 3840×2160", w: 3840, h: 2160 },
];

const QUICK_ANGLES = [-90, -45, 0, 45, 90, 180, 270];

export const ResizerView: React.FC = () => {
  const { jobs, trackJob, fileMode } = useWorkbench();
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
  const [sizeMode, setSizeMode] = useState<"pixels" | "ratio">("pixels");
  const [width, setWidth] = useState(512);
  const [height, setHeight] = useState(512);
  const [lockAspect, setLockAspect] = useState(true);
  const aspectRatioRef = useRef(1);
  const [ratio, setRatio] = useState(100);
  const [resizeMethod, setResizeMethod] = useState<"crop" | "stretch">("crop");
  const [format, setFormat] = useState("PNG");
  const [quality, setQuality] = useState(92);
  const [vertToHor, setVertToHor] = useState(false);
  const [horToVert, setHorToVert] = useState(false);
  const [rotateDeg, setRotateDeg] = useState(0);

  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;

  const toggleLockAspect = () => {
    setLockAspect((prev) => {
      const next = !prev;
      if (next && width > 0 && height > 0) {
        aspectRatioRef.current = width / height;
      }
      return next;
    });
  };

  const handleWidthChange = (nextW: number) => {
    const cleanW = Math.max(1, nextW || 1);
    setWidth(cleanW);
    if (lockAspect && aspectRatioRef.current > 0) {
      setHeight(Math.max(1, Math.round(cleanW / aspectRatioRef.current)));
    }
  };

  const handleHeightChange = (nextH: number) => {
    const cleanH = Math.max(1, nextH || 1);
    setHeight(cleanH);
    if (lockAspect && aspectRatioRef.current > 0) {
      setWidth(Math.max(1, Math.round(cleanH * aspectRatioRef.current)));
    }
  };

  const applySizePreset = (w: number, h: number) => {
    setSizeMode("pixels");
    setWidth(w);
    setHeight(h);
    aspectRatioRef.current = w / Math.max(1, h);
  };

  const getCurrentParams = () => ({
    size_mode: sizeMode,
    width,
    height,
    ratio,
    resize_method: resizeMethod,
    format,
    quality,
    vert_to_hor: vertToHor,
    hor_to_vert: horToVert,
    rotate_deg: rotateDeg,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (typeof p.format === "string") setFormat(p.format.toUpperCase());
    if (typeof p.width === "number") setWidth(p.width);
    if (typeof p.height === "number") setHeight(p.height);
    if (typeof p.width === "number" && typeof p.height === "number" && p.height > 0) {
      aspectRatioRef.current = p.width / p.height;
    }
    if (typeof p.ratio === "number") setRatio(p.ratio);
    if (typeof p.quality === "number") setQuality(p.quality);
    if (p.size_mode === "pixels" || p.size_mode === "ratio") setSizeMode(p.size_mode);
    if (p.resize_method === "crop" || p.resize_method === "stretch") setResizeMethod(p.resize_method);
    if (typeof p.vert_to_hor === "boolean") setVertToHor(p.vert_to_hor);
    if (typeof p.hor_to_vert === "boolean") setHorToVert(p.hor_to_vert);
    if (typeof p.rotate_deg === "number") setRotateDeg(p.rotate_deg);
  };

  const handleRun = async () => {
    setErrMsg(null);
    try {
      const res = await api.runResizer({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        format,
        quality,
        size_mode: sizeMode,
        width,
        height,
        ratio,
        resize_method: resizeMethod,
        vert_to_hor: vertToHor,
        hor_to_vert: horToVert,
        rotate_deg: rotateDeg,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "resizer", dict.panels.resizer);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const inputCls = "font-mono-num h-8 w-full border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none";

  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex max-w-[780px] flex-col gap-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
            <div>
              <h2 className="font-display text-[19px] font-semibold">{dict.panels.resizer}</h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.guides.resizer.summary}
              </p>
            </div>
            <PresetBar
              toolKey="resizer"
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

          {/* Quick Size Presets */}
          <div className="flex flex-col gap-2 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
            <span className="text-[11px] font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              {dict.phase4.quickPresets}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {SIZE_PRESETS.map((preset) => {
                const active = sizeMode === "pixels" && width === preset.w && height === preset.h;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => applySizePreset(preset.w, preset.h)}
                    className="font-mono-num tactile-press ui-radius-sm border px-2.5 py-1 text-[11px] font-medium"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "var(--bg-canvas)",
                      borderColor: active ? "var(--accent)" : "var(--border-hairline)",
                      color: active ? "var(--accent)" : "var(--text-secondary)",
                    }}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-4 border-t pt-5 sm:grid-cols-2" style={{ borderColor: "var(--border-hairline)" }}>
            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.batch.sizeMode}</span>
              <select
                value={sizeMode}
                onChange={(e) => setSizeMode(e.target.value as "pixels" | "ratio")}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <option value="pixels">{dict.batch.sizePixels}</option>
                <option value="ratio">{dict.batch.sizeRatio}</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.batch.method}</span>
              <select
                value={resizeMethod}
                onChange={(e) => setResizeMethod(e.target.value as "crop" | "stretch")}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <option value="crop">{dict.batch.methodCrop}</option>
                <option value="stretch">{dict.batch.methodStretch}</option>
              </select>
            </label>

            {sizeMode === "pixels" ? (
              <div className="sm:col-span-2 grid grid-cols-[1fr_auto_1fr] items-end gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.batch.width}</span>
                  <input
                    type="number"
                    min={1}
                    value={width}
                    onChange={(e) => handleWidthChange(Number(e.target.value))}
                    className={inputCls}
                    style={{ borderColor: "var(--border-hairline)" }}
                  />
                </label>
                <button
                  type="button"
                  onClick={toggleLockAspect}
                  title={dict.phase4.lockAspect}
                  aria-label={dict.phase4.lockAspect}
                  className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11px] font-medium"
                  style={{
                    backgroundColor: lockAspect ? "var(--bg-elevated)" : "var(--bg-canvas)",
                    borderColor: lockAspect ? "var(--accent)" : "var(--border-hairline)",
                    color: lockAspect ? "var(--accent)" : "var(--text-muted)",
                  }}
                >
                  {lockAspect ? <Link2 className="h-3.5 w-3.5" /> : <Unlink2 className="h-3.5 w-3.5" />}
                  <span className="hidden sm:inline">{dict.phase4.lockAspect}</span>
                </button>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.batch.height}</span>
                  <input
                    type="number"
                    min={1}
                    value={height}
                    onChange={(e) => handleHeightChange(Number(e.target.value))}
                    className={inputCls}
                    style={{ borderColor: "var(--border-hairline)" }}
                  />
                </label>
              </div>
            ) : (
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.batch.ratioPct}</span>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={ratio}
                  onChange={(e) => setRatio(Number(e.target.value))}
                  className={inputCls}
                  style={{ borderColor: "var(--border-hairline)" }}
                />
              </label>
            )}

            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.scenario.outputFormat}</span>
              <select
                value={format}
                onChange={(e) => setFormat(e.target.value)}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <option value="PNG">PNG</option>
                <option value="JPEG">JPEG</option>
                <option value="WEBP">WEBP</option>
                <option value="TIFF">TIFF</option>
                <option value="BMP">BMP</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-[11.5px]">
              <div className="flex justify-between">
                <span style={{ color: "var(--text-secondary)" }}>{dict.batch.quality}</span>
                <span className="font-mono-num">{quality}%</span>
              </div>
              <input
                type="range"
                min={10}
                max={100}
                value={quality}
                onChange={(e) => setQuality(Number(e.target.value))}
                className="h-8 accent-[var(--accent)]"
              />
            </label>

            <div className="flex flex-col gap-1.5 text-[11.5px] sm:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span style={{ color: "var(--text-secondary)" }}>{dict.batch.rotateDeg}</span>
                <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {dict.phase4.quickAngles}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="number"
                  value={rotateDeg}
                  onChange={(e) => setRotateDeg(Number(e.target.value))}
                  className="font-mono-num h-8 w-28 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none"
                  style={{ borderColor: "var(--border-hairline)" }}
                />
                <div className="flex gap-1">
                  {QUICK_ANGLES.map((deg) => {
                    const active = rotateDeg === deg;
                    return (
                      <button
                        key={deg}
                        type="button"
                        onClick={() => setRotateDeg(deg)}
                        className="font-mono-num h-8 border px-2.5 text-[11.5px] font-medium"
                        style={{
                          backgroundColor: active ? "var(--bg-elevated)" : "var(--bg-canvas)",
                          borderColor: active ? "var(--accent)" : "var(--border-hairline)",
                          color: active ? "var(--accent)" : "var(--text-secondary)",
                        }}
                      >
                        {deg}°
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-4 text-[12px] sm:col-span-2">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={vertToHor}
                  onChange={(e) => setVertToHor(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                <span>{dict.batch.vertToHor}</span>
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={horToVert}
                  onChange={(e) => setHorToVert(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                <span>{dict.batch.horToVert}</span>
              </label>
            </div>
          </div>
        </div>
      </div>

      <aside
        className="flex w-[300px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div className="flex-1 overflow-y-auto p-4 text-[12px]">
          <div className="font-display mb-2 text-[13px] font-semibold">
            {dict.tools.parametersLabel}
          </div>
          <div className="flex flex-col gap-1.5 border-t pt-3" style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}>
            <div className="flex justify-between">
              <span>{dict.scenario.outputFormat}</span>
              <span className="font-mono-num" style={{ color: "var(--text-primary)" }}>{format}</span>
            </div>
            <div className="flex justify-between">
              <span>{dict.batch.sizeMode}</span>
              <span className="font-mono-num" style={{ color: "var(--text-primary)" }}>
                {sizeMode === "pixels" ? `${width}×${height}` : `${ratio}%`}
              </span>
            </div>
            <div className="flex justify-between">
              <span>{dict.batch.rotateDeg}</span>
              <span className="font-mono-num" style={{ color: "var(--text-primary)" }}>{rotateDeg}°</span>
            </div>
          </div>

          {activeJob?.status === "completed" && activeJob.result && (
            <div
              className="mt-4 border p-2.5 text-[11.5px]"
              style={{
                backgroundColor: "var(--ready-emerald-soft)",
                borderColor: "var(--ready-emerald)",
                color: "var(--ready-emerald)",
              }}
            >
              <div>
                {dict.batch.processedLabel}:{" "}
                <span className="font-mono-num font-semibold">
                  {String(activeJob.result.processed ?? 0)}
                </span>
              </div>
              <div className="font-mono-num mt-1 break-all text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                {String(activeJob.result.output_dir ?? "")}
              </div>
            </div>
          )}
        </div>

        <JobRunBar
          job={activeJob}
          disabled={!activeInput.trim() || !outputDir.trim()}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
