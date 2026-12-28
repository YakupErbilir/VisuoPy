import React, { useState } from "react";
import { motion } from "motion/react";
import * as Popover from "@radix-ui/react-popover";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Copy,
  FileSignature,
  FolderInput,
  FolderKanban,
  FolderOutput,
  GripVertical,
  Lock,
  Maximize2,
  Plus,
  ScanSearch,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ModelItem } from "../../api/types";
import { useI18n } from "../../i18n";

export type ScenarioToolKey =
  | "resizer"
  | "renamer"
  | "editor"
  | "analyzer"
  | "image_quality_enhancer"
  | "smart_studio"
  | "ai_classification";

export interface ScenarioNodeItem {
  uid: string;
  tool: ScenarioToolKey;
  params: Record<string, unknown>;
  presetName?: string;
}

interface ToolVisualMeta {
  icon: LucideIcon;
  color: string;
  soft: string;
}

const TOOL_META: Record<ScenarioToolKey, ToolVisualMeta> = {
  resizer: { icon: Maximize2, color: "var(--group-stimulus)", soft: "var(--group-stimulus-soft)" },
  renamer: { icon: FileSignature, color: "var(--group-system)", soft: "var(--group-system-soft)" },
  editor: { icon: SlidersHorizontal, color: "var(--group-stimulus)", soft: "var(--group-stimulus-soft)" },
  smart_studio: { icon: Wand2, color: "var(--accent)", soft: "var(--accent-soft)" },
  image_quality_enhancer: { icon: Sparkles, color: "var(--group-workbench)", soft: "var(--group-workbench-soft)" },
  analyzer: { icon: ScanSearch, color: "var(--group-analysis)", soft: "var(--group-analysis-soft)" },
  ai_classification: { icon: FolderKanban, color: "var(--group-analysis)", soft: "var(--group-analysis-soft)" },
};

function summarizeParams(step: ScenarioNodeItem): string[] {
  const p = step.params || {};
  const chips: string[] = [];
  if (step.tool === "resizer") {
    if (p.width && p.height) chips.push(`${p.width}×${p.height}`);
    if (p.format) chips.push(String(p.format).toUpperCase());
  } else if (step.tool === "editor") {
    if (p.do_lum) chips.push(`L* ${p.lum_val ?? 50}`);
    if (p.do_rms) chips.push(`RMS`);
    if (p.do_sf) chips.push("FFT");
    if (chips.length === 0) chips.push("Optik");
  } else if (step.tool === "analyzer") {
    chips.push(String(p.export_format ?? "both").toUpperCase());
  } else if (step.tool === "image_quality_enhancer") {
    chips.push(String(p.model_key ?? "restormer"));
  } else if (step.tool === "smart_studio") {
    if (p.enable_bg_remove !== false) chips.push(String(p.bg_model_key ?? "birefnet"));
    if (p.output_format) chips.push(String(p.output_format).toUpperCase());
  } else if (step.tool === "ai_classification") {
    chips.push(String(p.method ?? p.mode ?? "rule"));
  } else if (step.tool === "renamer") {
    chips.push(Number(p.rename_mode ?? 0) === 1 ? "Excel" : "Rules");
  }
  return chips.slice(0, 2);
}

function baseName(p: string): string {
  const trimmed = (p || "").trim().replace(/[\\/]+$/, "");
  if (!trimmed) return "—";
  const parts = trimmed.split(/[\\/]/);
  return parts[parts.length - 1] || trimmed;
}

interface FlowConnectorProps {
  insertIndex: number;
  tools: readonly ScenarioToolKey[];
  labelForTool: (t: ScenarioToolKey) => string;
  onInsert: (index: number, tool: ScenarioToolKey) => void;
  running: boolean;
}

