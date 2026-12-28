import React, { useEffect, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  BookmarkPlus,
  CheckCircle2,
  GitBranch,
  List,
  Plus,
  Share2,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import type {
  FsInspectResponse,
  SavedScenario,
  ScenarioStepInput,
  ScenarioValidationResponse,
} from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { ModelGatePill } from "../components/models/ModelGatePill";
import {
  ScenarioNodeCanvas,
  type ScenarioToolKey,
} from "../components/scenario/ScenarioNodeCanvas";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { useI18n } from "../i18n";

const SUPPORTED_TOOLS: readonly ScenarioToolKey[] = [
  "resizer",
  "renamer",
  "editor",
  "analyzer",
  "image_quality_enhancer",
  "smart_studio",
  "ai_classification",
] as const;

type ToolKey = ScenarioToolKey;

const TERMINAL_ONLY = new Set(["ai_classification"]);

const IQE_MODEL_KEYS = ["aura_sr", "pft_sr", "restormer", "scunet", "fftformer", "swinir"] as const;

interface LocalStep {
  uid: string;
  tool: ToolKey;
  params: Record<string, unknown>;
  presetName?: string;
}

export const ScenarioWorkbenchView: React.FC = () => {
  const { modelsByKey, sidecarOnline, jobs, trackJob, activeProfile } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict } = useI18n();

  const [inDir, setInDir] = useState("");
  const [outDir, setOutDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);

  const getStepModelKey = (step: LocalStep): string | null => {
    if (step.tool === "smart_studio") {
      if (step.params.enable_bg_remove === false) return null;
      return String(step.params.bg_model_key ?? "birefnet_general");
    }
    if (step.tool === "image_quality_enhancer") {
      return String(step.params.model_key ?? "restormer");
    }
    if (step.tool === "ai_classification") {
      const m = String(step.params.method ?? step.params.mode ?? "rules").toLowerCase();
      if (m === "ai") return "siglip";
      if (m === "rtdetr") return "rtdetr";
      return null;
    }
    return null;
  };
  const [toolToAdd, setToolToAdd] = useState<ToolKey>("resizer");
  const [viewMode, setViewMode] = useState<"list" | "graph">("graph");
  const [selectedStepUid, setSelectedStepUid] = useState<string | null>("s1");
  const [steps, setSteps] = useState<LocalStep[]>([
    { uid: "s1", tool: "resizer", params: { format: "PNG", width: 512, height: 512 } },
    { uid: "s2", tool: "editor", params: { do_lum: true, lum_val: 50 } },
    { uid: "s3", tool: "analyzer", params: { export_format: "both" } },
  ]);

  const [presetsByTool, setPresetsByTool] = useState<
    Record<string, Record<string, Record<string, unknown>>>
  >({});

  const [validation, setValidation] = useState<ScenarioValidationResponse | null>(null);
  const [validating, setValidating] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [runErr, setRunErr] = useState<string | null>(null);

  const [savedScenarios, setSavedScenarios] = useState<SavedScenario[]>([]);
  const [selectedSaved, setSelectedSaved] = useState("");
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [shareOpen, setShareOpen] = useState(false);
  const [shareVisibility, setShareVisibility] = useState<"private" | "shared" | "public">("private");
  const [shareWith, setShareWith] = useState("");

  // Pre-flight modal
  const [preflightOpen, setPreflightOpen] = useState(false);
  const [preflightLoading, setPreflightLoading] = useState(false);
  const [preflightReport, setPreflightReport] = useState<ScenarioValidationResponse | null>(null);
  const [preflightInspect, setPreflightInspect] = useState<FsInspectResponse | null>(null);

  useEffect(() => {
    if (!sidecarOnline) return;
    api
      .listScenarios()
      .then((res) => setSavedScenarios(res.scenarios ?? []))
      .catch(() => setSavedScenarios([]));
  }, [sidecarOnline]);

  // Fetch presets lazily for each tool currently used in the chain
  useEffect(() => {
    if (!sidecarOnline) return;
    const tools = Array.from(new Set(steps.map((s) => s.tool)));
    for (const t of tools) {
      if (t in presetsByTool) continue;
      const apiToolKey = t === "image_quality_enhancer" ? "iqe" : t;
      api
        .getPresets(apiToolKey)
        .then((res) => {
          setPresetsByTool((prev) => ({ ...prev, [t]: res.presets ?? {} }));
        })
        .catch(() => {
          setPresetsByTool((prev) => ({ ...prev, [t]: {} }));
        });
    }
  }, [steps, sidecarOnline, presetsByTool]);

  const handleSaveScenario = async () => {
    const clean = saveName.trim();
    if (!clean) return;
    const res = await api.saveScenario({
      name: clean,
      steps: steps.map((s) => ({ tool: s.tool, params: s.params })),
      in_dir: inDir.trim(),
      out_dir: outDir.trim(),
    });
    setSavedScenarios(res.scenarios ?? []);
    setSelectedSaved(clean);
    setSaveName("");
    setSaveOpen(false);
  };

  const handleLoadScenario = (name: string) => {
    setSelectedSaved(name);
    const sc = savedScenarios.find((s) => s.name === name);
    if (!sc) return;
    setInDir(sc.in_dir || "");
    setOutDir(sc.out_dir || "");
    setShareVisibility(sc.visibility ?? "private");
    setShareWith((sc.shared_with ?? []).join(", "));
    setSteps(
      sc.steps.map((st, idx) => ({
        uid: `loaded_${idx}_${Date.now()}`,
        tool: (SUPPORTED_TOOLS.includes(st.tool as ToolKey) ? st.tool : "resizer") as ToolKey,
        params: st.params ?? {},
      }))
    );
    setValidation(null);
  };

  const handleDeleteScenario = async () => {
    if (!selectedSaved) return;
    const res = await api.deleteScenario(selectedSaved);
    setSavedScenarios(res.scenarios ?? []);
    setSelectedSaved("");
  };

  const handleSaveSharing = async () => {
    if (!selectedSaved) return;
    const users = shareWith
      .split(",")
      .map((u) => u.trim())
      .filter(Boolean);
    const res = await api.updateScenarioSharing(selectedSaved, {
      visibility: shareVisibility,
      shared_with: users,
    });
    setSavedScenarios(res.scenarios ?? []);
    setShareOpen(false);
  };

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;

  const defaultParamsForTool = (t: ToolKey): Record<string, unknown> =>
    t === "resizer"
      ? { format: "PNG", width: 512, height: 512 }
      : t === "renamer"
        ? { rename_mode: 0 }
        : t === "editor"
          ? { do_lum: true, lum_val: 50 }
          : t === "analyzer"
            ? { export_format: "both" }
            : t === "smart_studio"
              ? { output_format: "png", enable_bg_remove: true }
              : t === "image_quality_enhancer"
                ? { model_key: "restormer" }
                : { method: "rule" };

  const insertStepAt = (index: number, tool: ToolKey) => {
    const uid = `step_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`;
    const nextStep: LocalStep = { uid, tool, params: defaultParamsForTool(tool) };
    setSteps((prev) => {
      const clamped = Math.max(0, Math.min(prev.length, index));
      return [...prev.slice(0, clamped), nextStep, ...prev.slice(clamped)];
    });
    setSelectedStepUid(uid);
    setValidation(null);
  };

  const addStep = () => {
    insertStepAt(steps.length, toolToAdd);
  };

  const duplicateStep = (index: number) => {
    const src = steps[index];
    if (!src) return;
    const uid = `step_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`;
    const copy: LocalStep = {
      uid,
      tool: src.tool,
      params: { ...src.params },
      presetName: src.presetName,
    };
    setSteps((prev) => [...prev.slice(0, index + 1), copy, ...prev.slice(index + 1)]);
    setSelectedStepUid(uid);
    setValidation(null);
  };

  const reorderStep = (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx) return;
    setSteps((prev) => {
      if (fromIdx < 0 || fromIdx >= prev.length || toIdx < 0 || toIdx >= prev.length) return prev;
      const next = [...prev];
      const [moved] = next.splice(fromIdx, 1);
      if (!moved) return prev;
      next.splice(toIdx, 0, moved);
      return next;
    });
    setValidation(null);
  };

  const moveStep = (index: number, delta: -1 | 1) => {
    const target = index + delta;
    if (target < 0 || target >= steps.length) return;
    setSteps((prev) => {
      const next = [...prev];
      const item = next[index];
      const other = next[target];
      if (!item || !other) return prev;
      next[index] = other;
      next[target] = item;
      return next;
    });
    setValidation(null);
  };

  const removeStep = (index: number) => {
    setSteps((prev) => prev.filter((_, i) => i !== index));
    setValidation(null);
  };

  const updateStepParam = (index: number, key: string, value: unknown) => {
    setSteps((prev) =>
      prev.map((s, i) => (i === index ? { ...s, params: { ...s.params, [key]: value } } : s))
    );
    setValidation(null);
  };

  const applyPresetToStep = (index: number, tool: ToolKey, presetName: string) => {
    if (!presetName) return;
    const p = presetsByTool[tool]?.[presetName];
    if (!p) return;
    setSteps((prev) =>
      prev.map((s, i) =>
        i === index ? { ...s, presetName, params: { ...s.params, ...p } } : s
      )
    );
    setValidation(null);
  };

  const runValidation = async () => {
    setValidating(true);
    setRunErr(null);
    try {
      const payload: { steps: ScenarioStepInput[]; in_dir?: string; out_dir?: string } = {
        steps: steps.map((s) => ({ tool: s.tool, params: s.params })),
        in_dir: inDir.trim() || undefined,
        out_dir: outDir.trim() || undefined,
      };
      const res = await api.validateScenario(payload);
      setValidation(res);
    } finally {
      setValidating(false);
    }
  };

  const openPreflight = async () => {
    setPreflightOpen(true);
    setPreflightLoading(true);
    setRunErr(null);
    try {
      const [valRes, insRes] = await Promise.all([
        api.validateScenario({
          steps: steps.map((s) => ({ tool: s.tool, params: s.params })),
          in_dir: inDir.trim(),
          out_dir: outDir.trim(),
        }),
        api.inspectFolder(inDir.trim()),
      ]);
      setPreflightReport(valRes);
      setValidation(valRes);
      setPreflightInspect(insRes);
    } catch (e) {
      setRunErr(e instanceof Error ? e.message : String(e));
      setPreflightOpen(false);
    } finally {
      setPreflightLoading(false);
    }
  };

  const confirmAndRunScenario = async () => {
    setPreflightOpen(false);
    setRunErr(null);
    try {
      const res = await api.runScenario({
        steps: steps.map((s) => ({ tool: s.tool, params: s.params })),
        input_dir: inDir.trim(),
        output_dir: outDir.trim(),
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "scenario", dict.scenario.title);
    } catch (e) {
      setRunErr(e instanceof Error ? e.message : String(e));
    }
  };

  const labelForTool = (t: ToolKey): string => {
    if (t === "image_quality_enhancer") return dict.panels.iqe;
    return dict.panels[t as keyof typeof dict.panels] ?? t;
  };

  const topToolEntry = activeProfile?.favorite_tools
    ? Object.entries(activeProfile.favorite_tools).sort((a, b) => b[1] - a[1])[0]
    : undefined;

  const selectedGraphIdx = selectedStepUid ? steps.findIndex((s) => s.uid === selectedStepUid) : -1;

  const renderStepQuickControls = (step: LocalStep, idx: number) => {
    const toolPresets = presetsByTool[step.tool] ?? {};
    const presetNames = Object.keys(toolPresets);
    const defaultModelKey = getStepModelKey(step);
    const defaultModelMissing = defaultModelKey && !modelsByKey[defaultModelKey]?.installed;

    return (
      <div className="flex flex-wrap items-center gap-3 text-[12px]">
        <label className="flex items-center gap-1.5">
          <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.loadStepPreset}:</span>
          <select
            value={step.presetName ?? ""}
            onChange={(e) => applyPresetToStep(idx, step.tool, e.target.value)}
            className="h-7 max-w-[170px] border px-2 text-[11.5px]"
            style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
          >
            <option value="">
              {presetNames.length === 0 ? dict.phase5.noToolPresets : "—"}
            </option>
            {presetNames.map((pn) => (
              <option key={pn} value={pn}>
                {pn}
              </option>
            ))}
          </select>
        </label>

        {step.tool === "renamer" && (
          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-secondary)" }}>{dict.scenario.renamerMode}:</span>
            <select
              value={Number(step.params.rename_mode ?? 0)}
              onChange={(e) => updateStepParam(idx, "rename_mode", Number(e.target.value))}
              className="h-7 border px-2 text-[11.5px]"
              style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              <option value={0}>{dict.scenario.renamerStandard}</option>
              <option value={1}>{dict.scenario.renamerExcel}</option>
            </select>
          </label>
        )}

        {(step.tool === "resizer" || step.tool === "smart_studio") && (
          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-secondary)" }}>{dict.scenario.outputFormat}:</span>
            <select
              value={String(
                step.tool === "resizer" ? step.params.format ?? "PNG" : step.params.output_format ?? "png"
              )}
              onChange={(e) =>
                updateStepParam(idx, step.tool === "resizer" ? "format" : "output_format", e.target.value)
              }
              className="font-mono-num h-7 border px-2 text-[11.5px]"
              style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              <option value="PNG">PNG</option>
              <option value="JPEG">JPEG</option>
              <option value="WEBP">WEBP</option>
              <option value="TIFF">TIFF</option>
            </select>
          </label>
        )}

        {step.tool === "analyzer" && (
          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-secondary)" }}>{dict.batch.exportFormat}:</span>
            <select
              value={String(step.params.export_format ?? "both")}
              onChange={(e) => updateStepParam(idx, "export_format", e.target.value)}
              className="font-mono-num h-7 border px-2 text-[11.5px]"
              style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              <option value="both">{dict.batch.exportBoth}</option>
              <option value="csv">CSV</option>
              <option value="xlsx">XLSX</option>
            </select>
          </label>
        )}

        {step.tool === "ai_classification" && (
          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-secondary)" }}>{dict.batch.method}:</span>
            <select
              value={String(step.params.method ?? step.params.mode ?? "rule")}
              onChange={(e) => {
                const v = e.target.value;
                updateStepParam(idx, "method", v);
              }}
              className="font-mono-num h-7 border px-2 text-[11.5px]"
              style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              <option value="rule">{dict.phase4.modeRules}</option>
              <option value="excel">{dict.phase4.modeExcel}</option>
              <option value="ai">{dict.ext.modeAi}</option>
              <option value="rtdetr">{dict.phase4.modeRtdetr}</option>
            </select>
          </label>
        )}

        {step.tool === "image_quality_enhancer" && (
          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-secondary)" }}>Model:</span>
            <select
              value={String(step.params.model_key ?? "restormer")}
              onChange={(e) => updateStepParam(idx, "model_key", e.target.value)}
              className="font-mono-num h-7 border px-2 text-[11.5px]"
              style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
            >
              {IQE_MODEL_KEYS.map((mk) => (
                <option key={mk} value={mk}>
                  {mk}
                </option>
              ))}
            </select>
          </label>
        )}

        {defaultModelKey && defaultModelMissing && (
          <ModelGatePill modelKey={defaultModelKey} compact />
        )}
      </div>
    );
  };

  const preflightBlocked =
    !preflightReport ||
    !preflightReport.ok ||
    (preflightInspect ? preflightInspect.image_count <= 0 : false);

  return (
    <div className="flex h-full min-h-0">
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex max-w-[940px] flex-col gap-5">
          {/* Header */}
          <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
            <div>
              <h2 className="font-display text-[19px] font-semibold">{dict.scenario.title}</h2>
              <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                {dict.scenario.subtitle}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <select
                value={selectedSaved}
                onChange={(e) => e.target.value && handleLoadScenario(e.target.value)}
                className="h-8 max-w-[180px] border px-2 text-[12px]"
                style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
              >
                <option value="">{dict.gap.savedScenarios} ({savedScenarios.length})</option>
                {savedScenarios.map((sc) => (
                  <option key={sc.name} value={sc.name}>
                    {sc.name}
                  </option>
                ))}
              </select>

              <Popover.Root open={saveOpen} onOpenChange={setSaveOpen}>
                <Popover.Trigger asChild>
                  <button
                    type="button"
                    disabled={!sidecarOnline || steps.length === 0}
                    className="inline-flex h-8 items-center gap-1 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                  >
                    <BookmarkPlus className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                    <span>{dict.gap.saveScenario}</span>
                  </button>
                </Popover.Trigger>
                <Popover.Portal>
                  <Popover.Content
                    align="end"
                    sideOffset={6}
                    className="z-50 flex w-[250px] flex-col gap-2 border p-3"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                  >
                    <input
                      autoFocus
                      value={saveName}
                      onChange={(e) => setSaveName(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void handleSaveScenario();
                      }}
                      placeholder={dict.gap.scenarioName}
                      className="h-8 border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none"
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <button
                      type="button"
                      disabled={!saveName.trim()}
                      onClick={() => void handleSaveScenario()}
                      className="h-7 border text-[11.5px] font-semibold disabled:opacity-45"
                      style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}
                    >
                      {dict.common.save}
                    </button>
                  </Popover.Content>
                </Popover.Portal>
              </Popover.Root>

              {selectedSaved && (
                <>
                  <Popover.Root open={shareOpen} onOpenChange={setShareOpen}>
                    <Popover.Trigger asChild>
                      <button
                        type="button"
                        title={dict.phase5.sharingLabel}
                        className="inline-flex h-8 items-center gap-1 border px-2 text-[11.5px]"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                      >
                        <Share2 className="h-3.5 w-3.5" />
                      </button>
                    </Popover.Trigger>
                    <Popover.Portal>
                      <Popover.Content
                        align="end"
                        sideOffset={6}
                        className="z-50 flex w-[260px] flex-col gap-2.5 border p-3 text-[12px]"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                      >
                        <div className="font-semibold">{dict.profile.scenariosTitle}</div>
                        <select
                          value={shareVisibility}
                          onChange={(e) => setShareVisibility(e.target.value as typeof shareVisibility)}
                          className="h-8 border bg-[var(--bg-canvas)] px-2 text-[12px]"
                          style={{ borderColor: "var(--border-hairline)" }}
                        >
                          <option value="private">{dict.profile.visibilityPrivate}</option>
                          <option value="shared">{dict.profile.visibilityShared}</option>
                          <option value="public">{dict.profile.visibilityPublic}</option>
                        </select>
                        {shareVisibility === "shared" && (
                          <input
                            value={shareWith}
                            onChange={(e) => setShareWith(e.target.value)}
                            placeholder={dict.profile.sharedWithLabel}
                            className="h-8 border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none"
                            style={{ borderColor: "var(--border-hairline)" }}
                          />
                        )}
                        <button
                          type="button"
                          onClick={() => void handleSaveSharing()}
                          className="h-7 border text-[11.5px] font-semibold"
                          style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}
                        >
                          {dict.profile.saveSharing}
                        </button>
                      </Popover.Content>
                    </Popover.Portal>
                  </Popover.Root>
                  <button
                    type="button"
                    onClick={() => void handleDeleteScenario()}
                    title={dict.gap.deleteScenario}
                    className="flex h-8 w-8 items-center justify-center border"
                    style={{ borderColor: "var(--border-hairline)", color: "var(--danger-crimson)" }}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </>
              )}
            </div>
          </div>

          {/* Profile Metrics Strip */}
          {activeProfile && (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="glass-card border px-3 py-2" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.statActiveProfile}</div>
                <div className="truncate text-[13px] font-semibold">{activeProfile.display_name}</div>
              </div>
              <div className="glass-card border px-3 py-2" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.statRuns}</div>
                <div className="font-mono-num text-[14px] font-semibold" style={{ color: "var(--accent)" }}>{activeProfile.usage_stats?.total_runs ?? 0}</div>
              </div>
              <div className="glass-card border px-3 py-2" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.statProcessed}</div>
                <div className="font-mono-num text-[14px] font-semibold" style={{ color: "var(--ready-emerald)" }}>{activeProfile.usage_stats?.total_processed ?? 0}</div>
              </div>
              <div className="glass-card border px-3 py-2" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.statTopTool}</div>
                <div className="font-mono-num truncate text-[13px] font-semibold" style={{ color: "var(--group-stimulus)" }}>
                  {topToolEntry ? `${topToolEntry[0]} (${topToolEntry[1]})` : "—"}
                </div>
              </div>
            </div>
          )}

          {/* Directories */}
          <div className="grid gap-3 sm:grid-cols-2">
            <FolderPathField
              label={dict.scenario.inputDir}
              value={inDir}
              onChange={(v) => {
                setInDir(v);
                setValidation(null);
              }}
              inspect
            />
            <FolderPathField
              label={dict.scenario.outputDir}
              value={outDir}
              onChange={(v) => {
                setOutDir(v);
                setValidation(null);
              }}
            />
          </div>

          {/* Add step + View Toggle */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={toolToAdd}
                onChange={(e) => setToolToAdd(e.target.value as ToolKey)}
                className="h-8 border px-2.5 text-[12.5px]"
                style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
              >
                {SUPPORTED_TOOLS.map((tool) => (
                  <option key={tool} value={tool}>
                    {labelForTool(tool)}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={addStep}
                className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
                style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
              >
                <Plus className="h-3.5 w-3.5" />
                {dict.scenario.addStep}
              </button>
            </div>

            <KineticTabs<"graph" | "list">
              layoutId="scenario-view-pill"
              size="sm"
              value={viewMode}
              onChange={setViewMode}
              items={[
                { id: "graph", label: dict.phase5.viewGraph, icon: GitBranch, color: "var(--group-workbench)" },
                { id: "list", label: dict.phase5.viewList, icon: List },
              ]}
            />
          </div>

          {/* Steps: List OR Flow Graph */}
          {steps.length === 0 ? (
            <div className="border p-6 text-center text-[12.5px]" style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}>
              {dict.scenario.emptySteps}
            </div>
          ) : viewMode === "list" ? (
            <div className="border-t" style={{ borderColor: "var(--border-hairline)" }}>
              {steps.map((step, idx) => (
                <div
                  key={step.uid}
                  className="flex flex-col gap-2 border-b px-2 py-3"
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span
                        className="font-mono-num flex h-6 w-6 items-center justify-center border text-[11px] font-semibold"
                        style={{ borderColor: "var(--border-strong)", backgroundColor: "var(--bg-elevated)" }}
                      >
                        {idx + 1}
                      </span>
                      <span className="text-[13px] font-semibold">{labelForTool(step.tool)}</span>
                      {TERMINAL_ONLY.has(step.tool) && (
                        <span className="border px-1.5 py-0 text-[10px]" style={{ borderColor: "var(--gate-amber-border)", color: "var(--gate-amber)" }}>
                          {dict.scenario.terminalBadge}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1">
                      <button type="button" disabled={idx === 0} onClick={() => moveStep(idx, -1)} title={dict.scenario.moveUp} className="border p-1 disabled:opacity-35" style={{ borderColor: "var(--border-hairline)" }}>
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" disabled={idx === steps.length - 1} onClick={() => moveStep(idx, 1)} title={dict.scenario.moveDown} className="border p-1 disabled:opacity-35" style={{ borderColor: "var(--border-hairline)" }}>
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" onClick={() => removeStep(idx)} title={dict.scenario.removeStep} className="border p-1" style={{ borderColor: "var(--border-hairline)", color: "var(--danger-crimson)" }}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="pl-8">{renderStepQuickControls(step, idx)}</div>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <ScenarioNodeCanvas
                steps={steps}
                tools={SUPPORTED_TOOLS}
                terminalTools={TERMINAL_ONLY}
                selectedUid={selectedStepUid}
                onSelect={setSelectedStepUid}
                onInsertAt={insertStepAt}
                onMove={moveStep}
                onReorder={reorderStep}
                onDuplicate={duplicateStep}
                onRemove={removeStep}
                labelForTool={labelForTool}
                getStepModelKey={getStepModelKey}
                modelsByKey={modelsByKey}
                inDir={inDir}
                outDir={outDir}
                running={Boolean(activeJob && (activeJob.status === "running" || activeJob.status === "queued"))}
              />

              {selectedGraphIdx >= 0 && steps[selectedGraphIdx] && (
                <div className="glass-card flex flex-col gap-2.5 border p-4" style={{ borderColor: "var(--border-strong)" }}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12.5px] font-semibold">
                      {dict.phase5.editStepParams} — #{selectedGraphIdx + 1} {labelForTool(steps[selectedGraphIdx]!.tool)}
                    </span>
                    <div className="flex gap-1">
                      <button type="button" disabled={selectedGraphIdx === 0} onClick={() => moveStep(selectedGraphIdx, -1)} className="tactile-press ui-radius-sm border p-1 disabled:opacity-35" style={{ borderColor: "var(--border-hairline)" }}>
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" disabled={selectedGraphIdx === steps.length - 1} onClick={() => moveStep(selectedGraphIdx, 1)} className="tactile-press ui-radius-sm border p-1 disabled:opacity-35" style={{ borderColor: "var(--border-hairline)" }}>
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button type="button" onClick={() => removeStep(selectedGraphIdx)} className="tactile-press ui-radius-sm border p-1 hover:bg-[var(--danger-crimson-soft)]" style={{ borderColor: "var(--border-hairline)", color: "var(--danger-crimson)" }}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {renderStepQuickControls(steps[selectedGraphIdx]!, selectedGraphIdx)}
                </div>
              )}
            </div>
          )}

          {/* Validation output */}
          {validation && (
            <div
              className="border p-4"
              style={{
                backgroundColor: validation.ok ? "var(--ready-emerald-soft)" : "var(--danger-crimson-soft)",
                borderColor: validation.ok ? "var(--ready-emerald)" : "var(--danger-crimson)",
              }}
            >
              <div className="flex items-center gap-2 text-[13px] font-semibold">
                {validation.ok ? (
                  <>
                    <CheckCircle2 className="h-4 w-4" style={{ color: "var(--ready-emerald)" }} />
                    <span style={{ color: "var(--ready-emerald)" }}>{dict.scenario.validOk}</span>
                  </>
                ) : (
                  <>
                    <XCircle className="h-4 w-4" style={{ color: "var(--danger-crimson)" }} />
                    <span style={{ color: "var(--danger-crimson)" }}>{dict.scenario.validFail}</span>
                  </>
                )}
              </div>
              {validation.errors.length > 0 && (
                <ul className="mt-2 flex flex-col gap-1 text-[12px]">
                  {validation.errors.map((err, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: "var(--danger-crimson)" }} />
                      <span>{err}</span>
                    </li>
                  ))}
                </ul>
              )}
              {validation.warnings.length > 0 && (
                <ul className="mt-2 flex flex-col gap-1 text-[12px]">
                  {validation.warnings.map((w, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: "var(--gate-amber)" }} />
                      <span>{w}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right pinned glass validate bar */}
      <aside
        className="glass-shell flex w-[280px] shrink-0 flex-col border-l"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div className="flex-1 overflow-y-auto p-4 text-[12px]" style={{ color: "var(--text-secondary)" }}>
          <div className="font-display mb-2 text-[13px] font-semibold" style={{ color: "var(--text-primary)" }}>
            {dict.scenario.sanitizedPreview}
          </div>
          <pre
            className="font-mono-num overflow-x-auto whitespace-pre-wrap break-all border p-2.5 text-[10.5px]"
            style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
          >
            {JSON.stringify(
              validation ? validation.sanitized_steps : steps.map((s) => ({ tool: s.tool, params: s.params })),
              null,
              2
            )}
          </pre>
        </div>

        <div className="flex flex-col gap-2 border-t p-3 pb-0" style={{ borderColor: "var(--border-hairline)" }}>
          <button
            type="button"
            disabled={!sidecarOnline || validating}
            onClick={() => void runValidation()}
            className="flex h-8 w-full items-center justify-center gap-2 border text-[12px] font-medium disabled:opacity-45"
            style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
          >
            {dict.scenario.validateChain}
          </button>
        </div>
        <JobRunBar
          job={activeJob}
          label={dict.batch.runScenario}
          disabled={!inDir.trim() || !outDir.trim() || steps.length === 0}
          onRun={() => void openPreflight()}
          errorMsg={runErr}
        />
      </aside>

      {/* Pre-Flight Confirmation Modal */}
      {preflightOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div
            className="flex w-full max-w-[480px] flex-col gap-4 border p-5"
            style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-display text-[15px] font-semibold">{dict.phase5.preflightTitle}</h3>
                <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                  {dict.phase5.preflightDesc}
                </p>
              </div>
              <button type="button" onClick={() => setPreflightOpen(false)}>
                <X className="h-4 w-4" />
              </button>
            </div>

            {preflightLoading ? (
              <div className="py-6 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                ...
              </div>
            ) : (
              <div className="flex flex-col gap-3 text-[12px]">
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="border p-2.5" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                    <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.preflightImages}</div>
                    <div className="font-mono-num text-[18px] font-semibold">{preflightInspect?.image_count ?? 0}</div>
                  </div>
                  <div className="border p-2.5" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                    <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{dict.phase5.preflightSteps}</div>
                    <div className="font-mono-num text-[18px] font-semibold">{steps.length}</div>
                  </div>
                </div>

                <div
                  className="flex items-center gap-2 border p-2.5 font-medium"
                  style={{
                    backgroundColor: preflightBlocked ? "var(--danger-crimson-soft)" : "var(--ready-emerald-soft)",
                    borderColor: preflightBlocked ? "var(--danger-crimson)" : "var(--ready-emerald)",
                    color: preflightBlocked ? "var(--danger-crimson)" : "var(--ready-emerald)",
                  }}
                >
                  {preflightBlocked ? <XCircle className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />}
                  <span>{preflightBlocked ? dict.phase5.preflightBlocked : dict.phase5.preflightReady}</span>
                </div>

                {preflightReport && preflightReport.errors.length > 0 && (
                  <ul className="flex flex-col gap-1 text-[11.5px]" style={{ color: "var(--danger-crimson)" }}>
                    {preflightReport.errors.map((err, i) => (
                      <li key={i}>• {err}</li>
                    ))}
                  </ul>
                )}
                {preflightReport && preflightReport.warnings.length > 0 && (
                  <ul className="flex flex-col gap-1 text-[11.5px]" style={{ color: "var(--gate-amber)" }}>
                    {preflightReport.warnings.map((w, i) => (
                      <li key={i}>• {w}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div className="flex justify-end gap-2 border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
              <button
                type="button"
                onClick={() => setPreflightOpen(false)}
                className="h-8 border px-3 text-[12px]"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                {dict.common.cancel}
              </button>
              <button
                type="button"
                disabled={preflightLoading || preflightBlocked}
                onClick={() => void confirmAndRunScenario()}
                className="h-8 border px-3.5 text-[12px] font-semibold disabled:opacity-40"
                style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}
              >
                {dict.phase5.preflightConfirm}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
