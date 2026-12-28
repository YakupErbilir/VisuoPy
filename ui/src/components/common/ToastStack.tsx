import React from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, CheckCircle2, FolderOpen, Info, X, XCircle } from "lucide-react";
import type { LogLevel } from "../../api/types";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";

function accentForLevel(level: LogLevel): string {
  if (level === "success") return "var(--ready-emerald)";
  if (level === "error") return "var(--danger-crimson)";
  if (level === "warn") return "var(--gate-amber)";
  return "var(--accent)";
}

function LevelIcon({ level, color }: { level: LogLevel; color: string }) {
  if (level === "success") return <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" style={{ color }} />;
  if (level === "error") return <XCircle className="mt-0.5 h-4 w-4 shrink-0" style={{ color }} />;
  if (level === "warn") return <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" style={{ color }} />;
  return <Info className="mt-0.5 h-4 w-4 shrink-0" style={{ color }} />;
}

export const ToastStack: React.FC = () => {
  const { toasts, dismissToast, openInExplorer, preferences } = useWorkbench();
  const { dict } = useI18n();

  const durationSec = Math.max(2, Math.min(10, (preferences.toast_duration_ms || 4500) / 1000));

  return (
    <div className="pointer-events-none fixed bottom-10 right-4 z-50 flex w-[332px] max-w-[calc(100vw-2rem)] flex-col gap-2">
      <AnimatePresence initial={false}>
        {toasts.map((toast) => {
          const accent = accentForLevel(toast.level);
          return (
            <motion.div
              key={toast.id}
              layout
              initial={{ opacity: 0, x: 28, scale: 0.96 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: 28, scale: 0.95 }}
              transition={{ type: "spring", stiffness: 440, damping: 32 }}
              className="glass-popover pointer-events-auto relative flex flex-col gap-1.5 overflow-hidden border border-l-[3px] p-3"
              style={{
                borderColor: "var(--border-strong)",
                borderLeftColor: accent,
                color: "var(--text-primary)",
              }}
            >
              <div className="flex items-start gap-2.5">
                <LevelIcon level={toast.level} color={accent} />
                <div className="min-w-0 flex-1">
                  <div className="text-[12px] font-semibold" style={{ color: accent }}>
                    {toast.title}
                  </div>
                  {toast.message && (
                    <p
                      className="mt-0.5 break-words text-[11.5px]"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {toast.message}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => dismissToast(toast.id)}
                  title={dict.common.close}
                  className="tactile-press shrink-0 p-0.5 hover:opacity-75"
                  style={{ color: "var(--text-muted)" }}
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              {toast.outputDir && (
                <div className="flex justify-end pt-0.5">
                  <button
                    type="button"
                    onClick={() => void openInExplorer(toast.outputDir!)}
                    className="tactile-press ui-radius-sm inline-flex h-6 items-center gap-1 border px-2 text-[10.5px] font-medium hover:opacity-85"
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      borderColor: "var(--border-strong)",
                      color: "var(--text-primary)",
                    }}
                  >
                    <FolderOpen className="h-3 w-3" />
                    <span>{dict.desktop.openOutputFolder}</span>
                  </button>
                </div>
              )}
              <motion.div
                className="pointer-events-none absolute bottom-0 left-0 h-[2px] w-full origin-left"
                initial={{ scaleX: 1 }}
                animate={{ scaleX: 0 }}
                transition={{ duration: durationSec, ease: "linear" }}
                style={{ backgroundColor: accent, opacity: 0.7 }}
              />
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
};
