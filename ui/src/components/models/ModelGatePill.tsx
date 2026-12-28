import React from "react";
import { CheckCircle2, Download, ExternalLink, Lock, X } from "lucide-react";
import { useWorkbench } from "../../context/WorkbenchContext";
import { pickLocalized, useI18n } from "../../i18n";
import { InfoPopover } from "../common/InfoPopover";

interface ModelGatePillProps {
  modelKey: string;
  compact?: boolean;
}

export const ModelGatePill: React.FC<ModelGatePillProps> = ({ modelKey, compact = false }) => {
  const {
    modelsByKey,
    activeDownloadsByKey,
    startModelDownload,
    cancelJob,
    openModelInManager,
    sidecarOnline,
  } = useWorkbench();
  const { dict, lang } = useI18n();

  const model = modelsByKey[modelKey];
  if (!model) return null;

  const activeJob = activeDownloadsByKey[model.key];
  const purpose = pickLocalized(lang, {
    tr: model.purpose_tr,
    en: model.purpose_en,
    ku: model.purpose_ku,
  });
  const sharedNote = pickLocalized(lang, {
    tr: model.shared_repo_note_tr,
    en: model.shared_repo_note_en,
    ku: model.shared_repo_note_ku,
  });

  if (model.installed) {
    return (
      <div className="inline-flex items-center gap-1.5">
        <span
          className="inline-flex items-center gap-1 border px-2 py-0.5 text-[11px] font-medium"
          style={{
            backgroundColor: "var(--ready-emerald-soft)",
            borderColor: "var(--ready-emerald)",
            color: "var(--ready-emerald)",
          }}
        >
          <CheckCircle2 className="h-3 w-3" />
          <span>{dict.common.ready}</span>
          {!compact && (
            <span className="font-mono-num opacity-80">· {model.size_human}</span>
          )}
        </span>
        {!model.commercial_ok && (
          <span
            className="border px-1.5 py-0.5 text-[10px] font-medium"
            style={{
              backgroundColor: "var(--gate-amber-soft)",
              borderColor: "var(--gate-amber-border)",
              color: "var(--gate-amber)",
            }}
          >
            {dict.common.nonCommercial}
          </span>
        )}
      </div>
    );
  }

  if (activeJob) {
    const pct = Math.round(activeJob.progress * 100);
    return (
      <div
        className="lock-pill inline-flex items-center gap-2 border px-2 py-0.5 text-[11px]"
        style={{
          backgroundColor: "var(--accent-soft)",
          borderColor: "var(--accent)",
          color: "var(--text-primary)",
        }}
      >
        <div className="h-1.5 w-16 overflow-hidden" style={{ backgroundColor: "var(--bg-canvas)" }}>
          <div
            className="h-full"
            style={{ width: `${Math.max(4, pct)}%`, backgroundColor: "var(--accent)" }}
          />
        </div>
        <span className="font-mono-num">{pct}%</span>
        <button
          type="button"
          onClick={() => void cancelJob(activeJob.job_id)}
          title={dict.common.cancel}
          style={{ color: "var(--text-secondary)" }}
        >
          <X className="h-3 w-3" />
        </button>
      </div>
    );
  }

  return (
    <div
      className="lock-pill inline-flex flex-wrap items-center gap-1.5 border px-2 py-0.5 text-[11px]"
      style={{
        backgroundColor: "var(--gate-amber-soft)",
        borderColor: "var(--gate-amber-border)",
        color: "var(--gate-amber)",
      }}
    >
      <Lock className="h-3 w-3 shrink-0" />
      <span className="font-medium">
        {compact ? model.display_name : `${dict.common.modelRequired}: ${model.display_name}`}
      </span>
      <span className="font-mono-num opacity-85">· {model.approx_size_mb} MB</span>
      <button
        type="button"
        disabled={!sidecarOnline}
        onClick={() => void startModelDownload([model.key])}
        className="surface-transition inline-flex items-center gap-1 border px-1.5 py-0.5 text-[10.5px] font-semibold disabled:opacity-45"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--gate-amber)",
          color: "var(--text-primary)",
        }}
      >
        <Download className="h-2.5 w-2.5" />
        {dict.common.download}
      </button>
      <InfoPopover
        title={model.display_name}
        description={purpose}
        unit={model.model_id}
        unitLabel={dict.modelManager.hfRepoId}
        badge={model.commercial_ok ? model.license : dict.common.nonCommercial}
      >
        <div className="flex flex-col gap-2 text-[11px]">
          {sharedNote && (
            <div
              className="border-l-2 pl-2"
              style={{ borderColor: "var(--accent)", color: "var(--text-secondary)" }}
            >
              {sharedNote}
            </div>
          )}
          {!model.commercial_ok && (
            <div
              className="border-l-2 pl-2"
              style={{ borderColor: "var(--gate-amber)", color: "var(--gate-amber)" }}
            >
              {dict.modelManager.nonCommercialWarning}
            </div>
          )}
          <div style={{ color: "var(--text-muted)" }}>
            {dict.modelManager.usedInPanels}:{" "}
            <span style={{ color: "var(--text-primary)" }}>
              {model.used_in_panels.join(", ")}
            </span>
          </div>
          <button
            type="button"
            onClick={() => openModelInManager(model.key)}
            className="inline-flex items-center gap-1 self-start font-medium hover:underline"
            style={{ color: "var(--accent)" }}
          >
            <ExternalLink className="h-3 w-3" />
            {dict.common.openInModelManager}
          </button>
        </div>
      </InfoPopover>
    </div>
  );
};
