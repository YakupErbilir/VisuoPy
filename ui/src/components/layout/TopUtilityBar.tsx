import React from "react";
import { motion } from "motion/react";
import * as Popover from "@radix-ui/react-popover";
import {
  Activity,
  Bell,
  FileImage,
  FolderOpen,
  HelpCircle,
  Layers,
  Moon,
  RefreshCw,
  Search,
  Sun,
  X,
} from "lucide-react";
import { useWorkbench } from "../../context/WorkbenchContext";
import { SUPPORTED_LANGS, useI18n } from "../../i18n";
import { NAV_GROUPS } from "./navConfig";

function groupHueVar(groupId?: string): string {
  switch (groupId) {
    case "workbench":
      return "var(--group-workbench)";
    case "stimulusLab":
      return "var(--group-stimulus)";
    case "analysisAi":
      return "var(--group-analysis)";
    case "system":
      return "var(--group-system)";
    default:
      return "var(--accent)";
  }
}

function groupSoftVar(groupId?: string): string {
  switch (groupId) {
    case "workbench":
      return "var(--group-workbench-soft)";
    case "stimulusLab":
      return "var(--group-stimulus-soft)";
    case "analysisAi":
      return "var(--group-analysis-soft)";
    case "system":
      return "var(--group-system-soft)";
    default:
      return "var(--accent-soft)";
  }
}

