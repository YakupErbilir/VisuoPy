import React, { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { CheckCircle2, FolderOpen, Loader2, X, XCircle } from "lucide-react";
import { HarmonicPlayIcon } from "./NeuroIcons";
import type { JobRecord } from "../../api/types";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";

interface JobRunBarProps {
  job: JobRecord | null;
  label?: string;
  disabled?: boolean;
  onRun: () => void;
  errorMsg?: string | null;
}

export const JobRunBar: React.FC<JobRunBarProps> = ({
  job,
  label,
  disabled = false,
  onRun,
  errorMsg,
}) => {
  const { cancelJob, openInExplorer, sidecarOnline } = useWorkbench();
  const { dict } = useI18n();

  const isRunning = job ? job.status === "running" || job.status === "queued" : false;
  const pct = job ? Math.round(job.progress * 100) : 0;

  const prevStatusRef = useRef<string | undefined>(job?.status);
  const [justCompleted, setJustCompleted] = useState(false);
  useEffect(() => {
    if (job?.status === "completed" && prevStatusRef.current && prevStatusRef.current !== "completed") {
      setJustCompleted(true);
      const t = window.setTimeout(() => setJustCompleted(false), 950);
      prevStatusRef.current = job?.status;
      return () => window.clearTimeout(t);
    }
    prevStatusRef.current = job?.status;
    return undefined;
  }, [job?.status]);
  const outputDir =
    job?.status === "completed" &&
    typeof job.result?.output_dir === "string" &&
    job.result.output_dir.trim()
      ? job.result.output_dir
      : null;

  return (
    <div
      className="glass-shell flex shrink-0 flex-col gap-2.5 border-t p-3"
      style={{
        borderColor: "var(--border-hairline)",
      }}
    >
      {errorMsg && (
        <div
          className="ui-radius-md flex items-start gap-1.5 border p-2 text-[11px]"
          style={{
            backgroundColor: "var(--danger-crimson-soft)",
            borderColor: "var(--danger-crimson)",
            color: "var(--danger-crimson)",
          }}
        >
          <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span className="break-words">{errorMsg}</span>
        </div>
      )}

      {job && (
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2 text-[11px]">
            <span
              className="inline-flex min-w-0 items-center gap-1.5 truncate font-medium"
              style={{
                color:
                  job.status === "completed"
                    ? "var(--ready-emerald)"
                    : job.status === "failed"
                      ? "var(--danger-crimson)"
                      : job.status === "cancelled"
                        ? "var(--gate-amber)"
                        : "var(--text-primary)",
              }}
            >
              {isRunning && (
                <span className="live-beacon h-2 w-2 shrink-0 rounded-full" style={{ color: "var(--accent)" }}>
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--accent)" }} />
                </span>
              )}
              {job.status === "completed" && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
              {job.status === "failed" && <XCircle className="h-3.5 w-3.5 shrink-0" />}
              <span className="truncate">{job.message || job.status}</span>
            </span>
            <span
              className="font-mono-num ui-radius-pill shrink-0 border px-1.5 py-0 text-[10.5px] font-semibold"
              style={{
                borderColor: "var(--border-hairline)",
                backgroundColor: "color-mix(in srgb, var(--bg-canvas) 80%, transparent)",
                color:
                  job.status === "completed"
                    ? "var(--ready-emerald)"
                    : isRunning
                      ? "var(--accent)"
                      : "var(--text-muted)",
              }}
            >
              {pct}%
            </span>
          </div>
          <div
            className="ui-radius-pill h-2.5 w-full overflow-hidden border p-[1px]"
            style={{
              backgroundColor: "var(--bg-canvas)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <motion.div
              className={`ui-radius-pill h-full ${isRunning ? "progress-shimmer" : justCompleted ? "progress-complete-wave" : ""}`}
              initial={false}
              animate={{ width: `${isRunning ? Math.max(5, pct) : pct}%` }}
              transition={{ type: "spring", stiffness: 180, damping: 26 }}
              style={{
                background:
                  job.status === "failed"
                    ? "var(--danger-crimson)"
                    : job.status === "completed"
                      ? "var(--single-gradient)"
                      : job.status === "cancelled"
                        ? "var(--gate-amber)"
                        : "var(--accent-gradient)",
                boxShadow: isRunning
                  ? "0 0 10px -1px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 140%), transparent)"
                  : undefined,
              }}
            />
          </div>
        </div>
      )}

      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={disabled || isRunning || !sidecarOnline}
          onClick={onRun}
          className="btn-spectrum tactile-press ui-radius-md flex h-9 flex-1 items-center justify-center gap-2 border text-[12.5px] font-semibold disabled:cursor-not-allowed disabled:opacity-45"
        >
          {isRunning ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <HarmonicPlayIcon className="h-3.5 w-3.5" />
          )}
          <span>{label ?? dict.common.run}</span>
        </button>

        {outputDir && !isRunning && (
          <button
            type="button"
            onClick={() => void openInExplorer(outputDir)}
            title={dict.desktop.openOutputFolder}
            className="btn-liquid tactile-press ui-radius-md flex h-9 shrink-0 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium"
            style={{
              color: "var(--text-primary)",
            }}
          >
            <FolderOpen className="h-3.5 w-3.5" style={{ color: "var(--ready-emerald)" }} />
          </button>
        )}

        {isRunning && job && (
          <button
            type="button"
            onClick={() => void cancelJob(job.job_id)}
            title={dict.common.cancel}
            className="tactile-press ui-radius-md flex h-9 w-9 shrink-0 items-center justify-center border hover:bg-[var(--danger-crimson-soft)]"
            style={{
              borderColor: "var(--danger-crimson)",
              color: "var(--danger-crimson)",
            }}
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
    </div>
  );
};
