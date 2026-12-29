import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Eraser,
  Eye,
  Lock,
  Maximize2,
  Paintbrush,
  Scissors,
  ShieldCheck,
} from "lucide-react";
import { api } from "../api/client";
import type { SmartStudioPreviewResponse } from "../api/types";
import { BeforeAfterCanvas } from "../components/common/BeforeAfterCanvas";
import { FolderPathField } from "../components/common/FolderPathField";
import { InfoPopover } from "../components/common/InfoPopover";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { MaskBrushCanvas } from "../components/common/MaskBrushCanvas";
import { PresetBar } from "../components/common/PresetBar";
import { ModelGatePill } from "../components/models/ModelGatePill";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { pickLocalized, useI18n } from "../i18n";

const CANVAS_PRESETS: { label: string; w: number; h: number }[] = [
  { label: "512²", w: 512, h: 512 },
  { label: "1000²", w: 1000, h: 1000 },
  { label: "1024²", w: 1024, h: 1024 },
  { label: "HD 1280×720", w: 1280, h: 720 },
  { label: "FHD 1920×1080", w: 1920, h: 1080 },
];

const BG_KEYS = ["birefnet_general", "birefnet_hr"] as const;
type StudioTab = "canvas" | "bg" | "inpaint";

export const SmartStudioView: React.FC = () => {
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
  const [activeTab, setActiveTab] = useState<StudioTab>("canvas");
  const [stageMode, setStageMode] = useState<"compare" | "mask">("compare");
  const [autoPreview, setAutoPreview] = useState(true);
  const [liveEraseEnabled, setLiveEraseEnabled] = useState(true);

  const [preview, setPreview] = useState<SmartStudioPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);

  // BG Removal options
  const [enableBgRemove, setEnableBgRemove] = useState(false);
  const [selectedBgKey, setSelectedBgKey] = useState<string>("birefnet_general");
  const [alphaErode, setAlphaErode] = useState(0);
  const [alphaFeather, setAlphaFeather] = useState(0);

  // Depth-of-field blur (Depth Anything V2)
  const [enableDepthBlur, setEnableDepthBlur] = useState(false);
  const [depthFocusThreshold, setDepthFocusThreshold] = useState(0.45);
  const [depthBlurStrength, setDepthBlurStrength] = useState(12);
  const [depthInvertFocus, setDepthInvertFocus] = useState(false);

  // Canvas Fit options
  const [enableCanvasFit, setEnableCanvasFit] = useState(true);
  const [autoCrop, setAutoCrop] = useState(true);
  const [alphaThreshold, setAlphaThreshold] = useState(10);
  const [canvasW, setCanvasW] = useState(1000);
  const [canvasH, setCanvasH] = useState(1000);
  const [fillRatio, setFillRatio] = useState(80);
  const [alignment, setAlignment] = useState<"top" | "center" | "bottom">("center");
  const [bgMode, setBgMode] = useState<"transparent" | "solid" | "image">("solid");
  const [bgColor, setBgColor] = useState("#FFFFFF");
  const [bgImagePath, setBgImagePath] = useState("");
  const [outputFormat, setOutputFormat] = useState("PNG");
  const [device, setDevice] = useState<"auto" | "cuda" | "cpu">("auto");

  // Inpainting options
  const [enableInpaint, setEnableInpaint] = useState(false);
  const [inpaintMode, setInpaintMode] = useState<"opencv_telea" | "opencv_ns" | "lama_ai">(
    "opencv_telea"
  );
  const [inpaintRadius, setInpaintRadius] = useState(5);
  const [maskDataUrl, setMaskDataUrl] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Race-condition guard so stale responses never overwrite newer live edits
  const reqIdRef = useRef(0);
  const debounceTimerRef = useRef<number | null>(null);
  const prevMaskRef = useRef<string | null>(null);

  const anyBgInstalled = BG_KEYS.some((k) => modelsByKey[k]?.installed);
  const depthModel = modelsByKey["depth_anything_v2"];
  const lamaModel = modelsByKey["lama_ai"];
  const isOpenCvInpaint = inpaintMode === "opencv_telea" || inpaintMode === "opencv_ns";
  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const activeInput = fileMode === "single" ? singleFile : inputDir;
  const hasSource =
    fileMode === "single"
      ? Boolean(singleFile.trim())
      : Boolean(sampleImage.trim() || inputDir.trim());

  const getCurrentParams = useCallback(
    () => ({
      enable_bg_remove: enableBgRemove,
      bg_model_key: selectedBgKey,
      alpha_erode_px: alphaErode,
      alpha_feather_px: alphaFeather,
      enable_depth_blur: enableDepthBlur,
      depth_focus_threshold: depthFocusThreshold,
      depth_blur_strength: depthBlurStrength,
      depth_invert_focus: depthInvertFocus,
      enable_inpaint: enableInpaint,
      inpaint_mode: inpaintMode,
      inpaint_radius: inpaintRadius,
      enable_canvas_fit: enableCanvasFit,
      auto_crop: autoCrop,
      alpha_threshold: alphaThreshold,
      canvas_width: canvasW,
      canvas_height: canvasH,
      fill_ratio_pct: fillRatio,
      alignment,
      bg_mode: bgMode,
      bg_color_hex: bgColor,
      bg_image_path: bgImagePath,
      output_format: outputFormat,
      device,
    }),
    [
      enableBgRemove,
      selectedBgKey,
      alphaErode,
      alphaFeather,
      enableDepthBlur,
      depthFocusThreshold,
      depthBlurStrength,
      depthInvertFocus,
      enableInpaint,
      inpaintMode,
      inpaintRadius,
      enableCanvasFit,
      autoCrop,
      alphaThreshold,
      canvasW,
      canvasH,
      fillRatio,
      alignment,
      bgMode,
      bgColor,
      bgImagePath,
      outputFormat,
      device,
    ]
  );

  const applyPreset = (p: Record<string, unknown>) => {
    if (typeof p.enable_bg_remove === "boolean") setEnableBgRemove(p.enable_bg_remove);
    if (typeof p.bg_model_key === "string") setSelectedBgKey(p.bg_model_key);
    if (typeof p.alpha_erode_px === "number") setAlphaErode(p.alpha_erode_px);
    if (typeof p.alpha_feather_px === "number") setAlphaFeather(p.alpha_feather_px);
    if (typeof p.enable_depth_blur === "boolean") setEnableDepthBlur(p.enable_depth_blur);
    if (typeof p.depth_focus_threshold === "number") setDepthFocusThreshold(p.depth_focus_threshold);
    if (typeof p.depth_blur_strength === "number") setDepthBlurStrength(p.depth_blur_strength);
    if (typeof p.depth_invert_focus === "boolean") setDepthInvertFocus(p.depth_invert_focus);
    if (typeof p.enable_inpaint === "boolean") setEnableInpaint(p.enable_inpaint);
    if (
      p.inpaint_mode === "opencv_telea" ||
      p.inpaint_mode === "opencv_ns" ||
      p.inpaint_mode === "lama_ai"
    )
      setInpaintMode(p.inpaint_mode);
    if (typeof p.inpaint_radius === "number") setInpaintRadius(p.inpaint_radius);
    if (typeof p.enable_canvas_fit === "boolean") setEnableCanvasFit(p.enable_canvas_fit);
    if (typeof p.auto_crop === "boolean") setAutoCrop(p.auto_crop);
    if (typeof p.alpha_threshold === "number") setAlphaThreshold(p.alpha_threshold);
    if (typeof p.canvas_width === "number") setCanvasW(p.canvas_width);
    if (typeof p.canvas_height === "number") setCanvasH(p.canvas_height);
    if (typeof p.fill_ratio_pct === "number") setFillRatio(p.fill_ratio_pct);
    if (p.alignment === "top" || p.alignment === "center" || p.alignment === "bottom")
      setAlignment(p.alignment);
    if (p.bg_mode === "transparent" || p.bg_mode === "solid" || p.bg_mode === "image")
      setBgMode(p.bg_mode);
    if (typeof p.bg_color_hex === "string") setBgColor(p.bg_color_hex);
    if (typeof p.bg_image_path === "string") setBgImagePath(p.bg_image_path);
    if (typeof p.output_format === "string") setOutputFormat(p.output_format);
    if (p.device === "auto" || p.device === "cuda" || p.device === "cpu") setDevice(p.device);
  };

  const handlePreview = useCallback(async () => {
    if (!sidecarOnline || !hasSource) return;
    const myId = ++reqIdRef.current;
    setErrMsg(null);
    setPreviewing(true);
    try {
      const canUseBg = enableBgRemove && Boolean(modelsByKey[selectedBgKey]?.installed);
      const canUseDepthBlur = enableDepthBlur && Boolean(depthModel?.installed);
      const canUseInpaint =
        enableInpaint &&
        Boolean(maskDataUrl) &&
        (isOpenCvInpaint || Boolean(lamaModel?.installed));
      const res = await api.previewSmartStudio({
        image_path:
          fileMode === "single"
            ? singleFile.trim() || undefined
            : sampleImage.trim() || undefined,
        input_dir: fileMode === "batch" ? inputDir.trim() || undefined : undefined,
        ...getCurrentParams(),
        enable_bg_remove: canUseBg,
        enable_depth_blur: canUseDepthBlur,
        enable_inpaint: canUseInpaint,
        mask_data_url: canUseInpaint ? maskDataUrl : undefined,
      });
      if (myId === reqIdRef.current) {
        setPreview(res);
      }
    } catch (e) {
      if (myId === reqIdRef.current) {
        setErrMsg(e instanceof Error ? e.message : String(e));
      }
    } finally {
      if (myId === reqIdRef.current) {
        setPreviewing(false);
      }
    }
  }, [
    sidecarOnline,
    hasSource,
    enableBgRemove,
    enableDepthBlur,
    depthModel?.installed,
    modelsByKey,
    selectedBgKey,
    enableInpaint,
    maskDataUrl,
    isOpenCvInpaint,
    lamaModel?.installed,
    fileMode,
    singleFile,
    sampleImage,
    inputDir,
    getCurrentParams,
  ]);

  // Photoshop-like live preview: instant (~80ms) on mask strokes, smooth debounce (280ms) on sliders
  useEffect(() => {
    if (!sidecarOnline || !hasSource) return;
    const maskChanged = prevMaskRef.current !== maskDataUrl;
    prevMaskRef.current = maskDataUrl;

    if (!autoPreview && !(maskChanged && liveEraseEnabled && enableInpaint && isOpenCvInpaint)) {
      return;
    }

    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
    }
    const delay = maskChanged ? 80 : 280;
    debounceTimerRef.current = window.setTimeout(() => {
      void handlePreview();
    }, delay);
    return () => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
      }
    };
  }, [
    autoPreview,
    liveEraseEnabled,
    sidecarOnline,
    hasSource,
    maskDataUrl,
    enableInpaint,
    isOpenCvInpaint,
    handlePreview,
  ]);

  const handleRun = async () => {
    setErrMsg(null);
    try {
      const res = await api.runSmartStudio({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        ...getCurrentParams(),
        enable_bg_remove: enableBgRemove && Boolean(modelsByKey[selectedBgKey]?.installed),
        enable_depth_blur: enableDepthBlur && Boolean(depthModel?.installed),
        enable_inpaint: enableInpaint && Boolean(maskDataUrl),
        mask_data_url: enableInpaint ? maskDataUrl : undefined,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "smart_studio", dict.smartStudio.title);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const canPreview = sidecarOnline && hasSource;
  const fieldCls =
    "font-mono-num ui-radius-sm h-8 w-full border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none";

  const showMaskStage = enableInpaint && stageMode === "mask";

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Left / Center Fixed Stage */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div
          className="glass-shell flex shrink-0 flex-col gap-2.5 border-b px-4 py-2.5"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="font-display text-[16px] font-semibold">
                {dict.smartStudio.title}
              </h2>
              {enableInpaint && (
                <KineticTabs<"compare" | "mask">
                  layoutId="studio-stage-pill"
                  size="sm"
                  value={stageMode}
                  onChange={setStageMode}
                  items={[
                    { id: "compare", label: dict.desktop.stageCompare, icon: Eye },
                    {
                      id: "mask",
                      label: dict.desktop.stageMask,
                      icon: Paintbrush,
                      color: "var(--danger-crimson)",
                    },
                  ]}
                />
              )}
              <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                <input
                  type="checkbox"
                  checked={autoPreview}
                  onChange={(e) => setAutoPreview(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                <span>{dict.phase3.autoPreview}</span>
              </label>
            </div>
            <PresetBar
              toolKey="smart_studio"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[200px] flex-1">
              <FolderPathField
                label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
                value={activeInput}
                onChange={fileMode === "single" ? setSingleFile : setInputDir}
                mode={fileMode === "single" ? "file" : "dir"}
                inspect
              />
            </div>
            <div className="min-w-[200px] flex-1">
              <FolderPathField
                label={dict.batch.outputFolder}
                value={outputDir}
                onChange={setOutputDir}
              />
            </div>
            <button
              type="button"
              disabled={!canPreview || previewing}
              onClick={() => void handlePreview()}
              className="tactile-press ui-radius-md inline-flex h-8 shrink-0 items-center justify-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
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
          {showMaskStage ? (
            <MaskBrushCanvas
              fillHeight
              imageUrl={preview?.before_data_url ?? null}
              liveResultUrl={preview?.inpainted_data_url ?? null}
              isUpdating={previewing}
              liveEraseEnabled={liveEraseEnabled}
              onToggleLiveErase={setLiveEraseEnabled}
              onMaskChange={setMaskDataUrl}
            />
          ) : (
            <BeforeAfterCanvas
              fillHeight
              beforeUrl={preview?.before_data_url ?? null}
              afterUrl={preview?.after_data_url ?? null}
              sourceFile={preview?.source_file}
              defaultMatte="checker"
              batchJob={activeJob}
              dimensionsLabel={
                preview
                  ? `${preview.before_width}×${preview.before_height} → ${preview.after_width}×${preview.after_height}`
                  : undefined
              }
            />
          )}
        </div>
      </div>

      {/* Right Fixed-Width Tabbed Glass Inspector */}
      <aside
        className="glass-shell flex w-[364px] shrink-0 flex-col overflow-hidden border-l"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div
          className="shrink-0 border-b p-2"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <KineticTabs<StudioTab>
            layoutId="studio-inspector-tabs"
            size="sm"
            fullWidth
            value={activeTab}
            onChange={setActiveTab}
            items={[
              { id: "canvas", label: dict.desktop.studioTabCanvas, icon: Maximize2, color: "var(--group-analysis)" },
              { id: "bg", label: dict.desktop.studioTabBg, icon: Scissors, color: "var(--group-stimulus)" },
              { id: "inpaint", label: dict.desktop.studioTabInpaint, icon: Eraser, color: "var(--danger-crimson)" },
            ]}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-4 text-[12px]">
          {activeTab === "canvas" && (
            <div className="flex flex-col gap-3.5">
              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-2 text-[12.5px] font-semibold">
                  <input
                    type="checkbox"
                    checked={enableCanvasFit}
                    onChange={(e) => setEnableCanvasFit(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.ext.enableCanvasFit}</span>
                </label>
                <span
                  className="ui-radius-pill inline-flex shrink-0 items-center gap-1 border px-2 py-0.5 text-[10px] font-medium"
                  style={{
                    backgroundColor: "var(--ready-emerald-soft)",
                    borderColor: "color-mix(in srgb, var(--ready-emerald) 55%, transparent)",
                    color: "var(--ready-emerald)",
                  }}
                >
                  <ShieldCheck className="h-3 w-3" />
                  {dict.studioLive.builtInReady}
                </span>
              </div>

              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-2 text-[11.5px]">
                  <input
                    type="checkbox"
                    checked={autoCrop}
                    onChange={(e) => setAutoCrop(e.target.checked)}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.phase3.autoCrop}</span>
                </label>
                <label className="flex items-center gap-1.5 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase3.alphaThreshold}</span>
                  <input
                    type="number"
                    min={0}
                    max={254}
                    value={alphaThreshold}
                    onChange={(e) => setAlphaThreshold(Number(e.target.value))}
                    className="font-mono-num ui-radius-sm h-7 w-16 border bg-[var(--bg-canvas)] px-1.5 text-[11.5px] outline-none"
                    style={{ borderColor: "var(--border-hairline)" }}
                  />
                </label>
              </div>

              <div className="flex flex-col gap-1.5">
                <span className="text-[10.5px] font-medium uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
                  {dict.phase4.quickPresets}
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {CANVAS_PRESETS.map((cp) => {
                    const active = canvasW === cp.w && canvasH === cp.h;
                    return (
                      <button
                        key={cp.label}
                        type="button"
                        onClick={() => {
                          setCanvasW(cp.w);
                          setCanvasH(cp.h);
                        }}
                        className="font-mono-num tactile-press ui-radius-sm border px-2 py-0.5 text-[10.5px] font-medium"
                        style={{
                          backgroundColor: active ? "var(--accent-soft)" : "var(--bg-canvas)",
                          borderColor: active ? "var(--accent)" : "var(--border-hairline)",
                          color: active ? "var(--accent)" : "var(--text-secondary)",
                        }}
                      >
                        {cp.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.ext.canvasWidth}</span>
                  <input type="number" value={canvasW} onChange={(e) => setCanvasW(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.ext.canvasHeight}</span>
                  <input type="number" value={canvasH} onChange={(e) => setCanvasH(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.ext.fillRatio}</span>
                  <input type="number" min={10} max={100} value={fillRatio} onChange={(e) => setFillRatio(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase3.alignment}</span>
                  <select value={alignment} onChange={(e) => setAlignment(e.target.value as "top" | "center" | "bottom")} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value="top">{dict.phase3.alignTop}</option>
                    <option value="center">{dict.phase3.alignCenter}</option>
                    <option value="bottom">{dict.phase3.alignBottom}</option>
                  </select>
                </label>
              </div>

              {/* Background Mode */}
              <div className="flex flex-col gap-2 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
                <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {dict.phase3.bgMode}
                </span>
                <KineticTabs<"transparent" | "solid" | "image">
                  layoutId="studio-bg-mode-pill"
                  size="sm"
                  fullWidth
                  value={bgMode}
                  onChange={setBgMode}
                  items={[
                    { id: "transparent", label: dict.phase3.bgTransparent },
                    { id: "solid", label: dict.phase3.bgSolid },
                    { id: "image", label: dict.phase3.bgCustomImage },
                  ]}
                />

                {bgMode === "solid" && (
                  <label className="flex items-center justify-between gap-2 text-[11.5px]">
                    <span style={{ color: "var(--text-muted)" }}>{dict.ext.bgColor}</span>
                    <input type="color" value={bgColor} onChange={(e) => setBgColor(e.target.value)} className="ui-radius-sm h-8 w-24 border bg-transparent p-0.5" style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                )}

                {bgMode === "image" && (
                  <FolderPathField
                    label={dict.phase3.bgImagePath}
                    value={bgImagePath}
                    onChange={setBgImagePath}
                    mode="file"
                  />
                )}
              </div>

              <div className="grid grid-cols-2 gap-3 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.scenario.outputFormat}</span>
                  <select value={outputFormat} onChange={(e) => setOutputFormat(e.target.value)} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value="PNG">PNG</option>
                    <option value="JPEG">JPEG</option>
                    <option value="WEBP">WEBP</option>
                    <option value="TIFF">TIFF</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-[11px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase3.deviceLabel}</span>
                  <select value={device} onChange={(e) => setDevice(e.target.value as "auto" | "cuda" | "cpu")} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value="auto">Auto</option>
                    <option value="cuda">CUDA GPU</option>
                    <option value="cpu">CPU</option>
                  </select>
                </label>
              </div>

              {fileMode === "batch" && (
                <div className="border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
                  <FolderPathField
                    label={dict.preview.sampleImage}
                    value={sampleImage}
                    onChange={setSampleImage}
                    mode="file"
                  />
                </div>
              )}
            </div>
          )}

          {activeTab === "bg" && (
            <div className="flex flex-col gap-3">
              {!anyBgInstalled && (
                <div
                  className="ui-radius-md flex items-start gap-2 border p-2.5 text-[11.5px]"
                  style={{
                    backgroundColor: "var(--gate-amber-soft)",
                    borderColor: "var(--gate-amber-border)",
                  }}
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: "var(--gate-amber)" }} />
                  <div>
                    <div className="font-semibold" style={{ color: "var(--gate-amber)" }}>
                      {dict.smartStudio.allLockedBannerTitle}
                    </div>
                    <p className="mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {dict.smartStudio.allLockedBannerBody}
                    </p>
                  </div>
                </div>
              )}

              <label className="flex items-center gap-2 text-[12.5px] font-semibold">
                <input
                  type="checkbox"
                  disabled={!anyBgInstalled}
                  checked={enableBgRemove && anyBgInstalled}
                  onChange={(e) => setEnableBgRemove(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                <span>{dict.ext.enableBgRemove}</span>
              </label>

              {/* Edge Refinement */}
              <div className="ui-radius-md grid grid-cols-2 gap-3 border p-2.5 text-[11px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                <label className="flex flex-col gap-1">
                  <span style={{ color: "var(--text-muted)" }}>
                    {dict.phase3.alphaErode}: <strong className="font-mono-num">{alphaErode}</strong>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={20}
                    value={alphaErode}
                    onChange={(e) => setAlphaErode(Number(e.target.value))}
                    className="accent-[var(--accent)]"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span style={{ color: "var(--text-muted)" }}>
                    {dict.phase3.alphaFeather}: <strong className="font-mono-num">{alphaFeather}</strong>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={20}
                    value={alphaFeather}
                    onChange={(e) => setAlphaFeather(Number(e.target.value))}
                    className="accent-[var(--accent)]"
                  />
                </label>
              </div>

              <div className="flex flex-col gap-1.5">
                {BG_KEYS.map((key) => {
                  const m = modelsByKey[key];
                  if (!m) return null;
                  const isSelected = selectedBgKey === key && m.installed;
                  return (
                    <div
                      key={key}
                      className="ui-radius-md flex flex-col gap-1.5 border p-2.5"
                      style={{
                        borderColor: isSelected ? "var(--accent)" : "var(--border-hairline)",
                        backgroundColor: isSelected ? "var(--accent-soft)" : "var(--bg-canvas)",
                      }}
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="radio"
                          name="bg-model"
                          checked={isSelected}
                          disabled={!m.installed}
                          onChange={() => {
                            setSelectedBgKey(key);
                            setEnableBgRemove(true);
                          }}
                          className="accent-[var(--accent)]"
                        />
                        <span className="text-[12.5px] font-medium">{m.display_name}</span>
                        {m.recommended && (
                          <span className="ui-radius-pill border px-1.5 py-0 text-[9.5px]" style={{ borderColor: "var(--accent)", color: "var(--accent)" }}>
                            {dict.common.recommended}
                          </span>
                        )}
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
                      <div className="pl-5">
                        <ModelGatePill modelKey={key} compact />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Depth-of-Field Blur (Depth Anything V2) */}
              <div
                className="ui-radius-md mt-2 flex flex-col gap-2.5 border p-2.5"
                style={{
                  borderColor: enableDepthBlur && depthModel?.installed ? "var(--accent)" : "var(--border-hairline)",
                  backgroundColor: "var(--bg-canvas)",
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 text-[12px] font-semibold">
                    <input
                      type="checkbox"
                      checked={enableDepthBlur && Boolean(depthModel?.installed)}
                      disabled={!depthModel?.installed}
                      onChange={(e) => setEnableDepthBlur(e.target.checked)}
                      className="accent-[var(--accent)]"
                    />
                    <span>{dict.phase3.depthBlurTitle}</span>
                  </label>
                </div>
                <ModelGatePill modelKey="depth_anything_v2" compact />
                {enableDepthBlur && depthModel?.installed && (
                  <div className="flex flex-col gap-2 pt-1 text-[11px]">
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>
                        {dict.phase3.depthBlurFocus}: <strong className="font-mono-num">{depthFocusThreshold.toFixed(2)}</strong>
                      </span>
                      <input
                        type="range"
                        min={0.05}
                        max={0.95}
                        step={0.05}
                        value={depthFocusThreshold}
                        onChange={(e) => setDepthFocusThreshold(Number(e.target.value))}
                        className="accent-[var(--accent)]"
                      />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>
                        {dict.phase3.depthBlurStrength}: <strong className="font-mono-num">{depthBlurStrength}</strong>
                      </span>
                      <input
                        type="range"
                        min={1}
                        max={40}
                        step={1}
                        value={depthBlurStrength}
                        onChange={(e) => setDepthBlurStrength(Number(e.target.value))}
                        className="accent-[var(--accent)]"
                      />
                    </label>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={depthInvertFocus}
                        onChange={(e) => setDepthInvertFocus(e.target.checked)}
                        className="accent-[var(--accent)]"
                      />
                      <span style={{ color: "var(--text-secondary)" }}>
                        {dict.phase3.depthBlurInvert}
                      </span>
                    </label>
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === "inpaint" && (
            <div className="flex flex-col gap-3.5">
              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-2 text-[12.5px] font-semibold">
                  <input
                    type="checkbox"
                    checked={enableInpaint}
                    onChange={(e) => {
                      const next = e.target.checked;
                      setEnableInpaint(next);
                      setStageMode(next ? "mask" : "compare");
                    }}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.gap.enableInpaint}</span>
                </label>
                {isOpenCvInpaint && (
                  <span
                    className="ui-radius-pill inline-flex shrink-0 items-center gap-1 border px-2 py-0.5 text-[10px] font-medium"
                    style={{
                      backgroundColor: "var(--ready-emerald-soft)",
                      borderColor: "color-mix(in srgb, var(--ready-emerald) 55%, transparent)",
                      color: "var(--ready-emerald)",
                    }}
                  >
                    <ShieldCheck className="h-3 w-3" />
                    {dict.studioLive.builtInReady}
                  </span>
                )}
              </div>

              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-muted)" }}>{dict.gap.inpaintMode}</span>
                <select
                  value={inpaintMode}
                  onChange={(e) =>
                    setInpaintMode(
                      e.target.value as "opencv_telea" | "opencv_ns" | "lama_ai"
                    )
                  }
                  className={fieldCls}
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <option value="opencv_telea">{dict.gap.inpaintTelea}</option>
                  <option value="opencv_ns">{dict.phase3.inpaintNs}</option>
                  <option value="lama_ai" disabled={!lamaModel?.installed}>
                    {dict.gap.inpaintLama}
                  </option>
                </select>
              </label>

              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-muted)" }}>
                  {dict.gap.inpaintRadius}: <strong className="font-mono-num">{inpaintRadius}px</strong>
                </span>
                <input
                  type="range"
                  min={1}
                  max={25}
                  value={inpaintRadius}
                  onChange={(e) => setInpaintRadius(Number(e.target.value))}
                  className="accent-[var(--accent)]"
                />
              </label>

              <label className="ui-radius-md flex cursor-pointer items-center justify-between gap-2 border p-2.5 text-[11.5px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                <span>{dict.studioLive.liveEraserToggle}</span>
                <input
                  type="checkbox"
                  checked={liveEraseEnabled}
                  onChange={(e) => setLiveEraseEnabled(e.target.checked)}
                  className="accent-[var(--ready-emerald)]"
                />
              </label>

              {lamaModel && (
                <div className="flex flex-wrap items-center gap-2">
                  {!lamaModel.installed && (
                    <Lock className="h-3.5 w-3.5" style={{ color: "var(--gate-amber)" }} />
                  )}
                  <ModelGatePill modelKey="lama_ai" compact />
                </div>
              )}

              {enableInpaint && (
                <button
                  type="button"
                  onClick={() => setStageMode(stageMode === "mask" ? "compare" : "mask")}
                  className="tactile-press ui-radius-md inline-flex h-8 items-center justify-center gap-1.5 border px-3 text-[12px] font-medium hover:border-[var(--accent)]"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-strong)",
                    color: "var(--text-primary)",
                  }}
                >
                  <Paintbrush className="h-3.5 w-3.5" style={{ color: "var(--danger-crimson)" }} />
                  <span>
                    {stageMode === "mask"
                      ? dict.desktop.stageCompare
                      : dict.desktop.stageMask}
                  </span>
                </button>
              )}

              <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                {dict.gap.maskHint}
              </p>
            </div>
          )}

          {activeJob?.status === "completed" && activeJob.result && (
            <div
              className="ui-radius-md mt-4 border p-2.5 text-[11.5px]"
              style={{
                backgroundColor: "var(--ready-emerald-soft)",
                borderColor: "var(--ready-emerald)",
                color: "var(--ready-emerald)",
              }}
            >
              {dict.batch.processedLabel}:{" "}
              <span className="font-mono-num font-semibold">
                {String(activeJob.result.processed ?? 0)}
              </span>
            </div>
          )}
        </div>

        <JobRunBar
          job={activeJob}
          disabled={
            !activeInput.trim() ||
            !outputDir.trim() ||
            (!enableBgRemove && !enableCanvasFit && !enableInpaint)
          }
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