export const TopUtilityBar: React.FC = () => {
  const {
    activePanel,
    sidecarOnline,
    retryConnection,
    fileMode,
    setFileMode,
    notifications,
    unreadCount,
    markAllNotificationsRead,
    clearNotifications,
    openInExplorer,
    jobs,
    cancelJob,
    theme,
    setTheme,
    changeLanguage,
    setHelpOpen,
    setCommandPaletteOpen,
  } = useWorkbench();
  const { dict, lang } = useI18n();

  const groupDef = NAV_GROUPS.find((g) => g.items.some((i) => i.id === activePanel));
  const panelItem = groupDef?.items.find((i) => i.id === activePanel);
  const PanelIcon = panelItem?.icon;
  const activeJobCount = jobs.filter(
    (j) => j.status === "running" || j.status === "queued"
  ).length;

  const isSingle = fileMode === "single";

  return (
    <header
      className="glass-shell relative z-20 flex h-[48px] shrink-0 items-center justify-between gap-3 border-b px-4"
      style={{
        borderColor: "var(--border-hairline)",
      }}
    >
      {/* Breadcrumb with colored active panel icon badge */}
      <div className="flex min-w-0 items-center gap-2.5 text-[12.5px]">
        {PanelIcon && (
          <span
            className="ui-radius-sm flex h-6 w-6 shrink-0 items-center justify-center border"
            style={{
              backgroundColor: groupSoftVar(groupDef?.id),
              borderColor: "color-mix(in srgb, currentColor 24%, transparent)",
              color: groupHueVar(groupDef?.id),
            }}
          >
            <PanelIcon className="h-3.5 w-3.5" strokeWidth={2} />
          </span>
        )}
        <div className="flex min-w-0 items-center gap-2">
          {groupDef && (
            <>
              <span className="hidden truncate sm:inline" style={{ color: "var(--text-muted)" }}>
                {dict.groups[groupDef.id]}
              </span>
              <span className="hidden sm:inline" style={{ color: "var(--border-strong)" }}>
                /
              </span>
            </>
          )}
          <h1
            className="font-display truncate text-[14.5px] font-semibold"
            style={{ color: "var(--text-primary)" }}
          >
            {dict.panels[activePanel]}
          </h1>
        </div>
      </div>

      {/* Right utility actions */}
      <div className="flex items-center gap-2">
        {/* Larger Kinetic Single / Batch Mode Switch with color spectrum morph */}
        <div
          className="ui-radius-pill relative flex h-8 items-center border p-0.5 transition-shadow"
          style={{
            backgroundColor: "color-mix(in srgb, var(--bg-canvas) 82%, transparent)",
            borderColor: isSingle
              ? "color-mix(in srgb, var(--single-accent) 42%, var(--border-strong))"
              : "color-mix(in srgb, var(--accent) 42%, var(--border-strong))",
            boxShadow: isSingle
              ? "0 0 14px -4px color-mix(in srgb, var(--single-accent) calc(var(--glow-alpha) * 100%), transparent)"
              : "0 0 14px -4px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 100%), transparent)",
          }}
        >
          {(
            [
              { id: "single" as const, label: dict.desktop.modeSingle, Icon: FileImage },
              { id: "batch" as const, label: dict.desktop.modeBatch, Icon: Layers },
            ]
          ).map((opt) => {
            const active = fileMode === opt.id;
            const OptIcon = opt.Icon;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => setFileMode(opt.id)}
                className="tactile-press ui-radius-pill relative flex h-full items-center gap-1.5 px-3 text-[11.5px] font-semibold transition-colors"
                style={{
                  color: active ? "#FFFFFF" : "var(--text-secondary)",
                }}
              >
                {active && (
                  <motion.span
                    layoutId="top-file-mode-pill"
                    transition={{ type: "spring", stiffness: 460, damping: 32 }}
                    className="ui-radius-pill pointer-events-none absolute inset-0"
                    style={{
                      background:
                        opt.id === "single"
                          ? "var(--single-gradient)"
                          : "var(--accent-gradient)",
                      boxShadow:
                        opt.id === "single"
                          ? "0 2px 10px -2px var(--single-glow), inset 0 1px 0 rgba(255,255,255,0.28)"
                          : "0 2px 10px -2px var(--accent-glow), inset 0 1px 0 rgba(255,255,255,0.28)",
                    }}
                  />
                )}
                <OptIcon className="relative z-10 h-3.5 w-3.5" strokeWidth={active ? 2.2 : 1.8} />
                <span className="relative z-10 hidden sm:inline">{opt.label}</span>
              </button>
            );
          })}
        </div>

        {/* Command Palette Trigger */}
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="surface-transition tactile-press ui-radius-md flex h-7.5 items-center gap-2 border px-2.5 text-[11.5px] hover:border-[var(--border-strong)]"
          style={{
            backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
            borderColor: "var(--border-hairline)",
            color: "var(--text-secondary)",
          }}
        >
          <Search className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">{dict.common.search}</span>
          <kbd
            className="font-mono-num ui-radius-sm hidden border px-1 text-[10px] md:inline"
            style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}
          >
            Ctrl+K
          </kbd>
        </button>

        {/* Notification Center Popover */}
        <Popover.Root
          onOpenChange={(open) => {
            if (open && unreadCount > 0) {
              markAllNotificationsRead();
            }
          }}
        >
          <Popover.Trigger asChild>
            <button
              type="button"
              title={dict.desktop.notificationsTitle}
              className="surface-transition tactile-press ui-radius-md relative flex h-7.5 w-7.5 items-center justify-center border"
              style={{
                backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
                borderColor: unreadCount > 0 ? "var(--accent)" : "var(--border-hairline)",
                color: unreadCount > 0 ? "var(--text-primary)" : "var(--text-secondary)",
              }}
            >
              <Bell className="h-3.5 w-3.5" />
              {unreadCount > 0 && (
                <span
                  className="font-mono-num absolute -right-1 -top-1 flex h-3.5 min-w-[14px] items-center justify-center rounded-full px-0.5 text-[9px] font-bold text-white"
                  style={{ background: "var(--accent-gradient)" }}
                >
                  {unreadCount}
                </span>
              )}
            </button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="end"
              sideOffset={8}
              className="glass-popover z-50 w-[328px] border p-3"
              style={{
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <div
                className="mb-2 flex items-center justify-between border-b pb-1.5"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <span className="text-[12px] font-semibold">
                  {dict.desktop.notificationsTitle}
                </span>
                {notifications.length > 0 && (
                  <button
                    type="button"
                    onClick={clearNotifications}
                    className="text-[10.5px] hover:underline"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {dict.desktop.clearNotifications}
                  </button>
                )}
              </div>
              {notifications.length === 0 ? (
                <p className="py-3 text-[12px]" style={{ color: "var(--text-muted)" }}>
                  {dict.desktop.noNotifications}
                </p>
              ) : (
                <div className="flex max-h-[260px] flex-col gap-2 overflow-y-auto">
                  {notifications.slice(0, 12).map((n) => (
                    <div
                      key={n.id}
                      className="ui-radius-md border p-2"
                      style={{
                        backgroundColor: "color-mix(in srgb, var(--bg-surface) 78%, transparent)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div
                        className="text-[11.5px] font-semibold"
                        style={{
                          color:
                            n.level === "success"
                              ? "var(--ready-emerald)"
                              : n.level === "error"
                                ? "var(--danger-crimson)"
                                : n.level === "warn"
                                  ? "var(--gate-amber)"
                                  : "var(--accent)",
                        }}
                      >
                        {n.title}
                      </div>
                      <p className="mt-0.5 break-words text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        {n.message}
                      </p>
                      {n.outputDir && (
                        <button
                          type="button"
                          onClick={() => void openInExplorer(n.outputDir!)}
                          className="tactile-press ui-radius-sm mt-1.5 inline-flex h-6 items-center gap-1 border px-2 text-[10.5px]"
                          style={{
                            borderColor: "var(--border-strong)",
                            color: "var(--text-primary)",
                          }}
                        >
                          <FolderOpen className="h-3 w-3" />
                          <span>{dict.desktop.openOutputFolder}</span>
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>

        {/* Active Jobs Popover */}
        <Popover.Root>
          <Popover.Trigger asChild>
            <button
              type="button"
              title={dict.common.activeJobs}
              className="surface-transition tactile-press ui-radius-md relative flex h-7.5 items-center gap-1.5 border px-2 text-[11.5px]"
              style={{
                backgroundColor:
                  activeJobCount > 0
                    ? "var(--accent-soft)"
                    : "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
                borderColor: activeJobCount > 0 ? "var(--accent)" : "var(--border-hairline)",
                color: activeJobCount > 0 ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              {activeJobCount > 0 && (
                <span className="live-beacon h-2 w-2 rounded-full" style={{ color: "var(--accent)" }}>
                  <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--accent)" }} />
                </span>
              )}
              <Activity className="h-3.5 w-3.5" />
              <span className="font-mono-num font-semibold">{activeJobCount}</span>
            </button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="end"
              sideOffset={8}
              className="glass-popover z-50 w-[332px] border p-3"
              style={{
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <div
                className="mb-2 flex items-center justify-between border-b pb-1.5"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <span className="text-[12px] font-semibold">{dict.common.activeJobs}</span>
                <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {jobs.length}
                </span>
              </div>
              {jobs.length === 0 ? (
                <p className="py-3 text-[12px]" style={{ color: "var(--text-muted)" }}>
                  {dict.common.noJobs}
                </p>
              ) : (
                <div className="flex max-h-[260px] flex-col gap-2 overflow-y-auto">
                  {jobs.slice(0, 8).map((job) => {
                    const pct = Math.round(job.progress * 100);
                    const isRunning = job.status === "running" || job.status === "queued";
                    return (
                      <div
                        key={job.job_id}
                        className="ui-radius-md border p-2"
                        style={{
                          backgroundColor: "color-mix(in srgb, var(--bg-surface) 78%, transparent)",
                          borderColor: "var(--border-hairline)",
                        }}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-[11.5px] font-medium">
                            {job.message || job.kind}
                          </span>
                          {isRunning && (
                            <button
                              type="button"
                              onClick={() => void cancelJob(job.job_id)}
                              className="tactile-press p-0.5 hover:opacity-80"
                              title={dict.common.cancel}
                              style={{ color: "var(--danger-crimson)" }}
                            >
                              <X className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                        <div className="mt-1.5 flex items-center gap-2">
                          <div
                            className="ui-radius-pill h-2 flex-1 overflow-hidden"
                            style={{ backgroundColor: "var(--bg-canvas)" }}
                          >
                            <div
                              className={`h-full transition-all ${isRunning ? "progress-shimmer" : ""}`}
                              style={{
                                width: `${isRunning ? Math.max(6, pct) : pct}%`,
                                background:
                                  job.status === "failed"
                                    ? "var(--danger-crimson)"
                                    : job.status === "completed"
                                      ? "var(--ready-emerald)"
                                      : "var(--accent-gradient)",
                              }}
                            />
                          </div>
                          <span className="font-mono-num text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                            {pct}%
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>

        {/* Kinetic Language Segmented Control */}
        <div
          className="ui-radius-md relative flex h-7.5 items-center border p-0.5"
          style={{
            backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
            borderColor: "var(--border-hairline)",
          }}
        >
          {SUPPORTED_LANGS.map((l) => {
            const active = lang === l.code;
            return (
              <button
                key={l.code}
                type="button"
                onClick={() => changeLanguage(l.code)}
                title={l.label}
                className="font-mono-num ui-radius-sm relative h-full px-1.5 text-[10.5px] font-medium transition-colors"
                style={{
                  color: active ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                {active && (
                  <motion.span
                    layoutId="top-lang-pill"
                    transition={{ type: "spring", stiffness: 500, damping: 36 }}
                    className="ui-radius-sm pointer-events-none absolute inset-0 border"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-strong)",
                    }}
                  />
                )}
                <span className="relative z-10">{l.short}</span>
              </button>
            );
          })}
        </div>

        {/* Theme Toggle */}
        <button
          type="button"
          onClick={() => setTheme(theme === "darkroom" ? "daylight" : "darkroom")}
          title={dict.common.toggleTheme}
          className="surface-transition tactile-press ui-radius-md flex h-7.5 w-7.5 items-center justify-center border hover:border-[var(--border-strong)]"
          style={{
            backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
            borderColor: "var(--border-hairline)",
            color: theme === "darkroom" ? "var(--group-system)" : "var(--accent)",
          }}
        >
          {theme === "darkroom" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>

        {/* Panel Guide Drawer Button */}
        <button
          type="button"
          onClick={() => setHelpOpen(true)}
          title={dict.common.panelGuide}
          className="surface-transition tactile-press ui-radius-md flex h-7.5 items-center gap-1 border px-2 text-[11.5px] hover:border-[var(--border-strong)]"
          style={{
            backgroundColor: "color-mix(in srgb, var(--bg-canvas) 75%, transparent)",
            borderColor: "var(--border-hairline)",
            color: "var(--text-secondary)",
          }}
        >
          <HelpCircle className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
          <span className="hidden lg:inline">{dict.common.panelGuide}</span>
        </button>

        {/* Sidecar Status Pill with living pulse beacon */}
        <div
          className="ui-radius-pill flex h-7.5 items-center gap-1.5 border px-2.5 text-[11px]"
          title={sidecarOnline ? dict.common.sidecarOnline : dict.common.sidecarOfflineHint}
          style={{
            backgroundColor: sidecarOnline
              ? "var(--ready-emerald-soft)"
              : "var(--danger-crimson-soft)",
            borderColor: sidecarOnline
              ? "color-mix(in srgb, var(--ready-emerald) 55%, transparent)"
              : "var(--danger-crimson)",
            color: sidecarOnline ? "var(--ready-emerald)" : "var(--danger-crimson)",
          }}
        >
          <span
            className={sidecarOnline ? "live-beacon h-2 w-2 rounded-full" : "inline-flex h-2 w-2 rounded-full"}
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
          <span className="hidden font-medium xl:inline">
            {sidecarOnline ? dict.common.sidecarOnline : dict.common.sidecarOffline}
          </span>
          {!sidecarOnline && (
            <button
              type="button"
              onClick={() => void retryConnection()}
              title={dict.common.retry}
              className="ml-0.5 hover:opacity-80"
            >
              <RefreshCw className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
