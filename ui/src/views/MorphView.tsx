import React, { useCallback, useEffect, useRef, useState } from "react";
import { Crosshair, Eye, Pause, Play, RotateCcw, Sparkles, Undo2 } from "lucide-react";
import { api } from "../api/client";
import type { MorphLandmarksResponse } from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { PresetBar } from "../components/common/PresetBar";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

const RESOLUTION_PRESETS: { labelKey?: string; label: string; w: number; h: number }[] = [
  { labelKey: "resOriginal", label: "Original", w: 0, h: 0 },
  { label: "512 × 512", w: 512, h: 512 },
  { label: "720 × 720", w: 720, h: 720 },
  { label: "1024 × 1024", w: 1024, h: 1024 },
  { label: "1280 × 720 (HD)", w: 1280, h: 720 },
  { label: "1920 × 1080 (FHD)", w: 1920, h: 1080 },
];

export const MorphView: React.FC = () => {
  const { jobs, trackJob, sidecarOnline } = useWorkbench();
  const { defaultOutput } = useDefaultFolders();
  const { dict } = useI18n();

  const [sourceA, setSourceA] = useState("");
  const [sourceB, setSourceB] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultOutput]);

  const [mode, setMode] = useState<"static" | "dynamic">("static");
  const [stage, setStage] = useState<"preview" | "landmarks">("preview");
  const [engine, setEngine] = useState<"auto" | "grid" | "contour" | "opencv" | "mediapipe" | "dlib">("auto");
  const [align, setAlign] = useState(false);
  const [fitMode, setFitMode] = useState<"match_a" | "match_b" | "contain_pad" | "cover_crop">("match_a");
  const [resIdx, setResIdx] = useState(0);
  const [easing, setEasing] = useState<"linear" | "sigmoid" | "ease-in" | "ease-out">("linear");
  const [usePoisson, setUsePoisson] = useState(false);

  // Static params
  const [steps, setSteps] = useState(5);

  // Dynamic params
  const [dynFormat, setDynFormat] = useState<"mp4" | "gif">("mp4");
  const [fps, setFps] = useState(25);
  const [durationMs, setDurationMs] = useState(1000);
  const [pingPong, setPingPong] = useState(false);
  const [gifLoop, setGifLoop] = useState(0);

  // Live preview state
  const [alpha, setAlpha] = useState(0.5);
  const [playing, setPlaying] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewErr, setPreviewErr] = useState<string | null>(null);

  // Landmarks editor state
  const [lmData, setLmData] = useState<MorphLandmarksResponse | null>(null);
  const [ptsA, setPtsA] = useState<[number, number][]>([]);
  const [ptsB, setPtsB] = useState<[number, number][]>([]);
  const [manualActive, setManualActive] = useState(false);
  const [detecting, setDetecting] = useState(false);
  const [dragging, setDragging] = useState<{ side: "a" | "b"; idx: number } | null>(null);
  const svgARef = useRef<SVGSVGElement | null>(null);
  const svgBRef = useRef<SVGSVGElement | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const selectedRes = RESOLUTION_PRESETS[resIdx] ?? RESOLUTION_PRESETS[0]!;
  const hasSources = Boolean(sourceA.trim() && sourceB.trim());

  const getCurrentParams = () => ({
    mode,
    output_format: mode === "static" ? "png" : dynFormat,
    steps,
    fps,
    duration_ms: durationMs,
    ping_pong: pingPong,
    gif_loop: gifLoop,
    engine,
    align,
    fit_mode: fitMode,
    easing,
    use_poisson: usePoisson,
    target_width: selectedRes.w,
    target_height: selectedRes.h,
  });

  const applyPreset = (p: Record<string, unknown>) => {
    if (p.mode === "static" || p.mode === "dynamic") setMode(p.mode);
    if (p.output_format === "mp4" || p.output_format === "gif") setDynFormat(p.output_format);
    if (typeof p.steps === "number") setSteps(p.steps);
    if (typeof p.fps === "number") setFps(p.fps);
    if (typeof p.duration_ms === "number") setDurationMs(p.duration_ms);
    if (typeof p.ping_pong === "boolean") setPingPong(p.ping_pong);
    if (typeof p.gif_loop === "number") setGifLoop(p.gif_loop);
    if (
      p.engine === "auto" ||
      p.engine === "grid" ||
      p.engine === "contour" ||
      p.engine === "opencv" ||
      p.engine === "mediapipe" ||
      p.engine === "dlib"
    ) {
      setEngine(p.engine);
    }
    if (typeof p.align === "boolean") setAlign(p.align);
    if (
      p.fit_mode === "match_a" ||
      p.fit_mode === "match_b" ||
      p.fit_mode === "contain_pad" ||
      p.fit_mode === "cover_crop"
    ) {
      setFitMode(p.fit_mode);
    }
    if (
      p.easing === "linear" ||
      p.easing === "sigmoid" ||
      p.easing === "ease-in" ||
      p.easing === "ease-out"
    ) {
      setEasing(p.easing);
    }
    if (typeof p.use_poisson === "boolean") setUsePoisson(p.use_poisson);
    if (typeof p.target_width === "number" && typeof p.target_height === "number") {
      const idx = RESOLUTION_PRESETS.findIndex((r) => r.w === p.target_width && r.h === p.target_height);
      if (idx >= 0) setResIdx(idx);
    }
  };

  const fetchPreview = useCallback(
    async (nextAlpha: number) => {
      if (!sourceA.trim() || !sourceB.trim() || !sidecarOnline) return;
      setPreviewLoading(true);
      setPreviewErr(null);
      try {
        const res = await api.previewMorph({
          source_a: sourceA.trim(),
          source_b: sourceB.trim(),
          alpha: nextAlpha,
          easing,
          engine,
          align,
          fit_mode: fitMode,
          use_poisson: usePoisson,
          max_edge: 480,
          manual_points_a: manualActive && ptsA.length >= 3 ? ptsA : undefined,
          manual_points_b: manualActive && ptsB.length >= 3 ? ptsB : undefined,
          manual_points_space:
            manualActive && lmData ? [lmData.width, lmData.height] : undefined,
        });
        setPreviewUrl(res.frame_data_url);
      } catch (e) {
        setPreviewErr(e instanceof Error ? e.message : String(e));
      } finally {
        setPreviewLoading(false);
      }
    },
    [sourceA, sourceB, sidecarOnline, easing, engine, align, fitMode, usePoisson, manualActive, ptsA, ptsB, lmData]
  );

  // Debounced preview when scrubbing alpha or changing optical parameters
  useEffect(() => {
    if (!hasSources || stage !== "preview" || !sidecarOnline) return;
    const timer = window.setTimeout(() => {
      void fetchPreview(alpha);
    }, playing ? 60 : 280);
    return () => window.clearTimeout(timer);
  }, [alpha, hasSources, stage, sidecarOnline, playing, fetchPreview]);

  // Playback loop stepping alpha cleanly
  useEffect(() => {
    if (!playing || !hasSources) return;
    const id = window.setInterval(() => {
      setAlpha((prev) => {
        const next = Number((prev + 0.1).toFixed(2));
        return next > 1.0 ? 0.0 : next;
      });
    }, 320);
    return () => window.clearInterval(id);
  }, [playing, hasSources]);

  const handleDetectLandmarks = async () => {
    if (!hasSources || !sidecarOnline) return;
    setDetecting(true);
    setPreviewErr(null);
    try {
      const res = await api.morphLandmarks({
        source_a: sourceA.trim(),
        source_b: sourceB.trim(),
        engine,
        fit_mode: fitMode,
        target_width: selectedRes.w,
        target_height: selectedRes.h,
        max_edge: 512,
      });
      setLmData(res);
      setPtsA(res.points_a);
      setPtsB(res.points_b);
      setManualActive(false);
      setStage("landmarks");
    } catch (e) {
      setPreviewErr(e instanceof Error ? e.message : String(e));
    } finally {
      setDetecting(false);
    }
  };

  const toSvgPoint = (
    evt: React.PointerEvent<SVGSVGElement> | React.MouseEvent<SVGSVGElement>,
    svg: SVGSVGElement | null
  ): [number, number] | null => {
    if (!svg || !lmData) return null;
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const x = Math.max(2, Math.min(lmData.width - 2, ((evt.clientX - rect.left) / rect.width) * lmData.width));
    const y = Math.max(2, Math.min(lmData.height - 2, ((evt.clientY - rect.top) / rect.height) * lmData.height));
    return [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
  };

  const handleSvgPointerMove = (side: "a" | "b", evt: React.PointerEvent<SVGSVGElement>) => {
    if (!dragging || dragging.side !== side) return;
    const svg = side === "a" ? svgARef.current : svgBRef.current;
    const pt = toSvgPoint(evt, svg);
    if (!pt) return;
    setManualActive(true);
    if (side === "a") {
      setPtsA((prev) => prev.map((p, i) => (i === dragging.idx ? pt : p)));
    } else {
      setPtsB((prev) => prev.map((p, i) => (i === dragging.idx ? pt : p)));
    }
  };

  const handleCanvasClickA = (evt: React.MouseEvent<SVGSVGElement>) => {
    if (dragging || !lmData) return;
    const pt = toSvgPoint(evt, svgARef.current);
    if (!pt) return;
    setPtsA((prev) => [...prev, pt]);
    setPtsB((prev) => [...prev, pt]);
    setManualActive(true);
  };

  const undoLastPin = () => {
    if (ptsA.length <= 3) return;
    setPtsA((prev) => prev.slice(0, -1));
    setPtsB((prev) => prev.slice(0, -1));
    setManualActive(true);
  };

  const handleRun = async () => {
    setErrMsg(null);
    setPlaying(false);
    try {
      const res = await api.runMorph({
        source_a: sourceA.trim(),
        source_b: sourceB.trim(),
        output_dir: outputDir.trim(),
        mode,
        output_format: mode === "static" ? "png" : dynFormat,
        steps,
        fps,
        duration_ms: durationMs,
        ping_pong: pingPong,
        gif_loop: gifLoop,
        engine,
        align,
        easing,
        fit_mode: fitMode,
        target_width: selectedRes.w,
        target_height: selectedRes.h,
        use_poisson: usePoisson,
        manual_points_a: manualActive && ptsA.length >= 3 ? ptsA : undefined,
        manual_points_b: manualActive && ptsB.length >= 3 ? ptsB : undefined,
        manual_points_space:
          manualActive && lmData ? [lmData.width, lmData.height] : undefined,
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "morph", dict.panels.morph);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const fieldCls = "font-mono-num h-8 w-full border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none";

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Main Interactive Stage */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Stage Toolbar */}
        <div
          className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5"
          style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display mr-2 text-[15px] font-semibold">{dict.panels.morph}</h2>
            <KineticTabs<"static" | "dynamic">
              layoutId="morph-mode-pill"
              size="sm"
              value={mode}
              onChange={setMode}
              items={[
                { id: "static", label: dict.phase5.modeStatic },
                { id: "dynamic", label: dict.phase5.modeDynamic },
              ]}
            />

            <KineticTabs<"preview" | "landmarks">
              layoutId="morph-stage-pill"
              size="sm"
              value={stage}
              onChange={setStage}
              items={[
                { id: "preview", label: dict.phase5.stagePreview, icon: Eye },
                { id: "landmarks", label: dict.phase5.stageLandmarks, icon: Crosshair },
              ]}
            />
          </div>

          <div className="flex items-center gap-1.5">
            <PresetBar
              toolKey="morph"
              getCurrentParams={getCurrentParams}
              onApplyPreset={applyPreset}
            />
            <button
              type="button"
              disabled={!hasSources || !sidecarOnline || detecting}
              onClick={() => void handleDetectLandmarks()}
              className="inline-flex h-7 items-center gap-1 border px-2.5 text-[11.5px] font-medium disabled:opacity-40"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
            >
              <Crosshair className="h-3 w-3" style={{ color: "var(--accent)" }} />
              {detecting ? "..." : dict.phase5.detectLandmarks}
            </button>
            <button
              type="button"
              disabled={!hasSources || !sidecarOnline || previewLoading}
              onClick={() => {
                setStage("preview");
                void fetchPreview(alpha);
              }}
              className="inline-flex h-7 items-center gap-1 border px-2.5 text-[11.5px] font-medium disabled:opacity-40"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--accent)", color: "var(--accent)" }}
            >
              <Sparkles className="h-3 w-3" />
              {dict.phase5.previewFrameBtn}
            </button>
          </div>
        </div>

        {previewErr && (
          <div
            className="shrink-0 border-b px-4 py-1.5 text-[11.5px]"
            style={{
              backgroundColor: "var(--danger-crimson-soft)",
              borderColor: "var(--danger-crimson)",
              color: "var(--danger-crimson)",
            }}
          >
            {previewErr}
          </div>
        )}

        {/* Stage Body */}
        <div
          className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-auto p-4"
          style={{ backgroundColor: "var(--bg-canvas)" }}
        >
          {stage === "preview" ? (
            <div className="flex h-full w-full max-w-[920px] flex-col items-center justify-center gap-3">
              <div className="grid w-full min-h-0 flex-1 grid-cols-[120px_1fr_120px] items-center gap-3">
                <div className="flex flex-col items-center gap-1">
                  <div className="flex aspect-square w-full items-center justify-center overflow-hidden border" style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-surface)" }}>
                    {lmData?.image_a_data_url ? (
                      <img src={lmData.image_a_data_url} alt="A" className="h-full w-full object-contain" />
                    ) : (
                      <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>A</span>
                    )}
                  </div>
                  <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>α = 0.00</span>
                </div>

                <div
                  className="relative flex h-full min-h-[260px] w-full items-center justify-center overflow-hidden border"
                  style={{ borderColor: "var(--border-strong)", backgroundColor: "var(--bg-surface)" }}
                >
                  {previewUrl ? (
                    <img
                      src={previewUrl}
                      alt="Morph preview"
                      className="max-h-full max-w-full object-contain"
                    />
                  ) : (
                    <span className="px-4 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                      {dict.phase5.previewEmptyHint}
                    </span>
                  )}
                  <span
                    className="font-mono-num absolute top-2 right-2 border px-2 py-0.5 text-[11px]"
                    style={{
                      backgroundColor: "var(--bg-canvas)",
                      borderColor: "var(--border-strong)",
                      color: "var(--accent)",
                    }}
                  >
                    α = {alpha.toFixed(2)}
                  </span>
                </div>

                <div className="flex flex-col items-center gap-1">
                  <div className="flex aspect-square w-full items-center justify-center overflow-hidden border" style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-surface)" }}>
                    {lmData?.image_b_data_url ? (
                      <img src={lmData.image_b_data_url} alt="B" className="h-full w-full object-contain" />
                    ) : (
                      <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>B</span>
                    )}
                  </div>
                  <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>α = 1.00</span>
                </div>
              </div>

              {/* Alpha Scrubber */}
              <div
                className="flex w-full shrink-0 items-center gap-3 border px-3 py-2"
                style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
              >
                <button
                  type="button"
                  disabled={!hasSources || !sidecarOnline}
                  onClick={() => setPlaying((p) => !p)}
                  className="inline-flex h-7 items-center gap-1 border px-2.5 text-[11.5px] font-medium disabled:opacity-40"
                  style={{
                    backgroundColor: playing ? "var(--accent)" : "var(--bg-elevated)",
                    borderColor: playing ? "var(--accent)" : "var(--border-strong)",
                    color: playing ? "#FFFFFF" : "var(--text-primary)",
                  }}
                >
                  {playing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  {playing ? dict.phase5.pausePreview : dict.phase5.playPreview}
                </button>
                <span className="text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
                  {dict.phase5.alphaLabel}
                </span>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={alpha}
                  onChange={(e) => {
                    setPlaying(false);
                    setAlpha(Number(e.target.value));
                  }}
                  className="flex-1 accent-[var(--accent)]"
                />
                <span className="font-mono-num w-12 text-right text-[12px] font-semibold">
                  {alpha.toFixed(2)}
                </span>
              </div>
            </div>
          ) : (
            <div className="flex h-full w-full max-w-[960px] flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
                <span>{dict.phase5.addPinHint}</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono-num border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }}>
                    {dict.phase5.pointsCount}: {ptsA.length}
                  </span>
                  <button
                    type="button"
                    disabled={ptsA.length <= 3}
                    onClick={undoLastPin}
                    className="inline-flex h-7 items-center gap-1 border px-2 text-[11px] disabled:opacity-40"
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    <Undo2 className="h-3 w-3" /> {dict.gap.undo}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDetectLandmarks()}
                    disabled={!hasSources || !sidecarOnline}
                    className="inline-flex h-7 items-center gap-1 border px-2 text-[11px] disabled:opacity-40"
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    <RotateCcw className="h-3 w-3" /> {dict.phase5.clearLandmarks}
                  </button>
                </div>
              </div>

              {!lmData ? (
                <div className="flex flex-1 items-center justify-center border p-8 text-[12.5px]" style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}>
                  {dict.phase5.detectLandmarks}
                </div>
              ) : (
                <div className="grid min-h-0 flex-1 grid-cols-2 gap-3">
                  {(
                    [
                      { side: "a" as const, img: lmData.image_a_data_url, pts: ptsA, ref: svgARef, title: "A" },
                      { side: "b" as const, img: lmData.image_b_data_url, pts: ptsB, ref: svgBRef, title: "B" },
                    ] as const
                  ).map((pane) => (
                    <div key={pane.side} className="flex min-h-0 flex-col border" style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-surface)" }}>
                      <div className="border-b px-2.5 py-1 text-[11px] font-semibold" style={{ borderColor: "var(--border-hairline)" }}>
                        {pane.title} ({lmData.width}×{lmData.height})
                      </div>
                      <div className="flex min-h-0 flex-1 items-center justify-center overflow-hidden p-2">
                        <svg
                          ref={pane.ref}
                          viewBox={`0 0 ${lmData.width} ${lmData.height}`}
                          className="max-h-full max-w-full cursor-crosshair select-none border"
                          style={{ borderColor: "var(--border-strong)" }}
                          onPointerMove={(e) => handleSvgPointerMove(pane.side, e)}
                          onPointerUp={() => setDragging(null)}
                          onPointerLeave={() => setDragging(null)}
                          onClick={pane.side === "a" ? handleCanvasClickA : undefined}
                        >
                          <image href={pane.img} x="0" y="0" width={lmData.width} height={lmData.height} />
                          {pane.pts.map(([px, py], idx) => (
                            <g
                              key={`${pane.side}-${idx}`}
                              style={{ cursor: "grab" }}
                              onPointerDown={(e) => {
                                e.stopPropagation();
                                setDragging({ side: pane.side, idx });
                              }}
                              onClick={(e) => e.stopPropagation()}
                            >
                              <circle
                                cx={px}
                                cy={py}
                                r={Math.max(6, lmData.width * 0.018)}
                                fill={pane.side === "a" ? "#D97706" : "#059669"}
                                fillOpacity="0.88"
                                stroke="#FFFFFF"
                                strokeWidth="1.5"
                              />
                              <text
                                x={px}
                                y={py + 3}
                                textAnchor="middle"
                                fontSize={Math.max(7, lmData.width * 0.016)}
                                fill="#FFFFFF"
                                fontWeight="600"
                              >
                                {idx + 1}
                              </text>
                            </g>
                          ))}
                        </svg>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right Inspector */}
      <aside
        className="flex w-[320px] shrink-0 flex-col border-l"
        style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
      >
        <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4 text-[12px]">
          <FolderPathField label={dict.ext.sourceA} value={sourceA} onChange={setSourceA} mode="file" placeholder="C:/stimuli/face_a.png" />
          <FolderPathField label={dict.ext.sourceB} value={sourceB} onChange={setSourceB} mode="file" placeholder="C:/stimuli/face_b.png" />
          <FolderPathField label={dict.batch.outputFolder} value={outputDir} onChange={setOutputDir} />

          <div className="flex flex-col gap-2.5 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.engineLabel}</span>
              <select value={engine} onChange={(e) => setEngine(e.target.value as typeof engine)} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                <option value="auto">auto</option>
                <option value="grid">grid</option>
                <option value="contour">contour</option>
                <option value="opencv">opencv</option>
                <option value="mediapipe">mediapipe</option>
                <option value="dlib">dlib</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.ext.fitMode}</span>
              <select value={fitMode} onChange={(e) => setFitMode(e.target.value as typeof fitMode)} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                <option value="match_a">{dict.phase5.fitMatchA}</option>
                <option value="match_b">{dict.phase5.fitMatchB}</option>
                <option value="contain_pad">{dict.phase5.fitContainPad}</option>
                <option value="cover_crop">{dict.phase5.fitCoverCrop}</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.resolutionLabel}</span>
              <select value={resIdx} onChange={(e) => setResIdx(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                {RESOLUTION_PRESETS.map((r, i) => (
                  <option key={r.label} value={i}>
                    {r.labelKey === "resOriginal" ? dict.phase5.resOriginal : r.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-[11.5px]">
              <span style={{ color: "var(--text-secondary)" }}>{dict.ext.easing}</span>
              <select value={easing} onChange={(e) => setEasing(e.target.value as typeof easing)} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                <option value="linear">linear</option>
                <option value="sigmoid">sigmoid</option>
                <option value="ease-in">ease-in</option>
                <option value="ease-out">ease-out</option>
              </select>
            </label>

            <label className="flex items-center gap-2 text-[12px]">
              <input type="checkbox" checked={align} onChange={(e) => setAlign(e.target.checked)} className="accent-[var(--accent)]" />
              <span>{dict.phase5.alignFaces}</span>
            </label>
            <label className="flex items-center gap-2 text-[12px]">
              <input type="checkbox" checked={usePoisson} onChange={(e) => setUsePoisson(e.target.checked)} className="accent-[var(--accent)]" />
              <span>{dict.ext.poissonBlend}</span>
            </label>
          </div>

          <div className="flex flex-col gap-2.5 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
            {mode === "static" ? (
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.ext.morphSteps}</span>
                <input type="number" min={2} max={120} value={steps} onChange={(e) => setSteps(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
            ) : (
              <>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.outputFormat}</span>
                  <select value={dynFormat} onChange={(e) => setDynFormat(e.target.value as "mp4" | "gif")} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value="mp4">MP4</option>
                    <option value="gif">GIF</option>
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.fps}</span>
                    <input type="number" min={1} max={120} value={fps} onChange={(e) => setFps(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.durationMs}</span>
                    <input type="number" min={100} max={30000} step={100} value={durationMs} onChange={(e) => setDurationMs(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                </div>
                <label className="flex items-center gap-2 text-[12px]">
                  <input type="checkbox" checked={pingPong} onChange={(e) => setPingPong(e.target.checked)} className="accent-[var(--accent)]" />
                  <span>{dict.phase5.pingPong}</span>
                </label>
                {dynFormat === "gif" && (
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.gifLoop}</span>
                    <input type="number" min={0} max={100} value={gifLoop} onChange={(e) => setGifLoop(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                  </label>
                )}
              </>
            )}
          </div>

          {activeJob?.status === "completed" && activeJob.result && (
            <div
              className="border p-2.5 text-[11.5px]"
              style={{
                backgroundColor: "var(--ready-emerald-soft)",
                borderColor: "var(--ready-emerald)",
                color: "var(--ready-emerald)",
              }}
            >
              <div>
                {dict.batch.processedLabel}:{" "}
                <span className="font-mono-num font-semibold">{String(activeJob.result.processed ?? 0)}</span>
              </div>
              {typeof activeJob.result.output_file === "string" && activeJob.result.output_file && (
                <div className="font-mono-num mt-1 break-all text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                  {activeJob.result.output_file}
                </div>
              )}
            </div>
          )}
        </div>

        <JobRunBar
          job={activeJob}
          label={dict.ext.renderMorph}
          disabled={!hasSources || !outputDir.trim()}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </aside>
    </div>
  );
};