const FlowConnector: React.FC<FlowConnectorProps> = ({
  insertIndex,
  tools,
  labelForTool,
  onInsert,
  running,
}) => {
  const { dict } = useI18n();
  const [open, setOpen] = useState(false);

  return (
    <div className="relative flex h-16 w-12 shrink-0 items-center justify-center">
      <svg
        width="48"
        height="36"
        viewBox="0 0 48 36"
        fill="none"
        className="pointer-events-none overflow-visible"
        aria-hidden="true"
      >
        <path
          d="M 0 18 C 16 18, 32 18, 44 18"
          stroke="var(--border-strong)"
          strokeWidth="2"
        />
        <path
          d="M 0 18 C 16 18, 32 18, 44 18"
          stroke={running ? "var(--accent-2)" : "var(--accent)"}
          strokeWidth="2"
          strokeOpacity={running ? 0.95 : 0.55}
          className={running ? "flow-edge-running" : "flow-edge-anim"}
        />
        <path
          d="M 39 13 L 46 18 L 39 23"
          stroke={running ? "var(--accent-2)" : "var(--accent)"}
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <Popover.Root open={open} onOpenChange={setOpen}>
        <Popover.Trigger asChild>
          <button
            type="button"
            title={dict.studioLive.insertStepHere}
            className="tactile-press absolute z-10 flex h-5 w-5 items-center justify-center rounded-full border opacity-65 transition-all hover:scale-110 hover:opacity-100"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--accent)",
              color: "var(--accent)",
            }}
          >
            <Plus className="h-3 w-3" strokeWidth={2.5} />
          </button>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content
            side="bottom"
            sideOffset={6}
            className="glass-popover z-50 w-[210px] border p-1.5"
            style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
          >
            <div
              className="mb-1 border-b px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.06em]"
              style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
            >
              {dict.studioLive.insertStepHere}
            </div>
            <div className="flex flex-col gap-0.5">
              {tools.map((t) => {
                const meta = TOOL_META[t];
                const Icon = meta.icon;
                return (
                  <button
                    key={t}
                    type="button"
                    onClick={() => {
                      onInsert(insertIndex, t);
                      setOpen(false);
                    }}
                    className="ui-radius-sm flex h-7 items-center gap-2 px-2 text-left text-[11.5px] hover:bg-[var(--bg-hover)]"
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: meta.color }} />
                    <span className="truncate">{labelForTool(t)}</span>
                  </button>
                );
              })}
            </div>
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
    </div>
  );
};

interface ScenarioNodeCanvasProps {
  steps: ScenarioNodeItem[];
  tools: readonly ScenarioToolKey[];
  terminalTools: Set<string>;
  selectedUid: string | null;
  onSelect: (uid: string) => void;
  onInsertAt: (index: number, tool: ScenarioToolKey) => void;
  onMove: (index: number, delta: -1 | 1) => void;
  onReorder: (fromIdx: number, toIdx: number) => void;
  onDuplicate: (index: number) => void;
  onRemove: (index: number) => void;
  labelForTool: (t: ScenarioToolKey) => string;
  getStepModelKey: (step: ScenarioNodeItem) => string | null;
  modelsByKey: Record<string, ModelItem>;
  inDir: string;
  outDir: string;
  running: boolean;
}

