import React, { useEffect, useRef, useState } from "react";
import { Activity, Calculator, Clock, Compass, Download, History, Monitor, Sun, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { CalculationResult } from "../api/types";
import { InfoPopover } from "../components/common/InfoPopover";
import { KineticTabs } from "../components/common/KineticTabs";
import { useWorkbench } from "../context/WorkbenchContext";
import { useI18n } from "../i18n";

type CalcTab = "spatial" | "timing" | "lighting" | "history";

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const CalculatorView: React.FC = () => {
  const { sidecarOnline } = useWorkbench();
  const { dict } = useI18n();

  const [tab, setTab] = useState<CalcTab>("spatial");
  const [history, setHistory] = useState<CalculationResult[]>([]);
  const [displayName, setDisplayName] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Spatial: PPD
  const [widthPx, setWidthPx] = useState(1920);
  const [widthCm, setWidthCm] = useState(53.0);
  const [distCm, setDistCm] = useState(60.0);
  const [ppdRes, setPpdRes] = useState<CalculationResult | null>(null);

  // Spatial: Visual Angle
  const [vaSizeCm, setVaSizeCm] = useState(2.0);
  const [vaDistCm, setVaDistCm] = useState(57.3);
  const [vaUse57, setVaUse57] = useState(true);
  const [vaRes, setVaRes] = useState<CalculationResult | null>(null);

  // Spatial: Eccentricity
  const [stimX, setStimX] = useState(1120);
  const [stimY, setStimY] = useState(540);
  const [foveaX, setFoveaX] = useState(960);
  const [foveaY, setFoveaY] = useState(540);
  const [eccPpd, setEccPpd] = useState(38.0);
  const [eccRes, setEccRes] = useState<CalculationResult | null>(null);

  // Timing: Frame Info
  const [hz, setHz] = useState(120);
  const [desiredMs, setDesiredMs] = useState(50);
  const [frameRes, setFrameRes] = useState<CalculationResult | null>(null);

  // Timing: Input Lag
  const [vsync, setVsync] = useState(true);
  const [dwm, setDwm] = useState(true);
  const [dual, setDual] = useState(false);
  const [usbHz, setUsbHz] = useState(1000);
  const [lagHz, setLagHz] = useState(144);
  const [lagRes, setLagRes] = useState<CalculationResult | null>(null);

  // Timing: Live Frame Drop Test
  const [dropTargetHz, setDropTargetHz] = useState(60);
  const [testingDrops, setTestingDrops] = useState(false);
  const [dropRes, setDropRes] = useState<CalculationResult | null>(null);
  const rafRef = useRef<number | null>(null);

  // Lighting: Contrast
  const [contrastType, setContrastType] = useState<"michelson" | "weber">("michelson");
  const [lumMax, setLumMax] = useState(120);
  const [lumMin, setLumMin] = useState(20);
  const [lumBg, setLumBg] = useState(50);
  const [contrastRes, setContrastRes] = useState<CalculationResult | null>(null);

  // Lighting: Ambient
  const [ambientLux, setAmbientLux] = useState(50);
  const [screenMaxNits, setScreenMaxNits] = useState(250);
  const [desiredContrast, setDesiredContrast] = useState(0.9);
  const [ambientRes, setAmbientRes] = useState<CalculationResult | null>(null);

  // Lighting: Gamma LUT
  const [lutGamma, setLutGamma] = useState(2.2);
  const [lutBitDepth, setLutBitDepth] = useState(8);
  const [lutRes, setLutRes] = useState<CalculationResult | null>(null);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  const pushHistory = (res: CalculationResult) => {
    const stamped: CalculationResult = {
      ...res,
      timestamp: res.timestamp ?? new Date().toISOString(),
    };
    setHistory((prev) => [stamped, ...prev].slice(0, 100));
    return stamped;
  };

  const detectDisplay = async () => {
    setErrorMsg(null);
    try {
      const d = await api.detectDisplay();
      setDisplayName(d.name);
      if (d.width_px > 0) setWidthPx(d.width_px);
      if (d.width_cm && d.width_cm > 0) setWidthCm(Number(d.width_cm.toFixed(1)));
      if (d.refresh_rate_hz > 0) {
        const rounded = Math.round(d.refresh_rate_hz);
        setHz(rounded);
        setLagHz(rounded);
        setDropTargetHz(rounded);
      }
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runPpd = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcPpd({
        screen_width_px: Number(widthPx),
        screen_width_cm: Number(widthCm),
        distance_cm: Number(distCm),
      });
      setPpdRes(pushHistory(r));
      if (typeof r.outputs.ppd === "number" && r.outputs.ppd > 0) {
        setEccPpd(Number(r.outputs.ppd.toFixed(2)));
      }
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runVisualAngle = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcVisualAngle({
        size_cm: Number(vaSizeCm),
        distance_cm: Number(vaDistCm),
        use_57cm_rule: vaUse57,
      });
      setVaRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runEccentricity = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcEccentricity({
        stimulus_x_px: Number(stimX),
        stimulus_y_px: Number(stimY),
        fovea_x_px: Number(foveaX),
        fovea_y_px: Number(foveaY),
        ppd: Number(eccPpd),
      });
      setEccRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runFrame = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcFrameInfo({
        refresh_rate_hz: Number(hz),
        desired_duration_ms: Number(desiredMs),
      });
      setFrameRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runLag = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcLag({
        vsync,
        dual_monitor: dual,
        dwm_enabled: dwm,
        usb_polling_hz: Number(usbHz),
        refresh_rate_hz: Number(lagHz),
      });
      setLagRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runFrameDropTest = () => {
    if (testingDrops) return;
    setErrorMsg(null);
    setTestingDrops(true);
    const stamps: number[] = [];
    const start = performance.now();
    const durationMs = 3000;

    const tick = (now: number) => {
      stamps.push(now);
      if (now - start >= durationMs) {
        rafRef.current = null;
        void api
          .calcFrameDrops({
            frame_timestamps_ms: stamps,
            refresh_rate_hz: Number(dropTargetHz),
          })
          .then((r) => {
            setDropRes(pushHistory(r));
          })
          .catch((e) => {
            setErrorMsg(e instanceof Error ? e.message : String(e));
          })
          .finally(() => {
            setTestingDrops(false);
          });
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };

    rafRef.current = requestAnimationFrame(tick);
  };

  const runContrast = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcContrast({
        lum_max: Number(lumMax),
        lum_min: Number(lumMin),
        contrast_type: contrastType,
        lum_background: contrastType === "weber" ? Number(lumBg) : undefined,
      });
      setContrastRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runAmbient = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcAmbient({
        ambient_lux: Number(ambientLux),
        screen_max_nits: Number(screenMaxNits),
        desired_contrast: Number(desiredContrast),
      });
      setAmbientRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const runGammaLut = async () => {
    setErrorMsg(null);
    try {
      const r = await api.calcGammaLut({
        levels: 256,
        display_gamma: Number(lutGamma),
        bit_depth: Number(lutBitDepth),
      });
      setLutRes(pushHistory(r));
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const exportHistoryJson = () => {
    downloadBlob(
      "calculator_history.json",
      JSON.stringify(history, null, 2),
      "application/json;charset=utf-8;"
    );
  };

  const exportHistoryCsv = () => {
    const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
    const header = ["timestamp", "category", "operation", "inputs", "outputs"];
    const rows = history.map((h) => [
      h.timestamp ?? "",
      h.category,
      h.operation,
      JSON.stringify(h.inputs),
      JSON.stringify(h.outputs),
    ]);
    const csv = [header.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\n");
    downloadBlob("calculator_history.csv", `\uFEFF${csv}`, "text/csv;charset=utf-8;");
  };

  const exportHistoryTxt = () => {
    const lines = history.map(
      (h) =>
        `[${h.timestamp ?? ""}] ${h.category}/${h.operation}\n  inputs: ${JSON.stringify(h.inputs)}\n  outputs: ${JSON.stringify(h.outputs)}`
    );
    downloadBlob("calculator_history.txt", lines.join("\n\n"), "text/plain;charset=utf-8;");
  };

  const fieldCls =
    "font-mono-num h-8 w-full border bg-[var(--bg-canvas)] px-2.5 text-[12.5px] outline-none";

  const lutValues = Array.isArray(lutRes?.outputs?.lut_values)
    ? (lutRes.outputs.lut_values as number[])
    : [];
  const lutMax = lutValues.length > 0 ? Math.max(...lutValues, 1) : 255;
  const svgPoints =
    lutValues.length > 1
      ? lutValues
          .filter((_, idx) => idx % 4 === 0 || idx === lutValues.length - 1)
          .map((v, i, arr) => {
            const x = (i / Math.max(1, arr.length - 1)) * 220;
            const y = 90 - (v / lutMax) * 80;
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ")
      : "";

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto p-6">
      <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-5">
        <div
          className="flex flex-wrap items-start justify-between gap-3 border-b pb-4"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div>
            <h2 className="font-display text-[19px] font-semibold">
              {dict.calculator.title}
            </h2>
            <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
              {dict.calculator.subtitle}
            </p>
            {displayName && (
              <div className="font-mono-num mt-1 text-[11px]" style={{ color: "var(--accent)" }}>
                {displayName}
              </div>
            )}
          </div>
          <button
            type="button"
            disabled={!sidecarOnline}
            onClick={() => void detectDisplay()}
            className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--accent)",
              color: "var(--text-primary)",
            }}
          >
            <Monitor className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>{dict.gap.detectDisplay}</span>
          </button>
        </div>

        {/* 4 Kinetic Tabs */}
        <KineticTabs<CalcTab>
          layoutId="calc-tabs-pill"
          value={tab}
          onChange={setTab}
          items={[
            { id: "spatial", label: dict.phase4.tabSpatial, icon: Compass, color: "var(--group-analysis)" },
            { id: "timing", label: dict.phase4.tabTiming, icon: Clock, color: "var(--group-workbench)" },
            { id: "lighting", label: dict.phase4.tabLighting, icon: Sun, color: "var(--group-system)" },
            { id: "history", label: dict.phase4.tabHistory, icon: History, badge: history.length },
          ]}
        />

        {errorMsg && (
          <div
            className="border p-3 text-[12px]"
            style={{
              backgroundColor: "var(--danger-crimson-soft)",
              borderColor: "var(--danger-crimson)",
              color: "var(--danger-crimson)",
            }}
          >
            {errorMsg}
          </div>
        )}

        {/* SPATIAL TAB */}
        {tab === "spatial" && (
          <div className="grid gap-5 lg:grid-cols-3">
            {/* PPD */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-display text-[14px] font-semibold">{dict.calculator.ppdTitle}</h3>
                <InfoPopover title={dict.calculator.help.ppd.title} description={dict.calculator.help.ppd.description} unit={dict.calculator.help.ppd.unit} />
              </div>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.screenWidthPx}</span>
                <input type="number" value={widthPx} onChange={(e) => setWidthPx(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.screenWidthCm}</span>
                <input type="number" step="0.1" value={widthCm} onChange={(e) => setWidthCm(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.distanceCm}</span>
                <input type="number" step="0.5" value={distCm} onChange={(e) => setDistCm(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runPpd()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {ppdRes && (
                <div className="border-t pt-2.5" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[22px] font-semibold">{Number(ppdRes.outputs.ppd).toFixed(2)}</div>
                  <div className="text-[11px] font-medium" style={{ color: ppdRes.outputs.recommended ? "var(--ready-emerald)" : "var(--gate-amber)" }}>
                    {ppdRes.outputs.recommended ? dict.calculator.recommendedPass : dict.calculator.recommendedWarn}
                  </div>
                </div>
              )}
            </section>

            {/* Visual Angle */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.phase4.visualAngleTitle}</h3>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.sizeCm}</span>
                <input type="number" step="0.1" value={vaSizeCm} onChange={(e) => setVaSizeCm(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.distanceCm}</span>
                <input type="number" step="0.1" value={vaDistCm} onChange={(e) => setVaDistCm(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex items-center gap-2 text-[12px]">
                <input type="checkbox" checked={vaUse57} onChange={(e) => setVaUse57(e.target.checked)} className="accent-[var(--accent)]" />
                <span>{dict.phase4.use57Rule}</span>
              </label>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runVisualAngle()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {vaRes && (
                <div className="border-t pt-2.5 text-[12px]" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[22px] font-semibold">
                    {Number(vaRes.outputs.angle_degrees ?? 0).toFixed(3)}°
                  </div>
                  {typeof vaRes.outputs.angle_minutes === "number" && (
                    <div className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {vaRes.outputs.angle_minutes.toFixed(1)} arcmin
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* Eccentricity */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.phase4.eccentricityTitle}</h3>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.stimX}</span>
                  <input type="number" value={stimX} onChange={(e) => setStimX(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.stimY}</span>
                  <input type="number" value={stimY} onChange={(e) => setStimY(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.foveaX}</span>
                  <input type="number" value={foveaX} onChange={(e) => setFoveaX(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.phase4.foveaY}</span>
                  <input type="number" value={foveaY} onChange={(e) => setFoveaY(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
              </div>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>PPD</span>
                <input type="number" step="0.1" min={0.1} value={eccPpd} onChange={(e) => setEccPpd(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runEccentricity()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {eccRes && (
                <div className="border-t pt-2.5 text-[12px]" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[22px] font-semibold">
                    {Number(eccRes.outputs.eccentricity_deg ?? 0).toFixed(3)}°
                  </div>
                  <div className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                    {typeof eccRes.outputs.category === "string" ? eccRes.outputs.category : "—"}
                  </div>
                </div>
              )}
            </section>
          </div>
        )}

        {/* TIMING TAB */}
        {tab === "timing" && (
          <div className="grid gap-5 lg:grid-cols-3">
            {/* Frame Info */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-display text-[14px] font-semibold">{dict.calculator.frameTitle}</h3>
                <InfoPopover title={dict.calculator.help.frame.title} description={dict.calculator.help.frame.description} unit={dict.calculator.help.frame.unit} />
              </div>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.refreshRateHz}</span>
                <input type="number" value={hz} onChange={(e) => setHz(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.desiredDurationMs}</span>
                <input type="number" value={desiredMs} onChange={(e) => setDesiredMs(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runFrame()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {frameRes && (
                <div className="flex flex-col gap-1 border-t pt-2.5 text-[12px]" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="flex justify-between"><span style={{ color: "var(--text-muted)" }}>{dict.calculator.outputs.frameDuration}</span><span className="font-mono-num">{Number(frameRes.outputs.frame_duration_ms).toFixed(2)} ms</span></div>
                  <div className="flex justify-between"><span style={{ color: "var(--text-muted)" }}>{dict.calculator.outputs.nearestFrames}</span><span className="font-mono-num font-semibold">{String(frameRes.outputs.nearest_frames)}</span></div>
                  <div className="flex justify-between"><span style={{ color: "var(--text-muted)" }}>{dict.calculator.outputs.actualDuration}</span><span className="font-mono-num">{Number(frameRes.outputs.actual_duration_ms).toFixed(2)} ms</span></div>
                </div>
              )}
            </section>

            {/* System Lag */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-display text-[14px] font-semibold">{dict.calculator.lagTitle}</h3>
                <InfoPopover title={dict.calculator.help.lag.title} description={dict.calculator.help.lag.description} unit={dict.calculator.help.lag.unit} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.refreshRateHz}</span>
                  <input type="number" value={lagHz} onChange={(e) => setLagHz(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.usbPollingHz}</span>
                  <select value={usbHz} onChange={(e) => setUsbHz(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value={125}>125 Hz</option>
                    <option value={500}>500 Hz</option>
                    <option value={1000}>1000 Hz</option>
                  </select>
                </label>
              </div>
              <div className="flex flex-col gap-1.5 text-[12px]">
                <label className="flex items-center gap-2"><input type="checkbox" checked={vsync} onChange={(e) => setVsync(e.target.checked)} className="accent-[var(--accent)]" /><span>{dict.calculator.vsync}</span></label>
                <label className="flex items-center gap-2"><input type="checkbox" checked={dwm} onChange={(e) => setDwm(e.target.checked)} className="accent-[var(--accent)]" /><span>{dict.calculator.dwmEnabled}</span></label>
                <label className="flex items-center gap-2"><input type="checkbox" checked={dual} onChange={(e) => setDual(e.target.checked)} className="accent-[var(--accent)]" /><span>{dict.calculator.dualMonitor}</span></label>
              </div>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runLag()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {lagRes && (
                <div className="border-t pt-2.5" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[22px] font-semibold">{Number(lagRes.outputs.estimated_lag_ms).toFixed(1)} ms</div>
                  <div className="text-[11px] font-medium" style={{ color: lagRes.outputs.suitable_for_research ? "var(--ready-emerald)" : "var(--gate-amber)" }}>
                    {lagRes.outputs.suitable_for_research ? dict.calculator.suitableYes : dict.calculator.suitableNo}
                  </div>
                </div>
              )}
            </section>

            {/* Live Frame Drop Test */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.phase4.frameDropTitle}</h3>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.calculator.refreshRateHz}</span>
                <input
                  type="number"
                  min={24}
                  max={500}
                  value={dropTargetHz}
                  onChange={(e) => setDropTargetHz(Number(e.target.value))}
                  className={fieldCls}
                  style={{ borderColor: "var(--border-hairline)" }}
                />
              </label>
              <button
                type="button"
                disabled={!sidecarOnline || testingDrops}
                onClick={runFrameDropTest}
                className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45"
                style={{
                  backgroundColor: testingDrops ? "var(--bg-elevated)" : "var(--accent)",
                  borderColor: "var(--accent)",
                  color: testingDrops ? "var(--accent)" : "#FFFFFF",
                }}
              >
                <Activity className="h-3.5 w-3.5" />
                {testingDrops ? dict.phase4.testingFrames : dict.phase4.startDropTest}
              </button>
              {dropRes && (
                <div className="flex flex-col gap-1 border-t pt-2.5 text-[12px]" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>{dict.phase4.actualHz}</span>
                    <span className="font-mono-num font-semibold">
                      {(Number(dropRes.outputs.mean_interval_ms) > 0
                        ? 1000 / Number(dropRes.outputs.mean_interval_ms)
                        : 0
                      ).toFixed(1)}{" "}
                      Hz
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>{dict.phase4.droppedFrames}</span>
                    <span className="font-mono-num">
                      {String(dropRes.outputs.dropped_count ?? 0)} ({(Number(dropRes.outputs.drop_rate ?? 0) * 100).toFixed(1)}%)
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>{dict.phase4.jitterMs}</span>
                    <span className="font-mono-num">
                      {Number(dropRes.outputs.std_interval_ms ?? 0).toFixed(2)} ms
                    </span>
                  </div>
                  {typeof dropRes.outputs.quality === "string" && (
                    <div
                      className="mt-1 text-[11px] font-medium"
                      style={{
                        color:
                          dropRes.outputs.quality === "excellent" ||
                          dropRes.outputs.quality === "good"
                            ? "var(--ready-emerald)"
                            : "var(--gate-amber)",
                      }}
                    >
                      {dropRes.outputs.quality}
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        )}

        {/* LIGHTING TAB */}
        {tab === "lighting" && (
          <div className="grid gap-5 lg:grid-cols-3">
            {/* Contrast (Michelson / Weber) */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.gap.contrastTitle}</h3>
              <select value={contrastType} onChange={(e) => setContrastType(e.target.value as "michelson" | "weber")} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                <option value="michelson">{dict.gap.michelson}</option>
                <option value="weber">{dict.gap.weber}</option>
              </select>
              <div className="grid grid-cols-2 items-end gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.gap.lumMax}</span>
                  <input type="number" min={0} value={lumMax} onChange={(e) => setLumMax(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{contrastType === "weber" ? dict.gap.lumBg : dict.gap.lumMin}</span>
                  <input type="number" min={0} value={contrastType === "weber" ? lumBg : lumMin} onChange={(e) => (contrastType === "weber" ? setLumBg(Number(e.target.value)) : setLumMin(Number(e.target.value)))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
              </div>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runContrast()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {contrastRes && (
                <div className="border-t pt-2.5" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[22px] font-semibold">{Number(contrastRes.outputs.contrast_percent).toFixed(1)}%</div>
                  <div className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>C = {Number(contrastRes.outputs.contrast).toFixed(4)}</div>
                </div>
              )}
            </section>

            {/* Ambient Light */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.gap.ambientTitle}</h3>
              <label className="flex flex-col gap-1 text-[11.5px]">
                <span style={{ color: "var(--text-secondary)" }}>{dict.gap.ambientLux}</span>
                <input type="number" min={0} value={ambientLux} onChange={(e) => setAmbientLux(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
              </label>
              <div className="grid grid-cols-2 items-end gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.gap.screenMaxNits}</span>
                  <input type="number" min={1} value={screenMaxNits} onChange={(e) => setScreenMaxNits(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.gap.desiredContrast}</span>
                  <input type="number" step="0.05" min={0} max={1} value={desiredContrast} onChange={(e) => setDesiredContrast(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
              </div>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runAmbient()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {ambientRes && (
                <div className="border-t pt-2.5 text-[12px]" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="font-mono-num text-[20px] font-semibold">
                    {(Number(ambientRes.outputs.achievable_contrast) * 100).toFixed(1)}%
                  </div>
                  <div className="flex justify-between text-[11px]">
                    <span style={{ color: "var(--text-muted)" }}>{dict.gap.ambientNits}</span>
                    <span className="font-mono-num">{Number(ambientRes.outputs.ambient_nits).toFixed(2)} cd/m²</span>
                  </div>
                </div>
              )}
            </section>

            {/* Gamma LUT */}
            <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
              <h3 className="font-display text-[14px] font-semibold">{dict.gap.gammaLutTitle}</h3>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.batch.gamma}</span>
                  <input type="number" step="0.1" min={0.5} value={lutGamma} onChange={(e) => setLutGamma(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }} />
                </label>
                <label className="flex flex-col gap-1 text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{dict.gap.bitDepth}</span>
                  <select value={lutBitDepth} onChange={(e) => setLutBitDepth(Number(e.target.value))} className={fieldCls} style={{ borderColor: "var(--border-hairline)" }}>
                    <option value={8}>8-bit</option>
                    <option value={10}>10-bit</option>
                    <option value={12}>12-bit</option>
                  </select>
                </label>
              </div>
              <button type="button" disabled={!sidecarOnline} onClick={() => void runGammaLut()} className="mt-auto inline-flex h-8 items-center justify-center gap-1.5 border text-[12px] font-semibold disabled:opacity-45" style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}>
                <Calculator className="h-3.5 w-3.5" /> {dict.calculator.calculate}
              </button>
              {svgPoints && (
                <div className="border-t pt-2.5" style={{ borderColor: "var(--border-hairline)" }}>
                  <svg viewBox="0 0 220 96" className="w-full border" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                    <line x1="0" y1="90" x2="220" y2="10" stroke="var(--border-strong)" strokeDasharray="3 3" strokeWidth="1" />
                    <polyline fill="none" stroke="var(--accent)" strokeWidth="2" points={svgPoints} />
                  </svg>
                  <div className="font-mono-num mt-1 flex justify-between text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    <span>min: {String(lutRes?.outputs.min)}</span>
                    <span>{dict.gap.levels}: {lutValues.length}</span>
                    <span>max: {String(lutRes?.outputs.max)}</span>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}

        {/* HISTORY TAB */}
        {tab === "history" && (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={history.length === 0}
                onClick={exportHistoryJson}
                className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-40"
                style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
              >
                <Download className="h-3.5 w-3.5" /> {dict.phase4.exportJson}
              </button>
              <button
                type="button"
                disabled={history.length === 0}
                onClick={exportHistoryCsv}
                className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-40"
                style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
              >
                <Download className="h-3.5 w-3.5" /> {dict.phase4.exportCsv}
              </button>
              <button
                type="button"
                disabled={history.length === 0}
                onClick={exportHistoryTxt}
                className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-40"
                style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
              >
                <Download className="h-3.5 w-3.5" /> {dict.phase4.exportTxt}
              </button>
              <button
                type="button"
                disabled={history.length === 0}
                onClick={() => setHistory([])}
                className="ml-auto inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-40"
                style={{
                  backgroundColor: "var(--bg-canvas)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--danger-crimson)",
                }}
              >
                <Trash2 className="h-3.5 w-3.5" /> {dict.phase4.clearHistory}
              </button>
            </div>

            {history.length === 0 ? (
              <div
                className="border p-6 text-center text-[12.5px]"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-muted)",
                }}
              >
                {dict.phase4.noHistory}
              </div>
            ) : (
              <div className="overflow-auto border" style={{ borderColor: "var(--border-hairline)" }}>
                <table className="w-full border-collapse text-left text-[11.5px]">
                  <thead style={{ backgroundColor: "var(--bg-elevated)" }}>
                    <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                      <th className="px-3 py-2 font-semibold">{dict.phase5.colTime}</th>
                      <th className="px-3 py-2 font-semibold">{dict.phase5.colCategory}</th>
                      <th className="px-3 py-2 font-semibold">{dict.phase5.colOperation}</th>
                      <th className="px-3 py-2 font-semibold">{dict.phase5.colOutputs}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((item, idx) => (
                      <tr
                        key={`${item.operation}-${item.timestamp ?? idx}`}
                        className="border-b"
                        style={{ borderColor: "var(--border-hairline)" }}
                      >
                        <td className="font-mono-num whitespace-nowrap px-3 py-1.5 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                          {item.timestamp ? item.timestamp.slice(11, 19) : "—"}
                        </td>
                        <td className="px-3 py-1.5">{item.category}</td>
                        <td className="font-mono-num px-3 py-1.5 font-medium">{item.operation}</td>
                        <td className="font-mono-num max-w-[420px] truncate px-3 py-1.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                          {JSON.stringify(item.outputs)}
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
  );
};
