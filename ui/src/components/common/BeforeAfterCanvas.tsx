import React, { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Eye } from "lucide-react";
import type { JobRecord } from "../../api/types";
import { useI18n } from "../../i18n";

export type PreviewViewMode = "split" | "side" | "after";
export type PreviewMatte = "darkroom" | "gray18" | "checker";

interface BeforeAfterCanvasProps {
  beforeUrl: string | null;
  afterUrl: string | null;
  sourceFile?: string;
  dimensionsLabel?: string;
  telemetry?: React.ReactNode;
  defaultMatte?: PreviewMatte;
  fillHeight?: boolean;
  batchJob?: JobRecord | null;
}

const CHECKER_STYLE: React.CSSProperties = {
  backgroundColor: "#262a33",
  backgroundImage:
    "linear-gradient(45deg, #353b47 25%, transparent 25%), linear-gradient(-45deg, #353b47 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #353b47 75%), linear-gradient(-45deg, transparent 75%, #353b47 75%)",
  backgroundSize: "16px 16px",
  backgroundPosition: "0 0, 0 8px, 8px -8px, -8px 0px",
};

function matteStyle(matte: PreviewMatte): React.CSSProperties {
  if (matte === "checker") return CHECKER_STYLE;
  if (matte === "gray18") return { backgroundColor: "#777777" };
  return { backgroundColor: "#0D0F12" };
}

