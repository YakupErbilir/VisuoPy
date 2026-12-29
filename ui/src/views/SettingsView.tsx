import React, { useMemo, useRef, useState } from "react";
import { motion } from "motion/react";
import * as Switch from "@radix-ui/react-switch";
import {
  AlertTriangle,
  Archive,
  Check,
  CheckCircle2,
  Download,
  ExternalLink,
  FolderOpen,
  Keyboard,
  RotateCcw,
  Trash2,
  Upload,
} from "lucide-react";
import {
  FovealReticleIcon,
  GaborGratingIcon,
  HarmonicBatchIcon,
  HarmonicEnhanceIcon,
  HarmonicFlatIcon,
  HarmonicLiquidIcon,
  HarmonicModelIcon,
  HarmonicPaletteIcon,
  HarmonicPlayIcon,
  HarmonicSearchIcon,
  HarmonicSettingsIcon,
  HarmonicSingleIcon,
  NeuroWorkflowIcon,
} from "../components/common/NeuroIcons";
import { API_BASE, api } from "../api/client";
import type {
  AccentPreset,
  AmbientFxMode,
  CornerRadius,
  GlowIntensity,
  IconStyle,
  PanelId,
  SurfaceStyle,
} from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { KineticTabs } from "../components/common/KineticTabs";
import { handleCursorGlowLeave, handleCursorGlowMove } from "../hooks/useCursorGlow";
import { DEFAULT_KEYBINDINGS, useWorkbench } from "../context/WorkbenchContext";
import { SUPPORTED_LANGS, useI18n } from "../i18n";

const ACCENT_PALETTES: {
  id: AccentPreset;
  swatch: string;
  labelKey:
    | "accentCobalt"
    | "accentAmber"
    | "accentEmerald"
    | "accentCrimson"
    | "accentIris"
    | "accentGraphite";
  descKey:
    | "accentCobaltDesc"
    | "accentAmberDesc"
    | "accentEmeraldDesc"
    | "accentCrimsonDesc"
    | "accentIrisDesc"
    | "accentGraphiteDesc";
}[] = [
  { id: "iris", swatch: "linear-gradient(135deg, #6366F1 0%, #A855F7 100%)", labelKey: "accentIris", descKey: "accentIrisDesc" },
  { id: "cobalt", swatch: "linear-gradient(135deg, #2563EB 0%, #06B6D4 100%)", labelKey: "accentCobalt", descKey: "accentCobaltDesc" },
  { id: "emerald", swatch: "linear-gradient(135deg, #10B981 0%, #14B8A6 100%)", labelKey: "accentEmerald", descKey: "accentEmeraldDesc" },
  { id: "amber", swatch: "linear-gradient(135deg, #D97706 0%, #F59E0B 100%)", labelKey: "accentAmber", descKey: "accentAmberDesc" },
  { id: "crimson", swatch: "linear-gradient(135deg, #E11D48 0%, #FB7185 100%)", labelKey: "accentCrimson", descKey: "accentCrimsonDesc" },
  { id: "graphite", swatch: "linear-gradient(135deg, #64748B 0%, #94A3B8 100%)", labelKey: "accentGraphite", descKey: "accentGraphiteDesc" },
];

type SettingsTab = "general" | "appearance" | "shortcuts";

const STARTUP_PANELS: PanelId[] = [
  "scenario",
  "python_lab",
  "analyzer",
  "editor",
  "smart_studio",
  "iqe",
  "morph",
  "resizer",
  "renamer",
  "ai_classification",
  "hash",
  "calculator",
  "profile",
];

const SHORTCUT_KEYS = [
  "command_palette",
  "log_drawer",
  "toggle_sidebar",
  "panel_guide",
  "toggle_file_mode",
] as const;