export const ScenarioNodeCanvas: React.FC<ScenarioNodeCanvasProps> = ({
  steps,
  tools,
  terminalTools,
  selectedUid,
  onSelect,
  onInsertAt,
  onMove,
  onReorder,
  onDuplicate,
  onRemove,
  labelForTool,
  getStepModelKey,
  modelsByKey,
  inDir,
  outDir,
  running,
}) => {
  const { dict } = useI18n();
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [dropIdx, setDropIdx] = useState<number | null>(null);

  return (
    <div
      className="node-dot-grid ui-radius-lg flex flex-col gap-3 border p-4"
      style={{ borderColor: "var(--border-hairline)" }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
        <span>{dict.studioLive.dragToReorderHint}</span>
        {running && (
          <span
            className="ui-radius-pill inline-flex items-center gap-1.5 border px-2 py-0.5 font-medium"
            style={{
              backgroundColor: "var(--accent-soft)",
              borderColor: "var(--accent)",
              color: "var(--accent)",
            }}
          >
            <span className="live-beacon h-1.5 w-1.5 rounded-full" style={{ color: "var(--accent)" }}>
              <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--accent)" }} />
            </span>
            {dict.batch.running}
          </span>
        )}
      </div>

      {/* Scrollable Node Graph Row */}
      <div className="flex items-center overflow-x-auto pb-2 pt-1">
        {/* Input Source Node */}
        <div
          className="glass-card ui-radius-lg relative flex w-[148px] shrink-0 flex-col border p-3"
          style={{
            borderColor: "color-mix(in srgb, var(--single-accent) 55%, var(--border-strong))",
            boxShadow: "0 6px 20px -10px var(--single-glow)",
          }}
        >
          <div className="mb-1.5 flex items-center gap-2">
            <span
              className="ui-radius-sm flex h-6 w-6 items-center justify-center"
              style={{ background: "var(--single-gradient)", color: "#FFFFFF" }}
            >
              <FolderInput className="h-3.5 w-3.5" />
            </span>
            <span className="text-[11px] font-semibold uppercase tracking-wide" style={{ color: "var(--single-accent)" }}>
              {dict.phase5.nodeInput}
            </span>
          </div>
          <div className="font-mono-num truncate text-[11.5px] font-medium" title={inDir}>
            {baseName(inDir)}
          </div>
          <span
            className="absolute -right-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2"
            style={{
              backgroundColor: "var(--single-accent)",
              borderColor: "var(--bg-canvas)",
            }}
          />
        </div>

        {/* Step Nodes & Inline Bezier Connectors */}
        {steps.map((step, idx) => {
          const meta = TOOL_META[step.tool];
          const Icon = meta.icon;
          const selected = selectedUid === step.uid;
          const mk = getStepModelKey(step);
          const locked = Boolean(mk && !modelsByKey[mk]?.installed);
          const readyAi = Boolean(mk && modelsByKey[mk]?.installed);
          const isDropTarget = dropIdx === idx && dragIdx !== null && dragIdx !== idx;
          const chips = summarizeParams(step);

          return (
            <React.Fragment key={step.uid}>
              <FlowConnector
                insertIndex={idx}
                tools={tools}
                labelForTool={labelForTool}
                onInsert={onInsertAt}
                running={running}
              />

              <motion.div
                layout
                transition={{ type: "spring", stiffness: 420, damping: 32 }}
                draggable
                onDragStart={() => setDragIdx(idx)}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDropIdx(idx);
                }}
                onDragLeave={() => {
                  if (dropIdx === idx) setDropIdx(null);
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragIdx !== null && dragIdx !== idx) {
                    onReorder(dragIdx, idx);
                  }
                  setDragIdx(null);
                  setDropIdx(null);
                }}
                onDragEnd={() => {
                  setDragIdx(null);
                  setDropIdx(null);
                }}
                onClick={() => onSelect(step.uid)}
                className="glass-card ui-radius-lg group relative flex w-[184px] shrink-0 cursor-pointer flex-col border text-left transition-shadow"
                style={{
                  borderColor: isDropTarget
                    ? "var(--accent-2)"
                    : selected
                      ? "var(--accent)"
                      : locked
                        ? "var(--gate-amber)"
                        : "var(--border-strong)",
                  boxShadow: selected
                    ? "0 0 0 1px var(--accent), 0 10px 26px -8px var(--accent-glow)"
                    : isDropTarget
                      ? "0 0 0 2px var(--accent-2)"
                      : "var(--glass-shadow)",
                  opacity: dragIdx === idx ? 0.55 : 1,
                }}
              >
                {/* Left & Right Port Dots */}
                <span
                  className="pointer-events-none absolute -left-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2"
                  style={{
                    backgroundColor: selected ? "var(--accent)" : meta.color,
                    borderColor: "var(--bg-canvas)",
                  }}
                />
                <span
                  className="pointer-events-none absolute -right-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2"
                  style={{
                    backgroundColor: selected ? "var(--accent-2)" : meta.color,
                    borderColor: "var(--bg-canvas)",
                  }}
                />

                {/* Top Accent Strip */}
                <div
                  className="h-[3px] w-full rounded-t-[inherit]"
                  style={{ background: selected ? "var(--accent-gradient)" : meta.color }}
                />

                <div className="flex flex-col gap-2 p-2.5">
                  <div className="flex items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <GripVertical
                        className="h-3 w-3 cursor-grab opacity-45 group-hover:opacity-90"
                        style={{ color: "var(--text-muted)" }}
                      />
                      <span
                        className="font-mono-num ui-radius-sm px-1.5 py-0 text-[10px] font-bold"
                        style={{
                          backgroundColor: meta.soft,
                          color: meta.color,
                        }}
                      >
                        #{idx + 1}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      {locked && (
                        <Lock
                          className="h-3 w-3"
                          style={{ color: "var(--gate-amber)" }}
                        />
                      )}
                      {readyAi && (
                        <CheckCircle2
                          className="h-3 w-3"
                          style={{ color: "var(--ready-emerald)" }}
                        />
                      )}
                      {terminalTools.has(step.tool) && (
                        <span
                          className="ui-radius-pill border px-1.5 py-0 text-[9px] font-semibold uppercase"
                          style={{
                            borderColor: "var(--gate-amber-border)",
                            color: "var(--gate-amber)",
                          }}
                        >
                          END
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <span
                      className="ui-radius-md flex h-7 w-7 shrink-0 items-center justify-center border"
                      style={{
                        backgroundColor: meta.soft,
                        borderColor: "color-mix(in srgb, currentColor 25%, transparent)",
                        color: meta.color,
                      }}
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    <span className="min-w-0 flex-1 truncate text-[12px] font-semibold">
                      {labelForTool(step.tool)}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-1">
                    {chips.map((ch, cIdx) => (
                      <span
                        key={cIdx}
                        className="font-mono-num ui-radius-sm border px-1.5 py-0 text-[10px]"
                        style={{
                          backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
                          borderColor: "var(--border-hairline)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        {ch}
                      </span>
                    ))}
                    {step.presetName && (
                      <span
                        className="font-mono-num ui-radius-sm truncate border px-1.5 py-0 text-[10px]"
                        style={{
                          borderColor: "var(--accent)",
                          color: "var(--accent)",
                          maxWidth: 110,
                        }}
                      >
                        {step.presetName}
                      </span>
                    )}
                  </div>

                  {/* Quick Hover/Selected Actions */}
                  <div
                    className={`flex items-center justify-between gap-1 border-t pt-1.5 transition-opacity ${
                      selected ? "opacity-100" : "opacity-55 group-hover:opacity-100"
                    }`}
                    style={{ borderColor: "var(--border-hairline)" }}
                    onClick={(e) => e.stopPropagation()}
                  >
                    <div className="flex items-center gap-0.5">
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() => onMove(idx, -1)}
                        title={dict.studioLive.moveLeft}
                        className="ui-radius-sm p-1 hover:bg-[var(--bg-hover)] disabled:opacity-30"
                      >
                        <ArrowLeft className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        disabled={idx === steps.length - 1}
                        onClick={() => onMove(idx, 1)}
                        title={dict.studioLive.moveRight}
                        className="ui-radius-sm p-1 hover:bg-[var(--bg-hover)] disabled:opacity-30"
                      >
                        <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>
                    <div className="flex items-center gap-0.5">
                      <button
                        type="button"
                        onClick={() => onDuplicate(idx)}
                        title={dict.studioLive.duplicateStep}
                        className="ui-radius-sm p-1 hover:bg-[var(--bg-hover)]"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        <Copy className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onRemove(idx)}
                        title={dict.scenario.removeStep}
                        className="ui-radius-sm p-1 hover:bg-[var(--danger-crimson-soft)]"
                        style={{ color: "var(--danger-crimson)" }}
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                </div>
              </motion.div>
            </React.Fragment>
          );
        })}

        {/* Final Connector to Output */}
        <FlowConnector
          insertIndex={steps.length}
          tools={tools}
          labelForTool={labelForTool}
          onInsert={onInsertAt}
          running={running}
        />

        {/* Output Destination Node */}
        <div
          className="glass-card ui-radius-lg relative flex w-[148px] shrink-0 flex-col border p-3"
          style={{
            borderColor: "color-mix(in srgb, var(--ready-emerald) 60%, var(--border-strong))",
            boxShadow: "0 6px 20px -10px var(--ready-emerald-soft)",
          }}
        >
          <span
            className="absolute -left-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2"
            style={{
              backgroundColor: "var(--ready-emerald)",
              borderColor: "var(--bg-canvas)",
            }}
          />
          <div className="mb-1.5 flex items-center gap-2">
            <span
              className="ui-radius-sm flex h-6 w-6 items-center justify-center"
              style={{ backgroundColor: "var(--ready-emerald)", color: "#FFFFFF" }}
            >
              <FolderOutput className="h-3.5 w-3.5" />
            </span>
            <span className="text-[11px] font-semibold uppercase tracking-wide" style={{ color: "var(--ready-emerald)" }}>
              {dict.phase5.nodeOutput}
            </span>
          </div>
          <div className="font-mono-num truncate text-[11.5px] font-medium" title={outDir}>
            {baseName(outDir)}
          </div>
        </div>
      </div>
    </div>
  );
};