export const BeforeAfterCanvas: React.FC<BeforeAfterCanvasProps> = ({
  beforeUrl,
  afterUrl,
  sourceFile,
  dimensionsLabel,
  telemetry,
  defaultMatte = "darkroom",
  fillHeight = false,
  batchJob = null,
}) => {
  const { dict } = useI18n();
  const [viewMode, setViewMode] = useState<PreviewViewMode>("split");
  const [matte, setMatte] = useState<PreviewMatte>(defaultMatte);
  const [splitPct, setSplitPct] = useState(50);

  const fileName = sourceFile ? sourceFile.split(/[\\/]/).pop() ?? sourceFile : "";

  const isBatchActive = Boolean(
    batchJob && (batchJob.status === "running" || batchJob.status === "queued")
  );
  const liveThumb =
    isBatchActive && typeof batchJob?.result?.live_thumb === "string"
      ? batchJob.result.live_thumb
      : null;
  const liveFile =
    isBatchActive && typeof batchJob?.result?.live_file === "string"
      ? batchJob.result.live_file
      : batchJob?.message || "";
  const liveIndex =
    isBatchActive && typeof batchJob?.result?.live_index === "number"
      ? batchJob.result.live_index
      : null;
  const liveTotal =
    isBatchActive && typeof batchJob?.result?.live_total === "number"
      ? batchJob.result.live_total
      : null;
  const batchPct = batchJob ? Math.round(batchJob.progress * 100) : 0;

  return (
    <div
      className={
        fillHeight
          ? "ui-radius-md flex h-full min-h-0 flex-1 flex-col overflow-hidden border"
          : "ui-radius-md flex flex-col overflow-hidden border"
      }
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-hairline)",
      }}
    >
      {/* Glass Toolbar (never overlaps or blurs the image stage) */}
      <div
        className="glass-shell flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <div
            className="ui-radius-sm flex border p-0.5"
            style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
          >
            {(
              [
                { id: "split", label: dict.preview.viewSplit },
                { id: "side", label: dict.preview.viewSideBySide },
                { id: "after", label: dict.preview.viewAfter },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setViewMode(opt.id)}
                className="tactile-press ui-radius-sm px-2.5 py-0.5 text-[11px] font-medium"
                style={{
                  backgroundColor: viewMode === opt.id ? "var(--accent-soft)" : "transparent",
                  color: viewMode === opt.id ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div
            className="ui-radius-sm flex border p-0.5"
            style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
          >
            {(
              [
                { id: "darkroom", label: dict.preview.matteDarkroom },
                { id: "gray18", label: dict.preview.matteGray18 },
                { id: "checker", label: dict.preview.matteChecker },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setMatte(opt.id)}
                className="tactile-press ui-radius-sm px-2 py-0.5 text-[11px]"
                style={{
                  backgroundColor: matte === opt.id ? "var(--bg-elevated)" : "transparent",
                  color: matte === opt.id ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {(fileName || dimensionsLabel) && (
          <div className="font-mono-num flex items-center gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
            {fileName && <span className="max-w-[200px] truncate">{fileName}</span>}
            {dimensionsLabel && <span>· {dimensionsLabel}</span>}
          </div>
        )}
      </div>

      {/* Optical Stage (100% crisp & unblurred when idle; live blurred backdrop only during active batch runs) */}
      <div
        className={
          fillHeight
            ? "relative flex min-h-0 w-full flex-1 items-center justify-center overflow-hidden p-3"
            : "relative flex min-h-[260px] max-h-[420px] w-full items-center justify-center overflow-hidden p-3"
        }
        style={matteStyle(matte)}
      >
        {!beforeUrl || !afterUrl ? (
          <div
            className="ui-radius-md flex flex-col items-center gap-2 border px-4 py-4 text-center text-[12px]"
            style={{
              backgroundColor:
                matte === "gray18" ? "rgba(13, 15, 18, 0.72)" : "transparent",
              borderColor:
                matte === "gray18" ? "rgba(255, 255, 255, 0.18)" : "transparent",
              color: matte === "gray18" ? "#ECEFF4" : "var(--text-muted)",
            }}
          >
            <Eye className="h-5 w-5 opacity-80" />
            <span className="max-w-[360px]">{dict.preview.noPreviewHint}</span>
          </div>
        ) : viewMode === "side" ? (
          <div className="grid h-full w-full grid-cols-2 items-center gap-3">
            <figure className="flex h-full min-h-0 flex-col items-center justify-center gap-1">
              <img
                src={beforeUrl}
                alt={dict.preview.beforeLabel}
                className={fillHeight ? "max-h-full min-h-0 w-auto flex-1 object-contain" : "max-h-[340px] w-auto object-contain"}
              />
              <figcaption className="font-mono-num shrink-0 text-[10.5px]" style={{ color: "#ECEFF4" }}>
                {dict.preview.beforeLabel}
              </figcaption>
            </figure>
            <figure className="flex h-full min-h-0 flex-col items-center justify-center gap-1">
              <img
                src={afterUrl}
                alt={dict.preview.afterLabel}
                className={fillHeight ? "max-h-full min-h-0 w-auto flex-1 object-contain" : "max-h-[340px] w-auto object-contain"}
              />
              <figcaption className="font-mono-num shrink-0 text-[10.5px]" style={{ color: "#ECEFF4" }}>
                {dict.preview.afterLabel}
              </figcaption>
            </figure>
          </div>
        ) : viewMode === "after" ? (
          <img
            src={afterUrl}
            alt={dict.preview.afterLabel}
            className={fillHeight ? "max-h-full max-w-full object-contain" : "max-h-[360px] w-auto object-contain"}
          />
        ) : (
          <div
            className={
              fillHeight
                ? "relative inline-flex max-h-full max-w-full items-center justify-center overflow-hidden"
                : "relative inline-flex max-h-[360px] max-w-full items-center justify-center overflow-hidden"
            }
          >
            {/* After layer (base) */}
            <img
              src={afterUrl}
              alt={dict.preview.afterLabel}
              className={fillHeight ? "block max-h-full max-w-full select-none object-contain" : "block max-h-[360px] max-w-full select-none object-contain"}
            />
            {/* Before layer (clipped) */}
            <img
              src={beforeUrl}
              alt={dict.preview.beforeLabel}
              className="pointer-events-none absolute inset-0 h-full w-full select-none object-contain"
              style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
            />
            {/* Curtain line */}
            <div
              className="pointer-events-none absolute top-0 bottom-0 w-[2px]"
              style={{ left: `${splitPct}%`, backgroundColor: "#FFFFFF" }}
            />
            {/* Corner tags */}
            <span
              className="font-mono-num ui-radius-sm pointer-events-none absolute left-2 top-2 border px-1.5 py-0.5 text-[10px]"
              style={{ backgroundColor: "rgba(13,15,18,0.78)", borderColor: "#373E4E", color: "#ECEFF4" }}
            >
              {dict.preview.beforeLabel}
            </span>
            <span
              className="font-mono-num ui-radius-sm pointer-events-none absolute right-2 top-2 border px-1.5 py-0.5 text-[10px]"
              style={{ backgroundColor: "rgba(13,15,18,0.78)", borderColor: "#373E4E", color: "#ECEFF4" }}
            >
              {dict.preview.afterLabel}
            </span>
          </div>
        )}

        {/* Live Blurred Batch Backdrop Overlay (auto-clears on completion) */}
        <AnimatePresence>
          {isBatchActive && (
            <motion.div
              key="batch-live-overlay"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
              className="absolute inset-0 z-20 flex items-center justify-center overflow-hidden"
              style={{
                backgroundColor: "rgba(10, 12, 16, 0.72)",
              }}
            >
              {/* Cross-fading blurred micro-thumbnail */}
              <AnimatePresence mode="sync">
                {liveThumb ? (
                  <motion.img
                    key={liveThumb}
                    src={liveThumb}
                    alt=""
                    aria-hidden="true"
                    initial={{ opacity: 0, scale: 1.12 }}
                    animate={{ opacity: 0.72, scale: 1.07 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.35, ease: "easeOut" }}
                    className="pointer-events-none absolute inset-0 h-full w-full object-cover"
                    style={{ filter: "blur(16px) saturate(1.2)" }}
                  />
                ) : (
                  <motion.div
                    key="batch-ambient-fallback"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 0.45 }}
                    exit={{ opacity: 0 }}
                    className="pointer-events-none absolute inset-0"
                    style={{
                      background:
                        "radial-gradient(ellipse 70% 60% at 50% 50%, var(--accent-glow), transparent 72%)",
                    }}
                  />
                )}
              </AnimatePresence>

              {/* Soft vignette + diagonal sheen sweep */}
              <div
                className="pointer-events-none absolute inset-0"
                style={{
                  background:
                    "radial-gradient(circle at 50% 50%, rgba(10,12,16,0.28) 0%, rgba(10,12,16,0.68) 100%)",
                }}
              />
              <div className="batch-stage-sweep" />

              {/* Centered Glass HUD Card */}
              <div
                className="glass-popover ui-radius-lg relative z-10 flex w-[320px] max-w-[90%] flex-col gap-2.5 border p-4"
                style={{
                  backgroundColor: "rgba(16, 19, 25, 0.78)",
                  borderColor: "color-mix(in srgb, var(--accent) 45%, rgba(255,255,255,0.16))",
                  color: "#ECEFF4",
                }}
              >
                <div className="flex items-center justify-between gap-2 text-[12px]">
                  <span className="inline-flex items-center gap-2 font-semibold">
                    <span className="live-beacon h-2 w-2 rounded-full" style={{ color: "var(--accent-2)" }}>
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--accent-2)" }} />
                    </span>
                    {dict.batch.running}
                  </span>
                  <div className="font-mono-num flex items-center gap-2 text-[11px]">
                    {liveIndex !== null && liveTotal !== null && (
                      <span style={{ color: "#B8C2D1" }}>
                        {liveIndex}/{liveTotal}
                      </span>
                    )}
                    <span className="font-semibold" style={{ color: "var(--accent-2)" }}>
                      {batchPct}%
                    </span>
                  </div>
                </div>

                <div className="font-mono-num truncate text-[11px]" style={{ color: "#CBD5E1" }}>
                  {liveFile || "—"}
                </div>

                <div
                  className="ui-radius-pill h-2 w-full overflow-hidden border p-[1px]"
                  style={{
                    backgroundColor: "rgba(13, 15, 18, 0.85)",
                    borderColor: "rgba(255, 255, 255, 0.14)",
                  }}
                >
                  <motion.div
                    className="progress-shimmer ui-radius-pill h-full"
                    initial={false}
                    animate={{ width: `${Math.max(6, batchPct)}%` }}
                    transition={{ type: "spring", stiffness: 180, damping: 26 }}
                    style={{ background: "var(--accent-gradient)" }}
                  />
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Curtain Slider + Telemetry */}
      {(viewMode === "split" && beforeUrl && afterUrl) || telemetry ? (
        <div
          className="flex flex-wrap items-center justify-between gap-3 border-t px-3 py-2 text-[11px]"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          {viewMode === "split" && beforeUrl && afterUrl ? (
            <label className="flex min-w-[160px] flex-1 items-center gap-2">
              <span className="font-mono-num" style={{ color: "var(--text-muted)" }}>
                {splitPct}%
              </span>
              <input
                type="range"
                min={0}
                max={100}
                value={splitPct}
                onChange={(e) => setSplitPct(Number(e.target.value))}
                aria-label={dict.preview.viewSplit}
                className="flex-1 accent-[var(--accent)]"
              />
            </label>
          ) : (
            <span />
          )}
          {telemetry && <div className="font-mono-num flex items-center gap-3">{telemetry}</div>}
        </div>
      ) : null}
    </div>
  );
};