function normalizeComboFromEvent(e: KeyboardEvent): string | null {
  const key = e.key;
  if (key === "Control" || key === "Shift" || key === "Alt" || key === "Meta") {
    return null;
  }
  const mods: string[] = [];
  if (e.ctrlKey || e.metaKey) mods.push("Ctrl");
  if (e.altKey) mods.push("Alt");
  if (e.shiftKey && key.length > 1) mods.push("Shift");
  const normalizedKey = key.length === 1 ? key.toUpperCase() : key;
  return [...mods, normalizedKey].join("+");
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const SettingsView: React.FC = () => {
  const {
    theme,
    setTheme,
    highContrast,
    setHighContrast,
    fontScale,
    setFontScale,
    changeLanguage,
    cacheRoot,
    installedCount,
    totalCount,
    setActivePanel,
    sidecarOnline,
    settings,
    preferences,
    updatePreferences,
    reloadSettings,
    openInExplorer,
    pushNotification,
  } = useWorkbench();
  const { dict, lang, fmt } = useI18n();

  const [tab, setTab] = useState<SettingsTab>("general");
  const [search, setSearch] = useState("");
  const [capturingKey, setCapturingKey] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [sampleMode, setSampleMode] = useState<"single" | "batch">("batch");

  const zipInputRef = useRef<HTMLInputElement | null>(null);
  const jsonInputRef = useRef<HTMLInputElement | null>(null);

  const q = search.trim().toLowerCase();
  const matches = (keywords: string) => !q || keywords.toLowerCase().includes(q);

  const kb = preferences.keybindings ?? DEFAULT_KEYBINDINGS;

  // Live conflict map for keyboard shortcuts
  const conflicts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const k of SHORTCUT_KEYS) {
      const val = (kb[k] ?? DEFAULT_KEYBINDINGS[k] ?? "").toLowerCase();
      if (!val) continue;
      counts[val] = (counts[val] ?? 0) + 1;
    }
    const set = new Set<string>();
    for (const k of SHORTCUT_KEYS) {
      const val = (kb[k] ?? DEFAULT_KEYBINDINGS[k] ?? "").toLowerCase();
      if (val && (counts[val] ?? 0) > 1) set.add(k);
    }
    return set;
  }, [kb]);

  const actionLabel = (key: (typeof SHORTCUT_KEYS)[number]): string => {
    switch (key) {
      case "command_palette":
        return dict.phase5.actCommandPalette;
      case "log_drawer":
        return dict.phase5.actLogDrawer;
      case "toggle_sidebar":
        return dict.phase5.actToggleSidebar;
      case "panel_guide":
        return dict.phase5.actPanelGuide;
      case "toggle_file_mode":
        return dict.phase5.actToggleFileMode;
    }
  };

  const handleDownloadBackup = async () => {
    try {
      const blob = await api.downloadBackupZip();
      downloadBlob(blob, `visuopy_backup_${new Date().toISOString().slice(0, 10)}.zip`);
      setStatusMsg(dict.phase5.backupDoneMsg);
      pushNotification({ level: "success", title: dict.phase5.backupZipBtn, message: dict.phase5.backupDoneMsg });
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleRestoreZip = async (file: File | undefined) => {
    if (!file) return;
    try {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]!);
      const b64 = btoa(bin);
      await api.restoreBackupZip(b64);
      await reloadSettings();
      setStatusMsg(dict.phase5.restoreDoneMsg);
      pushNotification({ level: "success", title: dict.phase5.restoreZipBtn, message: dict.phase5.restoreDoneMsg });
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleExportJson = async () => {
    try {
      const res = await api.exportSettingsJson();
      const blob = new Blob([JSON.stringify(res.config, null, 2)], { type: "application/json" });
      downloadBlob(blob, "visuopy_settings.json");
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleImportJson = async (file: File | undefined) => {
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Record<string, unknown>;
      await api.importSettingsJson(parsed);
      await reloadSettings();
      setStatusMsg(dict.phase5.restoreDoneMsg);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleClearCache = async () => {
    try {
      const res = await api.clearTempCache();
      setStatusMsg(`${dict.phase5.cacheClearedMsg} ${res.deleted}`);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const dirs = settings?.directories;
  const fieldCls = "font-mono-num h-8 border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none";

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto p-6">
      <div className="mx-auto flex w-full max-w-[860px] flex-col gap-5">
        {/* Header + Search */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
          <div>
            <h2 className="font-display text-[19px] font-semibold">{dict.settings.title}</h2>
            <p className="mt-1 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
              {dict.settings.subtitle}
            </p>
          </div>
          <div className="relative">
            <HarmonicSearchIcon className="pointer-events-none absolute top-2 left-2.5 h-4 w-4" style={{ color: "var(--text-muted)" }} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={dict.phase5.searchPlaceholder}
              className="h-8 w-[220px] border bg-[var(--bg-canvas)] pr-2.5 pl-8 text-[12px] outline-none"
              style={{ borderColor: "var(--border-hairline)" }}
            />
          </div>
        </div>

        {/* 3 Kinetic Tabs */}
        <KineticTabs<SettingsTab>
          layoutId="settings-tabs-pill"
          value={tab}
          onChange={setTab}
          items={[
            { id: "general", label: dict.phase5.tabGeneral, icon: HarmonicSettingsIcon, color: "var(--group-analysis)" },
            { id: "appearance", label: dict.phase5.tabAppearance, icon: HarmonicPaletteIcon, color: "var(--group-stimulus)" },
            { id: "shortcuts", label: dict.phase5.tabShortcuts, icon: Keyboard, color: "var(--group-system)" },
          ]}
        />

        {statusMsg && (
          <div className="border px-3 py-2 text-[12px]" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--accent)", color: "var(--text-primary)" }}>
            {statusMsg}
          </div>
        )}

        {/* TAB 1: GENERAL & PROCESSING */}
        {tab === "general" && (
          <div className="flex flex-col gap-5">
            {matches(`${dict.phase5.startupPanel} ${dict.phase5.autosave} startup`) && (
              <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="text-[13px] font-semibold">{dict.phase5.startupPanel}</span>
                  <select
                    value={preferences.startup_panel}
                    onChange={(e) => void updatePreferences({ startup_panel: e.target.value as PanelId })}
                    className={fieldCls}
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    {STARTUP_PANELS.map((pid) => (
                      <option key={pid} value={pid}>
                        {dict.panels[pid]}
                      </option>
                    ))}
                  </select>
                </div>
                <label className="flex items-center gap-2 text-[12px]">
                  <input
                    type="checkbox"
                    checked={preferences.autosave}
                    onChange={(e) => void updatePreferences({ autosave: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.phase5.autosave}</span>
                </label>
              </section>
            )}

            {matches(`${dict.phase5.defaultFolders} folder path input output`) && (
              <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="text-[13px] font-semibold">{dict.phase5.defaultFolders}</div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <FolderPathField
                    label={dict.batch.inputFolder}
                    value={preferences.default_input_folder}
                    onChange={(v) => void updatePreferences({ default_input_folder: v })}
                  />
                  <FolderPathField
                    label={dict.batch.outputFolder}
                    value={preferences.default_output_folder}
                    onChange={(v) => void updatePreferences({ default_output_folder: v })}
                  />
                </div>
              </section>
            )}

            {matches(`${dict.phase5.processingRules} ${dict.phase5.stopOnError} ${dict.phase5.overwriteFiles}`) && (
              <section className="flex flex-col gap-2.5 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="text-[13px] font-semibold">{dict.phase5.processingRules}</div>
                <label className="flex items-center gap-2 text-[12px]">
                  <input
                    type="checkbox"
                    checked={preferences.stop_on_error}
                    onChange={(e) => void updatePreferences({ stop_on_error: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.phase5.stopOnError}</span>
                </label>
                <label className="flex items-center gap-2 text-[12px]" style={{ color: "var(--danger-crimson)" }}>
                  <input
                    type="checkbox"
                    checked={preferences.overwrite_files}
                    onChange={(e) => void updatePreferences({ overwrite_files: e.target.checked })}
                    className="accent-[var(--danger-crimson)]"
                  />
                  <span>{dict.phase5.overwriteFiles}</span>
                </label>
                {preferences.overwrite_files && (
                  <p className="text-[11px]" style={{ color: "var(--danger-crimson)" }}>
                    {dict.phase5.overwriteWarn}
                  </p>
                )}
              </section>
            )}

            {matches(`${dict.phase5.logSettings} log retention level`) && (
              <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="text-[13px] font-semibold">{dict.phase5.logSettings}</div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.logLevel}</span>
                    <select
                      value={preferences.log_level}
                      onChange={(e) => void updatePreferences({ log_level: e.target.value as "info" | "debug" | "error" })}
                      className={fieldCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      <option value="info">INFO</option>
                      <option value="debug">DEBUG</option>
                      <option value="error">ERROR</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.logKeepDays}</span>
                    <input
                      type="number"
                      min={1}
                      max={90}
                      value={preferences.log_keep_days}
                      onChange={(e) => void updatePreferences({ log_keep_days: Number(e.target.value) })}
                      className={fieldCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                  </label>
                  <label className="flex items-end pb-1.5 gap-2 text-[12px]">
                    <input
                      type="checkbox"
                      checked={preferences.log_to_file}
                      onChange={(e) => void updatePreferences({ log_to_file: e.target.checked })}
                      className="accent-[var(--accent)]"
                    />
                    <span>{dict.phase5.logToFile}</span>
                  </label>
                </div>
              </section>
            )}

            {matches(`${dict.phase5.backupRestoreTitle} zip json cache backup restore`) && (
              <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center gap-2 text-[13px] font-semibold">
                  <Archive className="h-4 w-4" style={{ color: "var(--accent)" }} />
                  {dict.phase5.backupRestoreTitle}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={!sidecarOnline}
                    onClick={() => void handleDownloadBackup()}
                    className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                    style={{ backgroundColor: "var(--accent)", borderColor: "var(--accent)", color: "#FFFFFF" }}
                  >
                    <Download className="h-3.5 w-3.5" /> {dict.phase5.backupZipBtn}
                  </button>
                  <button
                    type="button"
                    disabled={!sidecarOnline}
                    onClick={() => zipInputRef.current?.click()}
                    className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                  >
                    <Upload className="h-3.5 w-3.5" /> {dict.phase5.restoreZipBtn}
                  </button>
                  <button
                    type="button"
                    disabled={!sidecarOnline}
                    onClick={() => void handleExportJson()}
                    className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                  >
                    <Download className="h-3.5 w-3.5" /> {dict.phase5.exportJsonBtn}
                  </button>
                  <button
                    type="button"
                    disabled={!sidecarOnline}
                    onClick={() => jsonInputRef.current?.click()}
                    className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                  >
                    <Upload className="h-3.5 w-3.5" /> {dict.phase5.importJsonBtn}
                  </button>
                  <button
                    type="button"
                    disabled={!sidecarOnline}
                    onClick={() => void handleClearCache()}
                    className="ml-auto inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                    style={{ borderColor: "var(--gate-amber-border)", color: "var(--gate-amber)" }}
                  >
                    <Trash2 className="h-3.5 w-3.5" /> {dict.phase5.clearTempCacheBtn}
                  </button>
                </div>
                <input
                  ref={zipInputRef}
                  type="file"
                  accept=".zip"
                  className="hidden"
                  onChange={(e) => {
                    void handleRestoreZip(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <input
                  ref={jsonInputRef}
                  type="file"
                  accept=".json"
                  className="hidden"
                  onChange={(e) => {
                    void handleImportJson(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
              </section>
            )}

            {/* Model Manager Card */}
            {matches(`${dict.settings.modelManagerCardTitle} model ai cache`) && (
              <section
                className="flex flex-wrap items-center justify-between gap-4 border p-4"
                style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-strong)" }}
              >
                <div className="flex items-start gap-3">
                  <HarmonicModelIcon className="mt-0.5 h-5 w-5 shrink-0" style={{ color: "var(--accent)" }} />
                  <div>
                    <div className="font-display text-[14px] font-semibold">
                      {dict.settings.modelManagerCardTitle}
                    </div>
                    <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                      {dict.settings.modelManagerCardDesc}
                    </p>
                    <span className="font-mono-num mt-1.5 inline-block text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {fmt(dict.modelManager.installedProgress, { installed: installedCount, total: totalCount })}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setActivePanel("models")}
                  className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
                  style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--accent)", color: "var(--text-primary)" }}
                >
                  <span>{dict.settings.openManager}</span>
                  <ExternalLink className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                </button>
              </section>
            )}

            {/* Data Directories + Sidecar */}
            {matches(`${dict.phase5.dataDirs} config profiles scenarios logs sidecar`) && (
              <section className="flex flex-col gap-2.5 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center justify-between">
                  <span className="text-[13px] font-semibold">{dict.phase5.dataDirs}</span>
                  <span
                    className="font-mono-num text-[11px] font-medium"
                    style={{ color: sidecarOnline ? "var(--ready-emerald)" : "var(--danger-crimson)" }}
                  >
                    {API_BASE} · {sidecarOnline ? dict.common.sidecarOnline : dict.common.sidecarOffline}
                  </span>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {[
                    { label: dict.phase5.dirConfig, path: dirs?.config_dir },
                    { label: dict.phase5.dirProfiles, path: dirs?.profiles_dir },
                    { label: dict.phase5.dirScenarios, path: dirs?.scenarios_dir },
                    { label: dict.phase5.dirLogs, path: dirs?.logs_dir },
                    { label: dict.phase5.dirHfCache, path: cacheRoot },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className="flex items-center justify-between gap-2 border px-2.5 py-2"
                      style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
                    >
                      <div className="min-w-0">
                        <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>{item.label}</div>
                        <div className="font-mono-num truncate text-[11px]">{item.path || "—"}</div>
                      </div>
                      {item.path && (
                        <button
                          type="button"
                          onClick={() => void openInExplorer(item.path!)}
                          className="shrink-0 border p-1"
                          style={{ borderColor: "var(--border-hairline)" }}
                        >
                          <FolderOpen className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}

        {/* TAB 2: APPEARANCE & BEHAVIOR */}
        {tab === "appearance" && (
          <div className="flex flex-col gap-5">
            {/* Live Theme & Surface Studio */}
            {matches(
              `${dict.themeStudio.studioTitle} ${dict.themeStudio.accentTitle} ${dict.themeStudio.surfaceTitle} ${dict.themeStudio.radiusTitle} ${dict.themeStudio.iconStyleTitle} ${dict.themeStudio.glowTitle} tema cam liquid glass gradient renk ikon`
            ) && (
              <section
                className="glass-card flex flex-col gap-5 border p-5"
                style={{ borderColor: "var(--border-strong)" }}
              >
                <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-3" style={{ borderColor: "var(--border-hairline)" }}>
                  <div className="flex items-start gap-2.5">
                    <span
                      className="ui-radius-md flex h-8 w-8 shrink-0 items-center justify-center border"
                      style={{
                        background: "var(--accent-soft)",
                        borderColor: "color-mix(in srgb, var(--accent) 40%, transparent)",
                        color: "var(--accent)",
                      }}
                    >
                      <HarmonicPaletteIcon className="h-4 w-4" />
                    </span>
                    <div>
                      <h3 className="font-display text-[15px] font-semibold">
                        {dict.themeStudio.studioTitle}
                      </h3>
                      <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                        {dict.themeStudio.studioSubtitle}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void updatePreferences({
                        accent_preset: "iris",
                        surface_style: "glass",
                        corner_radius: "balanced",
                        icon_style: "chromatic",
                        glow_intensity: "subtle",
                        ambient_fx: "both",
                        animations: true,
                        motion_profile: "normal",
                      })
                    }
                    className="tactile-press ui-radius-md inline-flex h-7.5 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium hover:border-[var(--accent)]"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-hairline)",
                      color: "var(--text-secondary)",
                    }}
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    {dict.themeStudio.resetAppearance}
                  </button>
                </div>

                {/* 6 Accent Spectrum Palettes */}
                <div className="flex flex-col gap-2">
                  <div>
                    <div className="text-[12.5px] font-semibold">{dict.themeStudio.accentTitle}</div>
                    <p className="text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                      {dict.themeStudio.accentDesc}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    {ACCENT_PALETTES.map((pal) => {
                      const active = (preferences.accent_preset || "iris") === pal.id;
                      return (
                        <button
                          key={pal.id}
                          type="button"
                          onClick={() => void updatePreferences({ accent_preset: pal.id })}
                          onPointerMove={handleCursorGlowMove}
                          onPointerLeave={handleCursorGlowLeave}
                          className="cursor-glow-surface tactile-press ui-radius-md surface-transition flex items-center gap-2.5 border p-2.5 text-left"
                          style={{
                            backgroundColor: active
                              ? "var(--accent-soft)"
                              : "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
                            borderColor: active ? "var(--accent)" : "var(--border-hairline)",
                            boxShadow: active
                              ? "0 4px 14px -4px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 110%), transparent)"
                              : undefined,
                          }}
                        >
                          <span
                            className="ui-radius-sm relative flex h-7 w-7 shrink-0 items-center justify-center shadow-inner"
                            style={{ background: pal.swatch }}
                          >
                            {active && <Check className="h-3.5 w-3.5 text-white drop-shadow" strokeWidth={2.8} />}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[12px] font-semibold">
                              {dict.themeStudio[pal.labelKey]}
                            </span>
                            <span className="block truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                              {dict.themeStudio[pal.descKey]}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Surface Finish + Corner Radius + Icon Style + Glow */}
                <div className="grid gap-4 sm:grid-cols-2">
                  {/* Surface Finish */}
                  <div className="flex flex-col gap-2">
                    <div>
                      <div className="text-[12.5px] font-semibold">{dict.themeStudio.surfaceTitle}</div>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {dict.themeStudio.surfaceDesc}
                      </p>
                    </div>
                    <KineticTabs<SurfaceStyle>
                      layoutId="studio-surface-pill"
                      size="sm"
                      fullWidth
                      value={preferences.surface_style || "glass"}
                      onChange={(val) => void updatePreferences({ surface_style: val })}
                      items={[
                        { id: "flat", label: dict.themeStudio.surfaceFlat, icon: HarmonicFlatIcon },
                        { id: "glass", label: dict.themeStudio.surfaceGlass, icon: HarmonicBatchIcon },
                        { id: "liquid", label: dict.themeStudio.surfaceLiquid, icon: HarmonicLiquidIcon },
                      ]}
                    />
                  </div>

                  {/* Corner Radius */}
                  <div className="flex flex-col gap-2">
                    <div>
                      <div className="text-[12.5px] font-semibold">{dict.themeStudio.radiusTitle}</div>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {dict.themeStudio.radiusDesc}
                      </p>
                    </div>
                    <KineticTabs<CornerRadius>
                      layoutId="studio-radius-pill"
                      size="sm"
                      fullWidth
                      value={preferences.corner_radius || "balanced"}
                      onChange={(val) => void updatePreferences({ corner_radius: val })}
                      items={[
                        { id: "sharp", label: dict.themeStudio.radiusSharp },
                        { id: "balanced", label: dict.themeStudio.radiusBalanced },
                        { id: "soft", label: dict.themeStudio.radiusSoft },
                      ]}
                    />
                  </div>

                  {/* Icon Colorization */}
                  <div className="flex flex-col gap-2">
                    <div>
                      <div className="text-[12.5px] font-semibold">{dict.themeStudio.iconStyleTitle}</div>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {dict.themeStudio.iconStyleDesc}
                      </p>
                    </div>
                    <KineticTabs<IconStyle>
                      layoutId="studio-icons-pill"
                      size="sm"
                      fullWidth
                      value={preferences.icon_style || "chromatic"}
                      onChange={(val) => void updatePreferences({ icon_style: val })}
                      items={[
                        { id: "chromatic", label: dict.themeStudio.iconChromatic, icon: HarmonicPaletteIcon },
                        { id: "mono", label: dict.themeStudio.iconMono, icon: HarmonicFlatIcon },
                      ]}
                    />
                  </div>

                  {/* Glow & Sheen Intensity */}
                  <div className="flex flex-col gap-2">
                    <div>
                      <div className="text-[12.5px] font-semibold">{dict.themeStudio.glowTitle}</div>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {dict.themeStudio.glowDesc}
                      </p>
                    </div>
                    <KineticTabs<GlowIntensity>
                      layoutId="studio-glow-pill"
                      size="sm"
                      fullWidth
                      value={preferences.glow_intensity || "subtle"}
                      onChange={(val) => void updatePreferences({ glow_intensity: val })}
                      items={[
                        { id: "off", label: dict.themeStudio.glowOff },
                        { id: "subtle", label: dict.themeStudio.glowSubtle },
                        { id: "vivid", label: dict.themeStudio.glowVivid, icon: HarmonicEnhanceIcon },
                      ]}
                    />
                  </div>
                </div>

                {/* Layer 1 Ambient Background Motion Selector */}
                <div className="flex flex-col gap-2">
                  <div>
                    <div className="text-[12.5px] font-semibold">{dict.themeStudio.ambientFxTitle}</div>
                    <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {dict.themeStudio.ambientFxDesc}
                    </p>
                  </div>
                  <KineticTabs<AmbientFxMode>
                    layoutId="studio-ambient-fx-pill"
                    size="sm"
                    fullWidth
                    value={preferences.ambient_fx || "both"}
                    onChange={(val) => void updatePreferences({ ambient_fx: val })}
                    items={[
                      { id: "off", label: dict.themeStudio.ambientOff },
                      { id: "waves", label: dict.themeStudio.ambientWaves },
                      { id: "synaptic", label: dict.themeStudio.ambientSynaptic },
                      { id: "both", label: dict.themeStudio.ambientBoth, icon: HarmonicEnhanceIcon },
                    ]}
                  />
                </div>

                {/* Interactive Live Preview Stage */}
                <div
                  onPointerMove={handleCursorGlowMove}
                  onPointerLeave={handleCursorGlowLeave}
                  className="cursor-glow-surface ui-radius-lg flex flex-col gap-3 border p-4"
                  style={{
                    backgroundColor: "color-mix(in srgb, var(--bg-canvas) 68%, transparent)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em]" style={{ color: "var(--text-muted)" }}>
                      {dict.themeStudio.livePreviewTitle}
                    </span>
                    <span
                      className="ui-radius-pill inline-flex items-center gap-1.5 border px-2 py-0.5 text-[10.5px] font-medium"
                      style={{
                        backgroundColor: "var(--ready-emerald-soft)",
                        borderColor: "color-mix(in srgb, var(--ready-emerald) 45%, transparent)",
                        color: "var(--ready-emerald)",
                      }}
                    >
                      <span className="live-beacon h-1.5 w-1.5 rounded-full" style={{ color: "var(--ready-emerald)" }}>
                        <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--ready-emerald)" }} />
                      </span>
                      {dict.themeStudio.livePreviewBadge}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    {/* Interactive Sample Single/Batch Toggle */}
                    <div
                      className="ui-radius-pill relative flex h-8 items-center border p-0.5"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-strong)",
                      }}
                    >
                      {(
                        [
                          { id: "single" as const, label: dict.desktop.modeSingle, Icon: HarmonicSingleIcon },
                          { id: "batch" as const, label: dict.desktop.modeBatch, Icon: HarmonicBatchIcon },
                        ]
                      ).map((opt) => {
                        const active = sampleMode === opt.id;
                        const OptIcon = opt.Icon;
                        return (
                          <button
                            key={opt.id}
                            type="button"
                            onClick={() => setSampleMode(opt.id)}
                            className="tactile-press ui-radius-pill relative flex h-full items-center gap-1.5 px-3 text-[11px] font-semibold"
                            style={{ color: active ? "#FFFFFF" : "var(--text-secondary)" }}
                          >
                            {active && (
                              <motion.span
                                layoutId="studio-sample-mode"
                                transition={{ type: "spring", stiffness: 460, damping: 32 }}
                                className="ui-radius-pill pointer-events-none absolute inset-0"
                                style={{
                                  background:
                                    opt.id === "single"
                                      ? "var(--single-gradient)"
                                      : "var(--accent-gradient)",
                                }}
                              />
                            )}
                            <OptIcon className="relative z-10 h-3 w-3" />
                            <span className="relative z-10">{opt.label}</span>
                          </button>
                        );
                      })}
                    </div>

                    {/* Chromatic Group Icons */}
                    <div className="flex items-center gap-2">
                      {[
                        { Icon: NeuroWorkflowIcon, color: "var(--group-workbench)", soft: "var(--group-workbench-soft)" },
                        { Icon: GaborGratingIcon, color: "var(--group-stimulus)", soft: "var(--group-stimulus-soft)" },
                        { Icon: FovealReticleIcon, color: "var(--group-analysis)", soft: "var(--group-analysis-soft)" },
                        { Icon: HarmonicModelIcon, color: "var(--group-system)", soft: "var(--group-system-soft)" },
                      ].map((g, idx) => (
                        <span
                          key={idx}
                          className="ui-radius-md flex h-8 w-8 items-center justify-center border"
                          style={{
                            backgroundColor: g.soft,
                            borderColor: "color-mix(in srgb, var(--border-strong) 70%, transparent)",
                            color: g.color,
                          }}
                        >
                          <g.Icon className="h-4 w-4" />
                        </span>
                      ))}
                    </div>

                    <button
                      type="button"
                      className="btn-spectrum tactile-press ui-radius-md inline-flex h-8 items-center gap-1.5 border px-3.5 text-[11.5px] font-semibold"
                    >
                      <HarmonicPlayIcon className="h-3.5 w-3.5" />
                      {dict.themeStudio.sampleAction}
                    </button>
                  </div>

                  {/* Living Progress Shimmer Bar */}
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span style={{ color: "var(--text-secondary)" }}>
                        {dict.themeStudio.sampleProgress}
                      </span>
                      <span className="font-mono-num font-semibold" style={{ color: "var(--accent)" }}>
                        68%
                      </span>
                    </div>
                    <div
                      className="ui-radius-pill h-2.5 w-full overflow-hidden border p-[1px]"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div
                        className="progress-shimmer ui-radius-pill h-full w-[68%]"
                        style={{ background: "var(--accent-gradient)" }}
                      />
                    </div>
                  </div>
                </div>
              </section>
            )}
            {matches(`${dict.settings.language} language dil`) && (
              <section className="flex flex-wrap items-center justify-between gap-4 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div>
                  <div className="text-[13.5px] font-semibold">{dict.settings.language}</div>
                  <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>{dict.settings.languageDesc}</p>
                </div>
                <KineticTabs
                  layoutId="settings-lang-pill"
                  size="sm"
                  value={lang}
                  onChange={(code) => changeLanguage(code)}
                  items={SUPPORTED_LANGS.map((l) => ({ id: l.code, label: l.label }))}
                />
              </section>
            )}

            {matches(`${dict.settings.theme} theme darkroom daylight`) && (
              <section className="flex flex-wrap items-center justify-between gap-4 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div>
                  <div className="text-[13.5px] font-semibold">{dict.settings.theme}</div>
                  <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>{dict.settings.themeDesc}</p>
                </div>
                <KineticTabs<"darkroom" | "daylight">
                  layoutId="settings-theme-pill"
                  size="sm"
                  value={theme}
                  onChange={(opt) => setTheme(opt)}
                  items={[
                    { id: "darkroom", label: dict.common.themeDarkroom },
                    { id: "daylight", label: dict.common.themeDaylight },
                  ]}
                />
              </section>
            )}

            {matches(`${dict.settings.highContrast} contrast`) && (
              <section className="flex items-center justify-between gap-4 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div>
                  <div className="text-[13.5px] font-semibold">{dict.settings.highContrast}</div>
                  <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>{dict.settings.highContrastDesc}</p>
                </div>
                <Switch.Root
                  checked={highContrast}
                  onCheckedChange={setHighContrast}
                  className="relative inline-flex h-5 w-9 shrink-0 items-center border"
                  style={{
                    backgroundColor: highContrast ? "var(--accent)" : "var(--bg-canvas)",
                    borderColor: highContrast ? "var(--accent)" : "var(--border-strong)",
                  }}
                >
                  <Switch.Thumb
                    className="block h-3.5 w-3.5 transition-transform"
                    style={{
                      backgroundColor: highContrast ? "#FFFFFF" : "var(--text-muted)",
                      transform: highContrast ? "translateX(17px)" : "translateX(2px)",
                    }}
                  />
                </Switch.Root>
              </section>
            )}

            {matches(`${dict.settings.fontScale} ${dict.phase5.densityLabel} font density`) && (
              <section className="flex flex-wrap items-center justify-between gap-4 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div>
                  <div className="text-[13.5px] font-semibold">{dict.settings.fontScale} / {dict.phase5.densityLabel}</div>
                  <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>{dict.settings.fontScaleDesc}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <KineticTabs<"90" | "100" | "110">
                    layoutId="settings-font-scale-pill"
                    size="sm"
                    value={Math.abs(fontScale - 0.9) < 0.02 ? "90" : Math.abs(fontScale - 1.1) < 0.02 ? "110" : "100"}
                    onChange={(v) => setFontScale(Number(v) / 100)}
                    items={[
                      { id: "90", label: "90%" },
                      { id: "100", label: "100%" },
                      { id: "110", label: "110%" },
                    ]}
                  />
                  <KineticTabs<"compact" | "normal" | "comfortable">
                    layoutId="settings-density-pill"
                    size="sm"
                    value={preferences.density}
                    onChange={(d) => void updatePreferences({ density: d })}
                    items={[
                      { id: "compact", label: dict.phase5.densityCompact },
                      { id: "normal", label: dict.phase5.densityNormal },
                      { id: "comfortable", label: dict.phase5.densityComfortable },
                    ]}
                  />
                </div>
              </section>
            )}

            {matches(`${dict.phase5.animationsLabel} ${dict.phase5.motionProfile} animation motion`) && (
              <section className="flex flex-wrap items-center justify-between gap-4 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <label className="flex items-center gap-2 text-[13px] font-semibold">
                  <input
                    type="checkbox"
                    checked={preferences.animations}
                    onChange={(e) => void updatePreferences({ animations: e.target.checked })}
                    className="accent-[var(--accent)]"
                  />
                  <span>{dict.phase5.animationsLabel}</span>
                </label>
                <select
                  value={preferences.motion_profile}
                  disabled={!preferences.animations}
                  onChange={(e) => void updatePreferences({ motion_profile: e.target.value as "reduced" | "normal" | "expressive" })}
                  className={fieldCls}
                  style={{ borderColor: "var(--border-hairline)" }}
                >
                  <option value="reduced">{dict.phase5.motionReduced}</option>
                  <option value="normal">{dict.phase5.motionNormal}</option>
                  <option value="expressive">{dict.phase5.motionExpressive}</option>
                </select>
              </section>
            )}

            {matches(`${dict.phase5.toastSection} toast notification ${dict.phase5.tableRowCap}`) && (
              <section className="flex flex-col gap-3 border p-4" style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}>
                <div className="text-[13px] font-semibold">{dict.phase5.toastSection}</div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="flex items-center gap-2 text-[12px]">
                    <input
                      type="checkbox"
                      checked={preferences.toast_enabled}
                      onChange={(e) => void updatePreferences({ toast_enabled: e.target.checked })}
                      className="accent-[var(--accent)]"
                    />
                    <span>{dict.phase5.toastEnabled}</span>
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.toastDurationSec}</span>
                    <input
                      type="number"
                      min={2}
                      max={10}
                      disabled={!preferences.toast_enabled}
                      value={Math.round((preferences.toast_duration_ms || 4500) / 1000)}
                      onChange={(e) => void updatePreferences({ toast_duration_ms: Math.max(2, Math.min(10, Number(e.target.value))) * 1000 })}
                      className={fieldCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>{dict.phase5.tableRowCap}</span>
                    <input
                      type="number"
                      min={500}
                      max={50000}
                      step={500}
                      value={preferences.table_row_cap}
                      onChange={(e) => void updatePreferences({ table_row_cap: Number(e.target.value) })}
                      className={fieldCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                  </label>
                </div>
              </section>
            )}
          </div>
        )}

        {/* TAB 3: KEYBOARD SHORTCUTS */}
        {tab === "shortcuts" && (
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-[13px] font-semibold">
                <Keyboard className="h-4 w-4" style={{ color: "var(--accent)" }} />
                {dict.phase5.tabShortcuts}
              </div>
              <button
                type="button"
                onClick={() => void updatePreferences({ keybindings: { ...DEFAULT_KEYBINDINGS } })}
                className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
                style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
              >
                <RotateCcw className="h-3.5 w-3.5" /> {dict.phase5.shortcutResetAll}
              </button>
            </div>

            <div className="overflow-hidden border" style={{ borderColor: "var(--border-hairline)" }}>
              <table className="w-full border-collapse text-left text-[12px]">
                <thead style={{ backgroundColor: "var(--bg-elevated)" }}>
                  <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                    <th className="px-3 py-2 font-semibold">{dict.phase5.shortcutAction}</th>
                    <th className="px-3 py-2 font-semibold">{dict.phase5.shortcutCombo}</th>
                    <th className="px-3 py-2 font-semibold">{dict.phase5.shortcutStatus}</th>
                  </tr>
                </thead>
                <tbody>
                  {SHORTCUT_KEYS.map((key) => {
                    const label = actionLabel(key);
                    if (!matches(`${label} ${key} ${kb[key] ?? ""}`)) return null;
                    const isCapturing = capturingKey === key;
                    const hasConflict = conflicts.has(key);
                    const combo = kb[key] ?? DEFAULT_KEYBINDINGS[key] ?? "";
                    return (
                      <tr key={key} className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                        <td className="px-3 py-2 font-medium">{label}</td>
                        <td className="px-3 py-2">
                          <input
                            readOnly
                            data-shortcut-capture="true"
                            value={isCapturing ? dict.phase5.shortcutPressKeys : combo}
                            onFocus={() => setCapturingKey(key)}
                            onBlur={() => setCapturingKey(null)}
                            onKeyDown={(e) => {
                              e.preventDefault();
                              e.stopPropagation();
                              if (e.key === "Escape") {
                                setCapturingKey(null);
                                (e.target as HTMLInputElement).blur();
                                return;
                              }
                              const nextCombo = normalizeComboFromEvent(e.nativeEvent);
                              if (!nextCombo) return;
                              void updatePreferences({ keybindings: { ...kb, [key]: nextCombo } });
                              setCapturingKey(null);
                              (e.target as HTMLInputElement).blur();
                            }}
                            className="font-mono-num h-8 w-44 cursor-pointer border bg-[var(--bg-canvas)] px-2.5 text-center text-[12px] outline-none"
                            style={{
                              borderColor: isCapturing
                                ? "var(--accent)"
                                : hasConflict
                                  ? "var(--danger-crimson)"
                                  : "var(--border-hairline)",
                            }}
                          />
                        </td>
                        <td className="px-3 py-2">
                          {hasConflict ? (
                            <span className="inline-flex items-center gap-1 text-[11.5px] font-medium" style={{ color: "var(--danger-crimson)" }}>
                              <AlertTriangle className="h-3.5 w-3.5" /> {dict.phase5.shortcutConflict}
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[11.5px] font-medium" style={{ color: "var(--ready-emerald)" }}>
                              <CheckCircle2 className="h-3.5 w-3.5" /> {dict.phase5.shortcutOk}
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
