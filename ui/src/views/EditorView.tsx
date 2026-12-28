import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Eye, Plus, Save, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { EditorPipelineStep, EditorPreviewResponse } from "../api/types";
import { BeforeAfterCanvas } from "../components/common/BeforeAfterCanvas";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { PresetBar } from "../components/common/PresetBar";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

type EditorTab = "optical" | "geometry" | "sf" | "neuro" | "pipeline";
type SfChoice = "off" | "fft_match" | "control" | "lowpass" | "highpass" | "bandpass";

const SF_CHOICE_TO_MODE: Record<Exclude<SfChoice, "off">, number> = {
  fft_match: 0,
  control: 1,
  lowpass: 2,
  highpass: 3,
  bandpass: 4,
};

const PIPELINE_FILTER_OPTIONS = [
  { type: "lum", defaultParams: { val: 10 } },
  { type: "rms", defaultParams: { val: 1.2 } },
  { type: "sat", defaultParams: { val: 1.2 } },
  { type: "gamma", defaultParams: { val: 1.1 } },
  { type: "grayscale", defaultParams: {} },
  { type: "sf", defaultParams: { val: -10 } },
  { type: "noise", defaultParams: { type: "gaussian", intensity: 10 } },
  { type: "gabor", defaultParams: { theta: 0, freq: 0.15 } },
  { type: "dog", defaultParams: { sigma1: 1.0, sigma2: 2.0 } },
  { type: "csf", defaultParams: { peak: 4.0 } },
  { type: "chromatic", defaultParams: { temp: 6500 } },
  { type: "simultaneous", defaultParams: { radius: 10 } },
  { type: "weber", defaultParams: { i0: 10 } },
  { type: "michelson", defaultParams: { window: 10 } },
  { type: "lms", defaultParams: { channel: 0 } },
] as const;

function hexToRgbArray(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return [128, 128, 128];
  return [
    parseInt(clean.slice(0, 2), 16) || 0,
    parseInt(clean.slice(2, 4), 16) || 0,
    parseInt(clean.slice(4, 6), 16) || 0,
  ];
}

