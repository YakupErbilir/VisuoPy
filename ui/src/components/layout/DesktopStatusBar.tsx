import React, { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ChevronDown,
  ChevronUp,
  FolderOpen,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import {
  HarmonicProfileIcon,
  HarmonicPulseIcon,
  HarmonicTerminalIcon,
} from "../common/NeuroIcons";
import { VisuoPyLogo } from "../common/VisuoPyLogo";
import type { LogLevel } from "../../api/types";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";

function levelColor(level: LogLevel): string {
  if (level === "success") return "var(--ready-emerald)";
  if (level === "error") return "var(--danger-crimson)";
  if (level === "warn") return "var(--gate-amber)";
  return "var(--accent)";
}

function formatLogTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour12: false });
  } catch {
    return iso;
  }
}

export const DesktopStatusBar: React.FC = () => {
  const {
    activePanel,
    setActivePanel,
    fileMode,
    settings,
    activeProfile,
    sidecarOnline,
    jobs,
    logs,
    logDrawerOpen,
    setLogDrawerOpen,
    refreshLogs,
    clearLogs,
    cacheRoot,
    openInExplorer,
  } = useWorkbench();
  const { dict } = useI18n();

  const [levelFilter, setLevelFilter] = useState<"all" | LogLevel>("all");

  const activeJobCount = jobs.filter(
    (j) => j.status === "running" || j.status === "queued"
  ).length;

  const filteredLogs =
    levelFilter === "all" ? logs : logs.filter((entry) => entry.level === levelFilter);

  const isSingle = fileMode === "single";

  return (
    <div className="relative z-20 flex shrink-0 flex-col">
      <AnimatePresence initial={false}>
        {logDrawerOpen && (
          <motion.section
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 210, opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            className="glass-shell flex shrink-0 flex-col overflow-hidden border-t"
            style={{
              borderColor: "var(--border-strong)",
            }}
          >
            {/* Drawer Toolbar */}
            <div
              className="flex h-8 shrink-0 items-center justify-between gap-2 border-b px-3 text-[11px]"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <div className="flex min-w-0 items-center gap-2">
                <HarmonicTerminalIcon className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                <span className="truncate font-semibold">{dict.desktop.logDrawerTitle}</span>
                <div
                  className="ui-radius-sm flex items-center border p-0.5"
                  style={{
                    backgroundColor: "color-mix(in srgb, var(--bg-canvas) 80%, transparent)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  {(["all", "info", "success", "warn", "error"] as const).map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => setLevelFilter(lvl)}
                      className="ui-radius-sm px-1.5 py-0.5 text-[10px] font-medium uppercase"
                      style={{
                        backgroundColor:
                          levelFilter === lvl ? "var(--bg-elevated)" : "transparent",
                        color:
                          levelFilter === lvl
                            ? lvl === "all"
                              ? "var(--text-primary)"
                              : levelColor(lvl)
                            : "var(--text-muted)",
                      }}
                    >
                      {lvl === "all" ? dict.desktop.logFilterAll : lvl}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => void refreshLogs()}
                  title={dict.common.retry}
                  className="tactile-press ui-radius-sm flex h-6 items-center gap-1 border px-1.5 text-[10.5px] hover:opacity-85"
                  style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
                >
                  <RefreshCw className="h-3 w-3" />
                </button>
                {cacheRoot && (
                  <button
                    type="button"
                    onClick={() => void openInExplorer(cacheRoot)}
                    title={dict.desktop.openCacheFolder}
                    className="tactile-press ui-radius-sm flex h-6 items-center gap-1 border px-2 text-[10.5px] hover:opacity-85"
                    style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
                  >
                    <FolderOpen className="h-3 w-3" />
                    <span className="hidden sm:inline">{dict.desktop.openCacheFolder}</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void clearLogs()}
                  title={dict.desktop.clearLogs}
                  className="tactile-press ui-radius-sm flex h-6 items-center gap-1 border px-2 text-[10.5px] hover:opacity-85"
                  style={{ borderColor: "var(--border-hairline)", color: "var(--danger-crimson)" }}
                >
                  <Trash2 className="h-3 w-3" />
                  <span className="hidden sm:inline">{dict.desktop.clearLogs}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setLogDrawerOpen(false)}
                  title={dict.common.close}
                  className="tactile-press ui-radius-sm flex h-6 w-6 items-center justify-center border hover:opacity-85"
                  style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            </div>

            {/* Drawer Body */}
            <div
              className="selectable font-mono-num flex-1 overflow-y-auto px-3 py-1.5 text-[11px]"
              style={{ backgroundColor: "color-mix(in srgb, var(--bg-canvas) 88%, transparent)" }}
            >
              {filteredLogs.length === 0 ? (
                <div className="py-6 text-center" style={{ color: "var(--text-muted)" }}>
                  {dict.desktop.logDrawerEmpty}
                </div>
              ) : (
                <div className="flex flex-col gap-0.5">
                  {filteredLogs.map((entry) => (
                    <div
                      key={entry.id}
                      className="flex items-start gap-2 border-b py-1 last:border-b-0"
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      <span className="shrink-0" style={{ color: "var(--text-muted)" }}>
                        {formatLogTime(entry.timestamp)}
                      </span>
                      <span
                        className="w-[56px] shrink-0 font-semibold uppercase"
                        style={{ color: levelColor(entry.level) }}
                      >
                        {entry.level}
                      </span>
                      <span className="w-[92px] shrink-0 truncate" style={{ color: "var(--text-secondary)" }}>
                        {entry.source}
                      </span>
                      <span className="min-w-0 flex-1 break-words" style={{ color: "var(--text-primary)" }}>
                        {entry.message}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      {/* Fixed 30px Glass Status Bar */}
      <footer
        className="glass-shell flex h-[30px] shrink-0 items-center justify-between gap-3 border-t px-3 text-[11px]"
        style={{
          borderColor: "var(--border-hairline)",
          color: "var(--text-secondary)",
        }}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={() => setActivePanel("about")}
            title={dict.appName}
            className="tactile-press inline-flex shrink-0 items-center justify-center rounded-[5px] hover:opacity-90"
          >
            <VisuoPyLogo size={16} />
          </button>
          <span className="truncate font-medium" style={{ color: "var(--text-primary)" }}>
            {dict.panels[activePanel]}
          </span>
          <span
            className="ui-radius-pill border px-2 py-0 text-[10px] font-semibold"
            style={{
              background: isSingle ? "var(--single-gradient)" : "var(--accent-soft)",
              borderColor: isSingle
                ? "transparent"
                : "color-mix(in srgb, var(--accent) 40%, var(--border-hairline))",
              color: isSingle ? "#FFFFFF" : "var(--accent)",
            }}
          >
            {isSingle ? dict.desktop.modeSingle : dict.desktop.modeBatch}
          </span>
          <button
            type="button"
            onClick={() => setActivePanel("profile")}
            className="hidden items-center gap-1.5 hover:opacity-85 sm:inline-flex"
            style={{ color: "var(--text-muted)" }}
            title={dict.profile.manageProfiles}
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: activeProfile?.color || "var(--accent)" }}
            />
            <HarmonicProfileIcon className="h-3 w-3" />
            <span className="max-w-[140px] truncate">
              {activeProfile?.display_name || settings?.active_user || "default"}
            </span>
          </button>
        </div>

        <div className="flex shrink-0 items-center gap-3">
          {activeJobCount > 0 && (
            <span
              className="font-mono-num inline-flex items-center gap-1 font-semibold"
              style={{ color: "var(--accent)" }}
            >
              <HarmonicPulseIcon className="h-3 w-3 animate-pulse" />
              {activeJobCount}
            </span>
          )}

          <button
            type="button"
            onClick={() => setLogDrawerOpen(!logDrawerOpen)}
            className="tactile-press ui-radius-sm inline-flex h-[20px] items-center gap-1.5 border px-1.5 text-[10.5px] hover:opacity-90"
            style={{
              backgroundColor: logDrawerOpen
                ? "var(--accent-soft)"
                : "color-mix(in srgb, var(--bg-canvas) 80%, transparent)",
              borderColor: logDrawerOpen ? "var(--accent)" : "var(--border-hairline)",
              color: logDrawerOpen ? "var(--text-primary)" : "var(--text-secondary)",
            }}
          >
            <HarmonicTerminalIcon className="h-3 w-3" style={{ color: logDrawerOpen ? "var(--accent)" : undefined }} />
            <span className="font-mono-num">{logs.length}</span>
            <kbd className="hidden text-[9.5px] md:inline" style={{ color: "var(--text-muted)" }}>
              Ctrl+L
            </kbd>
            {logDrawerOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronUp className="h-3 w-3" />}
          </button>

          <kbd
            className="font-mono-num ui-radius-sm hidden border px-1 text-[9.5px] lg:inline"
            style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
          >
            Ctrl+K
          </kbd>

          <span
            className={sidecarOnline ? "live-beacon h-2 w-2 rounded-full" : "inline-flex h-2 w-2 rounded-full"}
            title={sidecarOnline ? dict.common.sidecarOnline : dict.common.sidecarOffline}
            style={{
              color: sidecarOnline ? "var(--ready-emerald)" : "var(--danger-crimson)",
            }}
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{
                backgroundColor: sidecarOnline
                  ? "var(--ready-emerald)"
                  : "var(--danger-crimson)",
              }}
            />
          </span>
        </div>
      </footer>
    </div>
  );
};