export const EditorView: React.FC = () => {
  const { jobs, trackJob, sidecarOnline, fileMode, pushNotification } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict } = useI18n();

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);
  const [activeTab, setActiveTab] = useState<EditorTab>("optical");

  // Optical
  const [doLum, setDoLum] = useState(true);
  const [autoLum, setAutoLum] = useState(true);
  const [lumVal, setLumVal] = useState(50);
  const [doRms, setDoRms] = useState(false);
  const [autoRms, setAutoRms] = useState(true);
  const [rmsVal, setRmsVal] = useState(15);
  const [doSat, setDoSat] = useState(false);
  const [satVal, setSatVal] = useState(1.0);
  const [doGamma, setDoGamma] = useState(false);
  const [gammaVal, setGammaVal] = useState(1.0);
  const [doGray, setDoGray] = useState(false);
  const [doRgb, setDoRgb] = useState(false);
  const [rVal, setRVal] = useState(0);
  const [gVal, setGVal] = useState(0);
  const [bVal, setBVal] = useState(0);
  const [doBlurSharpen, setDoBlurSharpen] = useState(false);
  const [blurSharpenVal, setBlurSharpenVal] = useState(0);

  // Geometry
  const [doPadding, setDoPadding] = useState(false);
  const [padW, setPadW] = useState(1024);
  const [padH, setPadH] = useState(1024);
  const [padColorHex, setPadColorHex] = useState("#808080");

  // SF / FFT
  const [sfChoice, setSfChoice] = useState<SfChoice>("off");
  const [sfScreenWPx, setSfScreenWPx] = useState(1920);
  const [sfScreenWCm, setSfScreenWCm] = useState(52.7);
  const [sfViewDistCm, setSfViewDistCm] = useState(57.0);
  const [sfLowCpd, setSfLowCpd] = useState(1.0);
  const [sfHighCpd, setSfHighCpd] = useState(4.0);
  const [sfOrder, setSfOrder] = useState(4);

  // Neuro
  const [doNoise, setDoNoise] = useState(false);
  const [noiseType, setNoiseType] = useState<"gaussian" | "salt_pepper">("gaussian");
  const [noiseIntensity, setNoiseIntensity] = useState(10);
  const [doGabor, setDoGabor] = useState(false);
  const [gaborTheta, setGaborTheta] = useState(0);
  const [gaborFreq, setGaborFreq] = useState(0.15);
  const [doDog, setDoDog] = useState(false);
  const [dogSigma1, setDogSigma1] = useState(1.0);
  const [dogSigma2, setDogSigma2] = useState(2.0);
  const [doCsf, setDoCsf] = useState(false);
  const [csfPeak, setCsfPeak] = useState(4.0);
  const [doChromatic, setDoChromatic] = useState(false);
  const [chromTemp, setChromTemp] = useState(6500);
  const [doSimultaneous, setDoSimultaneous] = useState(false);
  const [simRadius, setSimRadius] = useState(10);
  const [doWeber, setDoWeber] = useState(false);
  const [weberI0, setWeberI0] = useState(10.0);
  const [doMichelson, setDoMichelson] = useState(false);
  const [michelsonWindow, setMichelsonWindow] = useState(10);
  const [doLms, setDoLms] = useState(false);
  const [lmsChannel, setLmsChannel] = useState(0);

  // Pipeline Builder
  const [usePipeline, setUsePipeline] = useState(false);
  const [pipelineSteps, setPipelineSteps] = useState<EditorPipelineStep[]>([]);
  const [newStepType, setNewStepType] = useState<string>("lum");

  // Preview / Job
  const [autoPreview, setAutoPreview] = useState(true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [sampleImage, setSampleImage] = useState("");
  const [preview, setPreview] = useState<EditorPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [savingSingle, setSavingSingle] = useState(false);
  const autoTimerRef = useRef<number | null>(null);
  const reqIdRef = useRef(0);

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const activeInput = fileMode === "single" ? singleFile : inputDir;

  const computedPpd = useMemo(() => {
    if (sfScreenWPx <= 0 || sfScreenWCm <= 0 || sfViewDistCm <= 0) return 0;
    const deg = (2 * Math.atan(sfScreenWCm / (2 * sfViewDistCm)) * 180) / Math.PI;
    return deg > 0 ? sfScreenWPx / deg : 0;
  }, [sfScreenWPx, sfScreenWCm, sfViewDistCm]);

  const getCurrentParams = useCallback(
    () => ({
      do_lum: doLum,
      auto_lum: autoLum,
      lum_val: lumVal,
      do_rms: doRms,
      auto_rms: autoRms,
      rms_val: rmsVal,
      do_sat: doSat,
      sat_val: satVal,
      do_rgb: doRgb,
      r_val: rVal,
      g_val: gVal,
      b_val: bVal,
      do_gamma: doGamma,
      gamma_val: gammaVal,
      do_grayscale: doGray,
      do_blur_sharpen: doBlurSharpen,
      blur_sharpen_val: blurSharpenVal,
      do_padding: doPadding,
      pad_width: padW,
      pad_height: padH,
      pad_color: hexToRgbArray(padColorHex),
      do_sf: sfChoice !== "off",
      sf_batch_mode: sfChoice === "off" ? 0 : SF_CHOICE_TO_MODE[sfChoice],
      sf_screen_w_px: sfScreenWPx,
      sf_screen_w_cm: sfScreenWCm,
      sf_view_dist_cm: sfViewDistCm,
      sf_ppd: computedPpd || 30,
      sf_low_cpd: sfLowCpd,
      sf_high_cpd: sfHighCpd,
      sf_cutoff_cpd: sfLowCpd,
      sf_cutoff_high_cpd: sfHighCpd,
      sf_order: sfOrder,
      do_noise: doNoise,
      noise_type: noiseType,
      noise_intensity: noiseIntensity,
      do_gabor: doGabor,
      gabor_theta: gaborTheta,
      gabor_freq: gaborFreq,
      do_dog: doDog,
      dog_sigma1: dogSigma1,
      dog_sigma2: dogSigma2,
      do_csf: doCsf,
      csf_peak: csfPeak,
      do_weber: doWeber,
      weber_i0: weberI0,
      do_michelson: doMichelson,
      michelson_window: michelsonWindow,
      do_chromatic: doChromatic,
      chrom_temp: chromTemp,
      do_simultaneous: doSimultaneous,
      sim_radius: simRadius,
      do_lms: doLms,
      lms_channel: lmsChannel,
      use_pipeline: usePipeline,
      pipeline_steps: pipelineSteps,
    }),
    [
      doLum, autoLum, lumVal, doRms, autoRms, rmsVal, doSat, satVal,
      doRgb, rVal, gVal, bVal, doGamma, gammaVal, doGray,
      doBlurSharpen, blurSharpenVal, doPadding, padW, padH, padColorHex,
      sfChoice, sfScreenWPx, sfScreenWCm, sfViewDistCm, computedPpd,
      sfLowCpd, sfHighCpd, sfOrder, doNoise, noiseType, noiseIntensity,
      doGabor, gaborTheta, gaborFreq, doDog, dogSigma1, dogSigma2,
      doCsf, csfPeak, doWeber, weberI0, doMichelson, michelsonWindow,
      doChromatic, chromTemp, doSimultaneous, simRadius, doLms, lmsChannel,
      usePipeline, pipelineSteps,
    ]
  );

  const applyPreset = (p: Record<string, unknown>) => {
    if (typeof p.do_lum === "boolean") setDoLum(p.do_lum);
    if (typeof p.auto_lum === "boolean") setAutoLum(p.auto_lum);
    if (typeof p.lum_val === "number") setLumVal(p.lum_val);
    if (typeof p.do_rms === "boolean") setDoRms(p.do_rms);
    if (typeof p.auto_rms === "boolean") setAutoRms(p.auto_rms);
    if (typeof p.rms_val === "number") setRmsVal(p.rms_val);
    if (typeof p.do_sat === "boolean") setDoSat(p.do_sat);
    if (typeof p.sat_val === "number") setSatVal(p.sat_val);
    if (typeof p.do_rgb === "boolean") setDoRgb(p.do_rgb);
    if (typeof p.r_val === "number") setRVal(p.r_val);
    if (typeof p.g_val === "number") setGVal(p.g_val);
    if (typeof p.b_val === "number") setBVal(p.b_val);
    if (typeof p.do_gamma === "boolean") setDoGamma(p.do_gamma);
    if (typeof p.gamma_val === "number") setGammaVal(p.gamma_val);
    if (typeof p.do_grayscale === "boolean") setDoGray(p.do_grayscale);
    if (typeof p.do_blur_sharpen === "boolean") setDoBlurSharpen(p.do_blur_sharpen);
    if (typeof p.blur_sharpen_val === "number") setBlurSharpenVal(p.blur_sharpen_val);
    if (typeof p.do_padding === "boolean") setDoPadding(p.do_padding);
    if (typeof p.pad_width === "number") setPadW(p.pad_width);
    if (typeof p.pad_height === "number") setPadH(p.pad_height);
    if (typeof p.do_noise === "boolean") setDoNoise(p.do_noise);
    if (p.noise_type === "gaussian" || p.noise_type === "salt_pepper") setNoiseType(p.noise_type);
    if (typeof p.noise_intensity === "number") setNoiseIntensity(p.noise_intensity);
    if (typeof p.do_gabor === "boolean") setDoGabor(p.do_gabor);
    if (typeof p.gabor_theta === "number") setGaborTheta(p.gabor_theta);
    if (typeof p.gabor_freq === "number") setGaborFreq(p.gabor_freq);
    if (typeof p.do_dog === "boolean") setDoDog(p.do_dog);
    if (typeof p.dog_sigma1 === "number") setDogSigma1(p.dog_sigma1);
    if (typeof p.dog_sigma2 === "number") setDogSigma2(p.dog_sigma2);
    if (typeof p.do_csf === "boolean") setDoCsf(p.do_csf);
    if (typeof p.csf_peak === "number") setCsfPeak(p.csf_peak);
    if (typeof p.do_weber === "boolean") setDoWeber(p.do_weber);
    if (typeof p.weber_i0 === "number") setWeberI0(p.weber_i0);
    if (typeof p.do_michelson === "boolean") setDoMichelson(p.do_michelson);
    if (typeof p.michelson_window === "number") setMichelsonWindow(p.michelson_window);
    if (typeof p.do_chromatic === "boolean") setDoChromatic(p.do_chromatic);
    if (typeof p.chrom_temp === "number") setChromTemp(p.chrom_temp);
    if (typeof p.do_simultaneous === "boolean") setDoSimultaneous(p.do_simultaneous);
    if (typeof p.sim_radius === "number") setSimRadius(p.sim_radius);
    if (typeof p.do_lms === "boolean") setDoLms(p.do_lms);
    if (typeof p.lms_channel === "number") setLmsChannel(p.lms_channel);
    if (typeof p.use_pipeline === "boolean") setUsePipeline(p.use_pipeline);
    if (Array.isArray(p.pipeline_steps)) setPipelineSteps(p.pipeline_steps as EditorPipelineStep[]);
  };

  const canPreview =
    sidecarOnline &&
    !previewing &&
    (fileMode === "single"
      ? Boolean(singleFile.trim())
      : Boolean(sampleImage.trim() || inputDir.trim()));

  const handlePreview = useCallback(async () => {
    const myId = ++reqIdRef.current;
    setErrMsg(null);
    setPreviewing(true);
    try {
      const res = await api.previewEditor({
        image_path:
          fileMode === "single"
            ? singleFile.trim() || undefined
            : sampleImage.trim() || undefined,
        input_dir: fileMode === "batch" ? inputDir.trim() || undefined : undefined,
        ...getCurrentParams(),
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
  }, [fileMode, singleFile, sampleImage, inputDir, getCurrentParams]);

  // Debounced instant auto-preview (220ms) when enabled and an image source is present
  useEffect(() => {
    if (!autoPreview || !sidecarOnline) return;
    const hasSource =
      fileMode === "single"
        ? Boolean(singleFile.trim())
        : Boolean(sampleImage.trim() || inputDir.trim());
    if (!hasSource) return;

    if (autoTimerRef.current !== null) {
      window.clearTimeout(autoTimerRef.current);
    }
    autoTimerRef.current = window.setTimeout(() => {
      void handlePreview();
    }, 220);
    return () => {
      if (autoTimerRef.current !== null) {
        window.clearTimeout(autoTimerRef.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPreview, sidecarOnline, fileMode, singleFile, sampleImage, inputDir, getCurrentParams]);

  const handleSaveSingle = async () => {
    const imgPath =
      fileMode === "single"
        ? singleFile.trim()
        : sampleImage.trim() || preview?.source_file || "";
    if (!imgPath || !outputDir.trim()) return;
    setErrMsg(null);
    setSavingSingle(true);
    try {
      const res = await api.saveEditorSingle({
        image_path: imgPath,
        output_dir: outputDir.trim(),
        ...getCurrentParams(),
      });
      pushNotification({
        level: "success",
        title: dict.phase3.saveSingleBtn,
        message: res.output_path,
        outputDir: res.output_dir,
      });
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingSingle(false);
    }
  };

  const handleRun = async () => {
    setErrMsg(null);
    try {
      const res = await api.runEditor({
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        ...getCurrentParams(),
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "editor", dict.panels.editor);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const addPipelineStep = () => {
    const tpl = PIPELINE_FILTER_OPTIONS.find((o) => o.type === newStepType);
    if (!tpl) return;
    setPipelineSteps((prev) => [
      ...prev,
      { type: tpl.type, params: { ...tpl.defaultParams } },
    ]);
  };

  const movePipelineStep = (idx: number, dir: -1 | 1) => {
    setPipelineSteps((prev) => {
      const target = idx + dir;
      if (target < 0 || target >= prev.length) return prev;
      const next = [...prev];
      const a = next[idx];
      const b = next[target];
      if (!a || !b) return prev;
      next[idx] = b;
      next[target] = a;
      return next;
    });
  };

  const numCls =
    "font-mono-num h-7 w-full border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none";

  const tabs: { id: EditorTab; label: string }[] = [
    { id: "optical", label: dict.desktop.editorTabOptical },
    { id: "geometry", label: dict.desktop.editorTabGeometry },
    { id: "sf", label: dict.desktop.editorTabSf },
    { id: "neuro", label: dict.desktop.editorTabNeuro },
    { id: "pipeline", label: dict.phase3.tabPipeline },
  ];

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Left / Center Fixed Optical Stage */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <div
          className="glass-shell flex shrink-0 flex-col gap-2.5 border-b px-4 py-2.5"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <h2 className="font-display text-[16px] font-semibold">
                {dict.panels.editor}
              </h2>
              <label className="flex cursor-pointer items-center gap-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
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
              toolKey="editor"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[180px] flex-1">
              <FolderPathField
                label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
                value={activeInput}
                onChange={fileMode === "single" ? setSingleFile : setInputDir}
                mode={fileMode === "single" ? "file" : "dir"}
                inspect
              />
            </div>
            <div className="min-w-[180px] flex-1">
              <FolderPathField
                label={dict.batch.outputFolder}
                value={outputDir}
                onChange={setOutputDir}
              />
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                disabled={!canPreview}
                onClick={() => void handlePreview()}
                className="tactile-press ui-radius-md inline-flex h-8 shrink-0 items-center justify-center gap-1.5 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--accent)",
                  color: "var(--text-primary)",
                }}
              >
                <Eye className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                <span>{previewing ? dict.preview.rendering : dict.preview.renderBtn}</span>
              </button>
              <button
                type="button"
                disabled={
                  savingSingle ||
                  !sidecarOnline ||
                  !outputDir.trim() ||
                  !(
                    (fileMode === "single" && singleFile.trim()) ||
                    sampleImage.trim() ||
                    preview?.source_file
                  )
                }
                onClick={() => void handleSaveSingle()}
                title={dict.phase3.saveSingleBtn}
                className="tactile-press ui-radius-md inline-flex h-8 shrink-0 items-center justify-center gap-1.5 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
                style={{
                  backgroundColor: "var(--bg-canvas)",
                  borderColor: "var(--border-strong)",
                }}
              >
                <Save className="h-3.5 w-3.5" style={{ color: "var(--ready-emerald)" }} />
                <span className="hidden 2xl:inline">{dict.phase3.saveSingleBtn}</span>
              </button>
            </div>
          </div>
        </div>

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-3">
          <BeforeAfterCanvas
            fillHeight
            beforeUrl={preview?.before_data_url ?? null}
            afterUrl={preview?.after_data_url ?? null}
            sourceFile={preview?.source_file}
            dimensionsLabel={preview ? `${preview.width}×${preview.height}` : undefined}
            batchJob={activeJob}
            telemetry={
              preview ? (
                <>
                  <span style={{ color: "var(--text-secondary)" }}>
                    L* {preview.before_stats.mean_l_star.toFixed(1)} →{" "}
                    <strong style={{ color: "var(--text-primary)" }}>
                      {preview.after_stats.mean_l_star.toFixed(1)}
                    </strong>
                  </span>
                  <span style={{ color: "var(--text-secondary)" }}>
                    RMS {preview.before_stats.rms_contrast.toFixed(3)} →{" "}
                    <strong style={{ color: "var(--text-primary)" }}>
                      {preview.after_stats.rms_contrast.toFixed(3)}
                    </strong>
                  </span>
                </>
              ) : undefined
            }
          />
        </div>
      </div>

      {/* Right Fixed-Width Tabbed Inspector */}
      <aside
        className="glass-shell flex w-[372px] shrink-0 flex-col overflow-hidden border-l"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div
          className="shrink-0 border-b p-1.5"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <KineticTabs<EditorTab>
            layoutId="editor-inspector-tabs"
            size="sm"
            fullWidth
            value={activeTab}
            onChange={setActiveTab}
            items={tabs.map((t) => ({ id: t.id, label: t.label }))}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-4 text-[12px]">
          {activeTab === "optical" && (
            <div className="flex flex-col gap-3">
              {/* Luminance */}
              <div className="flex flex-col gap-2 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 font-medium">
                    <input type="checkbox" checked={doLum} onChange={(e) => setDoLum(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>CIE L*</span>
                  </label>
                  <label className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                    <input type="checkbox" disabled={!doLum} checked={autoLum} onChange={(e) => setAutoLum(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.autoLum}</span>
                  </label>
                </div>
                {!autoLum && (
                  <input type="number" disabled={!doLum} value={lumVal} onChange={(e) => setLumVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                )}
              </div>

              {/* RMS */}
              <div className="flex flex-col gap-2 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 font-medium">
                    <input type="checkbox" checked={doRms} onChange={(e) => setDoRms(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.phase3.metricLabels.rms_contrast}</span>
                  </label>
                  <label className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                    <input type="checkbox" disabled={!doRms} checked={autoRms} onChange={(e) => setAutoRms(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.autoRms}</span>
                  </label>
                </div>
                {!autoRms && (
                  <input type="number" disabled={!doRms} value={rmsVal} onChange={(e) => setRmsVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                )}
              </div>

              {/* Blur / Sharpen */}
              <div className="flex flex-col gap-2 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center justify-between">
                  <label className="flex items-center gap-2 font-medium">
                    <input type="checkbox" checked={doBlurSharpen} onChange={(e) => setDoBlurSharpen(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.phase3.blurSharpen}</span>
                  </label>
                  <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                    {blurSharpenVal}
                  </span>
                </div>
                <input
                  type="range"
                  min={-50}
                  max={50}
                  disabled={!doBlurSharpen}
                  value={blurSharpenVal}
                  onChange={(e) => setBlurSharpenVal(Number(e.target.value))}
                  className="accent-[var(--accent)] disabled:opacity-40"
                />
              </div>

              {/* Saturation & Gamma */}
              <div className="grid grid-cols-2 gap-3 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <label className="flex flex-col gap-1">
                  <span className="flex items-center gap-1.5">
                    <input type="checkbox" checked={doSat} onChange={(e) => setDoSat(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.saturation}</span>
                  </span>
                  <input type="number" step="0.1" disabled={!doSat} value={satVal} onChange={(e) => setSatVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="flex items-center gap-1.5">
                    <input type="checkbox" checked={doGamma} onChange={(e) => setDoGamma(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.gamma}</span>
                  </span>
                  <input type="number" step="0.1" min="0.1" disabled={!doGamma} value={gammaVal} onChange={(e) => setGammaVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
              </div>

              <label className="flex items-center gap-2 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <input type="checkbox" checked={doGray} onChange={(e) => setDoGray(e.target.checked)} className="accent-[var(--accent)]" />
                <span>{dict.batch.grayscale}</span>
              </label>

              {/* RGB Offsets */}
              <div className="flex flex-col gap-2">
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doRgb} onChange={(e) => setDoRgb(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.gap.rgbOffsets}</span>
                </label>
                <div className="grid grid-cols-3 gap-2 text-[11px]">
                  <label className="flex flex-col gap-1">
                    <span style={{ color: "var(--text-muted)" }}>R</span>
                    <input type="number" disabled={!doRgb} value={rVal} onChange={(e) => setRVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span style={{ color: "var(--text-muted)" }}>G</span>
                    <input type="number" disabled={!doRgb} value={gVal} onChange={(e) => setGVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span style={{ color: "var(--text-muted)" }}>B</span>
                    <input type="number" disabled={!doRgb} value={bVal} onChange={(e) => setBVal(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                </div>
              </div>
            </div>
          )}

          {activeTab === "geometry" && (
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-2.5 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doPadding} onChange={(e) => setDoPadding(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.gap.padding}</span>
                </label>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <label className="flex flex-col gap-1">
                    <span style={{ color: "var(--text-muted)" }}>{dict.gap.padWidth}</span>
                    <input type="number" min={16} disabled={!doPadding} value={padW} onChange={(e) => setPadW(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span style={{ color: "var(--text-muted)" }}>{dict.gap.padHeight}</span>
                    <input type="number" min={16} disabled={!doPadding} value={padH} onChange={(e) => setPadH(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                </div>
                <label className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-muted)" }}>{dict.phase3.padColor}</span>
                  <input
                    type="color"
                    disabled={!doPadding}
                    value={padColorHex}
                    onChange={(e) => setPadColorHex(e.target.value)}
                    className="h-7 w-20 border bg-transparent p-0.5"
                    style={{ borderColor: "var(--border-hairline)" }}
                  />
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
          )}

          {activeTab === "sf" && (
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1">
                <span style={{ color: "var(--text-secondary)" }}>{dict.batch.sfMode}</span>
                <select
                  value={sfChoice}
                  onChange={(e) => setSfChoice(e.target.value as SfChoice)}
                  className="h-8 border bg-[var(--bg-canvas)] px-2 text-[12px]"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <option value="off">{dict.batch.sfOff}</option>
                  <option value="fft_match">{dict.phase3.sfMatchBatch}</option>
                  <option value="control">{dict.batch.sfControl}</option>
                  <option value="lowpass">{dict.batch.sfLowpass}</option>
                  <option value="highpass">{dict.batch.sfHighpass}</option>
                  <option value="bandpass">{dict.batch.sfBandpass}</option>
                </select>
              </label>

              {(sfChoice === "control" || sfChoice === "lowpass" || sfChoice === "highpass" || sfChoice === "bandpass") && (
                <>
                  <div className="grid grid-cols-3 gap-2 text-[11px]">
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.phase3.screenWidthPx}</span>
                      <input type="number" min={100} value={sfScreenWPx} onChange={(e) => setSfScreenWPx(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.phase3.screenWidthCm}</span>
                      <input type="number" step="0.1" min={1} value={sfScreenWCm} onChange={(e) => setSfScreenWCm(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.phase3.viewDistCm}</span>
                      <input type="number" step="1" min={5} value={sfViewDistCm} onChange={(e) => setSfViewDistCm(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                  </div>

                  <div className="flex items-center justify-between border px-2.5 py-1.5 text-[11.5px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                    <span style={{ color: "var(--text-muted)" }}>{dict.phase3.computedPpd}</span>
                    <span className="font-mono-num font-semibold" style={{ color: "var(--accent)" }}>
                      {computedPpd.toFixed(2)} px/°
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-[11px]">
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.batch.lowCpd}</span>
                      <input type="number" step="0.5" min={0.1} value={sfLowCpd} onChange={(e) => setSfLowCpd(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.batch.highCpd}</span>
                      <input type="number" step="0.5" min={0.5} value={sfHighCpd} onChange={(e) => setSfHighCpd(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span style={{ color: "var(--text-muted)" }}>{dict.phase3.sfOrder}</span>
                      <input type="number" min={1} max={8} value={sfOrder} onChange={(e) => setSfOrder(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                    </label>
                  </div>
                </>
              )}
            </div>
          )}

          {activeTab === "neuro" && (
            <div className="flex flex-col gap-2">
              <div className="text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>
                {dict.batch.scienceStack}
              </div>

              {/* Noise */}
              <div className="border p-2.5" style={{ backgroundColor: doNoise ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doNoise ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doNoise} onChange={(e) => setDoNoise(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.batch.noise}</span>
                </label>
                {doNoise && (
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                    <select value={noiseType} onChange={(e) => setNoiseType(e.target.value as "gaussian" | "salt_pepper")} className={numCls} style={{ borderColor: "var(--border-hairline)" }}>
                      <option value="gaussian">{dict.phase3.noiseGaussian}</option>
                      <option value="salt_pepper">{dict.phase3.noiseSaltPepper}</option>
                    </select>
                    <input type="number" min={0} max={100} value={noiseIntensity} onChange={(e) => setNoiseIntensity(Number(e.target.value))} title={dict.phase3.noiseIntensity} className={numCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </div>
                )}
              </div>

              {/* Gabor */}
              <div className="border p-2.5" style={{ backgroundColor: doGabor ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doGabor ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doGabor} onChange={(e) => setDoGabor(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.batch.gabor}</span>
                </label>
                {doGabor && (
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                    <label className="flex flex-col gap-0.5"><span style={{ color: "var(--text-muted)" }}>{dict.phase3.gaborTheta}</span><input type="number" value={gaborTheta} onChange={(e) => setGaborTheta(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} /></label>
                    <label className="flex flex-col gap-0.5"><span style={{ color: "var(--text-muted)" }}>{dict.phase3.gaborFreq}</span><input type="number" step="0.01" value={gaborFreq} onChange={(e) => setGaborFreq(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} /></label>
                  </div>
                )}
              </div>

              {/* DoG */}
              <div className="border p-2.5" style={{ backgroundColor: doDog ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doDog ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doDog} onChange={(e) => setDoDog(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.batch.dog}</span>
                </label>
                {doDog && (
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                    <label className="flex flex-col gap-0.5"><span style={{ color: "var(--text-muted)" }}>{dict.phase3.dogSigma1}</span><input type="number" step="0.1" value={dogSigma1} onChange={(e) => setDogSigma1(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} /></label>
                    <label className="flex flex-col gap-0.5"><span style={{ color: "var(--text-muted)" }}>{dict.phase3.dogSigma2}</span><input type="number" step="0.1" value={dogSigma2} onChange={(e) => setDogSigma2(Number(e.target.value))} className={numCls} style={{ borderColor: "var(--border-hairline)" }} /></label>
                  </div>
                )}
              </div>

              {/* CSF */}
              <div className="border p-2.5" style={{ backgroundColor: doCsf ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doCsf ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center justify-between gap-2 font-medium">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={doCsf} onChange={(e) => setDoCsf(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.csf}</span>
                  </span>
                  {doCsf && <input type="number" step="0.5" value={csfPeak} onChange={(e) => setCsfPeak(Number(e.target.value))} className="font-mono-num h-7 w-16 border bg-[var(--bg-canvas)] px-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }} />}
                </label>
              </div>

              {/* Chromatic */}
              <div className="border p-2.5" style={{ backgroundColor: doChromatic ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doChromatic ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center justify-between gap-2 font-medium">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={doChromatic} onChange={(e) => setDoChromatic(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.chromatic}</span>
                  </span>
                  {doChromatic && <input type="number" step="100" min={1700} max={25000} value={chromTemp} onChange={(e) => setChromTemp(Number(e.target.value))} className="font-mono-num h-7 w-20 border bg-[var(--bg-canvas)] px-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }} />}
                </label>
              </div>

              {/* Simultaneous */}
              <div className="border p-2.5" style={{ backgroundColor: doSimultaneous ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doSimultaneous ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center justify-between gap-2 font-medium">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={doSimultaneous} onChange={(e) => setDoSimultaneous(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.batch.simultaneous}</span>
                  </span>
                  {doSimultaneous && <input type="number" min={1} max={100} value={simRadius} onChange={(e) => setSimRadius(Number(e.target.value))} className="font-mono-num h-7 w-16 border bg-[var(--bg-canvas)] px-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }} />}
                </label>
              </div>

              {/* Weber */}
              <div className="border p-2.5" style={{ backgroundColor: doWeber ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doWeber ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center justify-between gap-2 font-medium">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={doWeber} onChange={(e) => setDoWeber(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.gap.weber}</span>
                  </span>
                  {doWeber && <input type="number" step="1" min={0.1} value={weberI0} onChange={(e) => setWeberI0(Number(e.target.value))} className="font-mono-num h-7 w-16 border bg-[var(--bg-canvas)] px-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }} />}
                </label>
              </div>

              {/* Michelson */}
              <div className="border p-2.5" style={{ backgroundColor: doMichelson ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doMichelson ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center justify-between gap-2 font-medium">
                  <span className="flex items-center gap-2">
                    <input type="checkbox" checked={doMichelson} onChange={(e) => setDoMichelson(e.target.checked)} className="accent-[var(--accent)]" />
                    <span>{dict.gap.michelson}</span>
                  </span>
                  {doMichelson && <input type="number" min={3} max={99} value={michelsonWindow} onChange={(e) => setMichelsonWindow(Number(e.target.value))} className="font-mono-num h-7 w-16 border bg-[var(--bg-canvas)] px-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }} />}
                </label>
              </div>

              {/* LMS */}
              <div className="border p-2.5" style={{ backgroundColor: doLms ? "var(--bg-elevated)" : "var(--bg-canvas)", borderColor: doLms ? "var(--accent)" : "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 font-medium">
                  <input type="checkbox" checked={doLms} onChange={(e) => setDoLms(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.gap.lmsOpponent}</span>
                </label>
                {doLms && (
                  <select value={lmsChannel} onChange={(e) => setLmsChannel(Number(e.target.value))} className="mt-2 h-7 w-full border bg-[var(--bg-canvas)] px-2 text-[11.5px]" style={{ borderColor: "var(--border-hairline)" }}>
                    <option value={0}>L − M (Red–Green)</option>
                    <option value={1}>S − (L+M)/2 (Blue–Yellow)</option>
                    <option value={2}>Magnitude</option>
                  </select>
                )}
              </div>
            </div>
          )}

          {activeTab === "pipeline" && (
            <div className="flex flex-col gap-3">
              <label className="flex items-center gap-2 font-semibold">
                <input
                  type="checkbox"
                  checked={usePipeline}
                  onChange={(e) => setUsePipeline(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                <span>{dict.phase3.usePipeline}</span>
              </label>

              <div className="flex gap-1.5">
                <select
                  value={newStepType}
                  onChange={(e) => setNewStepType(e.target.value)}
                  className="h-8 flex-1 border bg-[var(--bg-canvas)] px-2 text-[12px]"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  {PIPELINE_FILTER_OPTIONS.map((o) => (
                    <option key={o.type} value={o.type}>
                      {o.type}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={addPipelineStep}
                  className="inline-flex h-8 items-center gap-1 border px-2.5 text-[11.5px] font-medium"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-strong)",
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>{dict.phase3.addFilterStep}</span>
                </button>
              </div>

              {pipelineSteps.length === 0 ? (
                <div className="border p-4 text-center text-[11.5px]" style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}>
                  {dict.phase3.pipelineEmpty}
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  {pipelineSteps.map((step, idx) => (
                    <div
                      key={`${step.type}-${idx}`}
                      className="flex flex-col gap-1.5 border p-2.5"
                      style={{
                        backgroundColor: "var(--bg-canvas)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono-num text-[11.5px] font-semibold">
                          #{idx + 1} · {step.type}
                        </span>
                        <div className="flex items-center gap-1">
                          <button type="button" onClick={() => movePipelineStep(idx, -1)} className="p-0.5 hover:opacity-75"><ArrowUp className="h-3 w-3" /></button>
                          <button type="button" onClick={() => movePipelineStep(idx, 1)} className="p-0.5 hover:opacity-75"><ArrowDown className="h-3 w-3" /></button>
                          <button
                            type="button"
                            onClick={() => setPipelineSteps((prev) => prev.filter((_, i) => i !== idx))}
                            className="p-0.5 hover:opacity-75"
                            style={{ color: "var(--danger-crimson)" }}
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                      {Object.keys(step.params).length > 0 && (
                        <div className="flex flex-wrap gap-2 text-[11px]">
                          {Object.entries(step.params).map(([pk, pv]) => (
                            <label key={pk} className="flex items-center gap-1">
                              <span style={{ color: "var(--text-muted)" }}>{pk}:</span>
                              <input
                                value={String(pv)}
                                onChange={(e) => {
                                  const raw = e.target.value;
                                  const asNum = Number(raw);
                                  const nextVal = raw !== "" && Number.isFinite(asNum) ? asNum : raw;
                                  setPipelineSteps((prev) =>
                                    prev.map((s, i) =>
                                      i === idx
                                        ? { ...s, params: { ...s.params, [pk]: nextVal } }
                                        : s
                                    )
                                  );
                                }}
                                className="font-mono-num h-6 w-16 border bg-[var(--bg-surface)] px-1 text-[11px] outline-none"
                                style={{ borderColor: "var(--border-hairline)" }}
                              />
                            </label>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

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
              <div
                className="font-mono-num selectable mt-1 break-all text-[10.5px]"
                style={{ color: "var(--text-secondary)" }}
              >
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
