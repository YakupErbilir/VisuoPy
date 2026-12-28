import React, { useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  Info,
  Lock,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { BACKEND_KEY_TO_PANEL } from "../components/layout/navConfig";
import { useWorkbench } from "../context/WorkbenchContext";
import { pickLocalized, useI18n } from "../i18n";

type FilterMode =
  | "all"
  | "installed"
  | "missing"
  | "non_commercial"
  | "analysis"
  | "smart_studio"
  | "iqe";

export const ModelManagerView: React.FC = () => {
  const {
    models,
    selectedModelKey,
    setSelectedModelKey,
    installedCount,
    totalCount,
    activeDownloadsByKey,
    startModelDownload,
    cancelJob,
    deleteModelCache,
    setActivePanel,
    sidecarOnline,
  } = useWorkbench();
  const { dict, lang, fmt } = useI18n();

  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<FilterMode>("all");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [deleteTargetKey, setDeleteTargetKey] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return models.filter((m) => {
      if (filter === "installed" && !m.installed) return false;
      if (filter === "missing" && m.installed) return false;
      if (filter === "non_commercial" && m.commercial_ok) return false;
      if (
        (filter === "analysis" || filter === "smart_studio" || filter === "iqe") &&
        m.category !== filter
      ) {
        return false;
      }
      if (!q) return true;
      const purpose = pickLocalized(lang, {
        tr: m.purpose_tr,
        en: m.purpose_en,
        ku: m.purpose_ku,
      });
      return (
        m.display_name.toLowerCase().includes(q) ||
        m.key.toLowerCase().includes(q) ||
        m.model_id.toLowerCase().includes(q) ||
        purpose.toLowerCase().includes(q)
      );
    });
  }, [models, filter, query, lang]);

  const selected = useMemo(
    () => models.find((m) => m.key === selectedModelKey) ?? filtered[0] ?? null,
    [models, selectedModelKey, filtered]
  );

  const deleteTarget = useMemo(
    () => models.find((m) => m.key === deleteTargetKey) ?? null,
    [models, deleteTargetKey]
  );

  const sharedPeersFor = (key: string, modelId: string) =>
    models.filter((m) => m.key !== key && m.model_id === modelId);

  const recommendedMissingKeys = useMemo(
    () => models.filter((m) => m.recommended && !m.installed).map((m) => m.key),
    [models]
  );

  const copyRepoId = async (repoId: string) => {
    try {
      await navigator.clipboard.writeText(repoId);
      setCopiedId(repoId);
      window.setTimeout(() => setCopiedId(null), 1600);
    } catch {
      // ignore clipboard errors
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteModelCache(deleteTarget.key);
      setDeleteTargetKey(null);
    } finally {
      setDeleting(false);
    }
  };

  const filters: { id: FilterMode; label: string }[] = [
    { id: "all", label: dict.modelManager.filterAll },
    { id: "installed", label: dict.modelManager.filterInstalled },
    { id: "missing", label: dict.modelManager.filterMissing },
    { id: "analysis", label: dict.categories.analysis },
    { id: "smart_studio", label: dict.categories.smart_studio },
    { id: "iqe", label: dict.categories.iqe },
    { id: "non_commercial", label: dict.modelManager.filterNonCommercial },
  ];

  const selectedJob = selected ? activeDownloadsByKey[selected.key] : undefined;
  const selectedSharedPeers = selected
    ? sharedPeersFor(selected.key, selected.model_id)
    : [];

  const progressPct = totalCount > 0 ? Math.round((installedCount / totalCount) * 100) : 0;

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Header bar */}
      <div
        className="glass-shell flex shrink-0 flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5"
        style={{
          borderColor: "var(--border-hairline)",
        }}
      >
        <div className="min-w-0">
          <h2 className="font-display text-[17px] font-semibold">
            {dict.modelManager.title}
          </h2>
          <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>
            {dict.modelManager.subtitle}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex flex-col items-end">
            <span className="font-mono-num text-[12px] font-medium">
              {fmt(dict.modelManager.installedProgress, {
                installed: installedCount,
                total: totalCount,
              })}
            </span>
            <div className="ui-radius-pill mt-1 h-2 w-40 overflow-hidden border p-[1px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
              <div
                className="ui-radius-pill h-full transition-all"
                style={{
                  width: `${progressPct}%`,
                  background: installedCount > 0 ? "var(--single-gradient)" : "var(--gate-amber)",
                }}
              />
            </div>
          </div>
          {recommendedMissingKeys.length > 0 && (
            <button
              type="button"
              disabled={!sidecarOnline}
              onClick={() => void startModelDownload(recommendedMissingKeys)}
              className="btn-spectrum tactile-press ui-radius-md inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-semibold disabled:opacity-45"
            >
              <Download className="h-3.5 w-3.5" />
              <span>
                {dict.modelManager.downloadAllMissing} ({recommendedMissingKeys.length})
              </span>
            </button>
          )}
        </div>
      </div>

      {/* Master - Detail Split */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Master List */}
        <section
          className="flex w-[42%] min-w-[300px] max-w-[480px] flex-col border-r"
          style={{
            backgroundColor: "var(--bg-canvas)",
            borderColor: "var(--border-hairline)",
          }}
        >
          {/* Search + filters */}
          <div
            className="flex flex-col gap-2 border-b p-3"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <div
              className="flex h-8 items-center gap-2 border px-2.5"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-hairline)",
              }}
            >
              <Search className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={dict.common.search}
                className="flex-1 bg-transparent text-[12px] outline-none"
              />
            </div>
            <div className="flex flex-wrap gap-1">
              {filters.map((f) => {
                const active = filter === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setFilter(f.id)}
                    className="surface-transition border px-2 py-0.5 text-[11px]"
                    style={{
                      backgroundColor: active ? "var(--bg-elevated)" : "transparent",
                      borderColor: active ? "var(--accent)" : "var(--border-hairline)",
                      color: active ? "var(--text-primary)" : "var(--text-secondary)",
                    }}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Model rows */}
          <div className="flex-1 overflow-y-auto">
            {filtered.length === 0 ? (
              <div className="p-6 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                {dict.common.noResults}
              </div>
            ) : (
              filtered.map((m) => {
                const isSelected = selected?.key === m.key;
                const job = activeDownloadsByKey[m.key];
                return (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => setSelectedModelKey(m.key)}
                    className="surface-transition relative flex w-full items-start justify-between gap-3 border-b px-3.5 py-2.5 text-left"
                    style={{
                      backgroundColor: isSelected ? "var(--bg-elevated)" : "transparent",
                      borderColor: "var(--border-hairline)",
                    }}
                    onMouseEnter={(e) => {
                      if (!isSelected) e.currentTarget.style.backgroundColor = "var(--bg-surface)";
                    }}
                    onMouseLeave={(e) => {
                      if (!isSelected) e.currentTarget.style.backgroundColor = "transparent";
                    }}
                  >
                    <span
                      className="absolute left-0 top-0 bottom-0 w-[3px]"
                      style={{
                        backgroundColor: isSelected ? "var(--accent)" : "transparent",
                      }}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2 w-2 shrink-0 rounded-full"
                          style={{
                            backgroundColor: m.installed
                              ? "var(--ready-emerald)"
                              : job
                                ? "var(--accent)"
                                : "var(--gate-amber)",
                          }}
                        />
                        <span className="truncate text-[12.5px] font-medium">
                          {m.display_name}
                        </span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 pl-4">
                        <span className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                          {dict.categories[m.category as keyof typeof dict.categories] ??
                            m.category}
                        </span>
                        {m.recommended && (
                          <span
                            className="border px-1 py-0 text-[9.5px] font-medium"
                            style={{
                              borderColor: "var(--accent)",
                              color: "var(--accent)",
                            }}
                          >
                            {dict.common.recommended}
                          </span>
                        )}
                        {!m.commercial_ok && (
                          <span
                            className="border px-1 py-0 text-[9.5px] font-medium"
                            style={{
                              borderColor: "var(--gate-amber-border)",
                              color: "var(--gate-amber)",
                            }}
                          >
                            {dict.common.nonCommercial}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex shrink-0 flex-col items-end">
                      <span className="font-mono-num text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        {m.installed ? m.size_human : `~${m.approx_size_mb} MB`}
                      </span>
                      <span
                        className="mt-0.5 text-[10px]"
                        style={{
                          color: m.installed
                            ? "var(--ready-emerald)"
                            : job
                              ? "var(--accent)"
                              : "var(--text-muted)",
                        }}
                      >
                        {job
                          ? `${Math.round(job.progress * 100)}%`
                          : m.installed
                            ? dict.common.ready
                            : dict.common.missing}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* Detail Drawer */}
        <section
          className="flex min-w-0 flex-1 flex-col overflow-y-auto p-6"
          style={{ backgroundColor: "var(--bg-surface)" }}
        >
          {!selected ? (
            <div
              className="flex flex-1 items-center justify-center text-[13px]"
              style={{ color: "var(--text-muted)" }}
            >
              {dict.modelManager.selectModelHint}
            </div>
          ) : (
            <div className="mx-auto flex w-full max-w-[680px] flex-col gap-5">
              {/* Title + Status */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-[20px] font-semibold">
                      {selected.display_name}
                    </h3>
                    {selected.installed ? (
                      <span
                        className="inline-flex items-center gap-1 border px-2 py-0.5 text-[11px] font-medium"
                        style={{
                          backgroundColor: "var(--ready-emerald-soft)",
                          borderColor: "var(--ready-emerald)",
                          color: "var(--ready-emerald)",
                        }}
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        {dict.common.ready}
                      </span>
                    ) : (
                      <span
                        className="inline-flex items-center gap-1 border px-2 py-0.5 text-[11px] font-medium"
                        style={{
                          backgroundColor: "var(--gate-amber-soft)",
                          borderColor: "var(--gate-amber-border)",
                          color: "var(--gate-amber)",
                        }}
                      >
                        <Lock className="h-3 w-3" />
                        {dict.common.missing}
                      </span>
                    )}
                  </div>

                  {/* Repo ID */}
                  <div className="mt-2 flex items-center gap-2">
                    <code
                      className="font-mono-num border px-2 py-0.5 text-[11.5px]"
                      style={{
                        backgroundColor: "var(--bg-canvas)",
                        borderColor: "var(--border-hairline)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {selected.model_id}
                    </code>
                    <button
                      type="button"
                      onClick={() => void copyRepoId(selected.model_id)}
                      className="inline-flex items-center gap-1 border px-2 py-0.5 text-[11px]"
                      style={{
                        borderColor: "var(--border-hairline)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {copiedId === selected.model_id ? (
                        <>
                          <Check className="h-3 w-3" style={{ color: "var(--ready-emerald)" }} />
                          {dict.common.copied}
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" />
                          {dict.common.copy}
                        </>
                      )}
                    </button>
                  </div>
                </div>

                {/* Action buttons */}
                <div className="flex items-center gap-2">
                  {selectedJob ? (
                    <button
                      type="button"
                      onClick={() => void cancelJob(selectedJob.job_id)}
                      className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
                      style={{
                        borderColor: "var(--danger-crimson)",
                        color: "var(--danger-crimson)",
                      }}
                    >
                      <X className="h-3.5 w-3.5" />
                      {dict.common.cancel} ({Math.round(selectedJob.progress * 100)}%)
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={!sidecarOnline}
                      onClick={() => void startModelDownload([selected.key])}
                      className="surface-transition inline-flex h-8 items-center gap-1.5 border px-3.5 text-[12px] font-medium disabled:opacity-45"
                      style={{
                        backgroundColor: selected.installed ? "var(--bg-elevated)" : "var(--accent)",
                        borderColor: selected.installed ? "var(--border-strong)" : "var(--accent)",
                        color: selected.installed ? "var(--text-primary)" : "#FFFFFF",
                      }}
                    >
                      <Download className="h-3.5 w-3.5" />
                      {selected.installed ? dict.common.redownload : dict.common.download}
                    </button>
                  )}

                  {selected.installed && (
                    <button
                      type="button"
                      disabled={!sidecarOnline}
                      onClick={() => setDeleteTargetKey(selected.key)}
                      className="surface-transition inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium disabled:opacity-45"
                      style={{
                        borderColor: "var(--danger-crimson)",
                        color: "var(--danger-crimson)",
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      {dict.common.delete}
                    </button>
                  )}
                </div>
              </div>

              {/* Active download progress */}
              {selectedJob && (
                <div
                  className="glass-card ui-radius-md border p-3.5"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    borderColor: "var(--accent)",
                  }}
                >
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="inline-flex items-center gap-2 font-medium">
                      <span className="live-beacon h-2 w-2 rounded-full" style={{ color: "var(--accent)" }}>
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--accent)" }} />
                      </span>
                      {selectedJob.message || dict.common.downloading}
                    </span>
                    <span className="font-mono-num font-semibold" style={{ color: "var(--accent)" }}>
                      {Math.round(selectedJob.progress * 100)}%
                    </span>
                  </div>
                  <div className="ui-radius-pill mt-2 h-2.5 w-full overflow-hidden border p-[1px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}>
                    <div
                      className="progress-shimmer ui-radius-pill h-full transition-all"
                      style={{
                        width: `${Math.max(5, Math.round(selectedJob.progress * 100))}%`,
                        background: "var(--accent-gradient)",
                      }}
                    />
                  </div>
                </div>
              )}

              {/* Purpose */}
              <div>
                <h4
                  className="mb-1.5 text-[11px] font-medium uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {dict.modelManager.purpose}
                </h4>
                <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
                  {pickLocalized(lang, {
                    tr: selected.purpose_tr,
                    en: selected.purpose_en,
                    ku: selected.purpose_ku,
                  })}
                </p>
              </div>

              {/* Shared repo warning */}
              {(selected.shared_repo_note_en || selectedSharedPeers.length > 0) && (
                <div
                  className="flex items-start gap-2.5 border p-3 text-[12px]"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    borderColor: "var(--accent)",
                  }}
                >
                  <Info className="mt-0.5 h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                  <div>
                    <div className="font-semibold">{dict.modelManager.sharedRepoTitle}</div>
                    <p className="mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {pickLocalized(lang, {
                        tr: selected.shared_repo_note_tr,
                        en: selected.shared_repo_note_en,
                        ku: selected.shared_repo_note_ku,
                      })}
                    </p>
                  </div>
                </div>
              )}

              {/* Non-commercial license warning */}
              {!selected.commercial_ok && (
                <div
                  className="flex items-start gap-2.5 border p-3 text-[12px]"
                  style={{
                    backgroundColor: "var(--gate-amber-soft)",
                    borderColor: "var(--gate-amber-border)",
                  }}
                >
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0"
                    style={{ color: "var(--gate-amber)" }}
                  />
                  <div>
                    <div className="font-semibold" style={{ color: "var(--gate-amber)" }}>
                      {dict.common.nonCommercial} ({selected.license})
                    </div>
                    <p className="mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {dict.modelManager.nonCommercialWarning}
                    </p>
                  </div>
                </div>
              )}

              {/* Panels & Features */}
              <div
                className="grid gap-4 border-t pt-4 sm:grid-cols-2"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <div>
                  <h4
                    className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {dict.modelManager.usedInPanels}
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.used_in_panels.map((pkey) => {
                      const targetPanel = BACKEND_KEY_TO_PANEL[pkey];
                      return (
                        <button
                          key={pkey}
                          type="button"
                          onClick={() => targetPanel && setActivePanel(targetPanel)}
                          className="surface-transition inline-flex items-center gap-1 border px-2 py-1 text-[12px]"
                          style={{
                            backgroundColor: "var(--bg-elevated)",
                            borderColor: "var(--border-strong)",
                          }}
                        >
                          <span>{targetPanel ? dict.panels[targetPanel] : pkey}</span>
                          <ExternalLink className="h-3 w-3" style={{ color: "var(--accent)" }} />
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <h4
                    className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {dict.modelManager.unlocksFeatures}
                  </h4>
                  <ul className="flex flex-col gap-1">
                    {selected.used_in_features.map((fid) => (
                      <li key={fid}>
                        <code
                          className="font-mono-num text-[11.5px]"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          {fid}
                        </code>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Technical metadata grid */}
              <div
                className="grid grid-cols-2 gap-3 border-t pt-4 sm:grid-cols-4"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <div>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    {dict.modelManager.approxDownload}
                  </div>
                  <div className="font-mono-num mt-0.5 text-[12.5px] font-medium">
                    ~{selected.approx_size_mb} MB
                  </div>
                </div>
                <div>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    {dict.modelManager.actualSize}
                  </div>
                  <div className="font-mono-num mt-0.5 text-[12.5px] font-medium">
                    {selected.installed ? selected.size_human : "0 B"}
                  </div>
                </div>
                <div>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    {dict.modelManager.licenseLabel}
                  </div>
                  <div className="mt-0.5 text-[12px] font-medium">{selected.license}</div>
                </div>
                <div>
                  <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    {dict.modelManager.lastUpdated}
                  </div>
                  <div className="font-mono-num mt-0.5 text-[11.5px]">{selected.updated_at}</div>
                </div>
              </div>

              {/* Local cache path */}
              <div className="border-t pt-3" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                  {dict.modelManager.cachePath}
                </div>
                <code
                  className="font-mono-num mt-1 block break-all text-[11px]"
                  style={{ color: "var(--text-secondary)" }}
                >
                  {selected.cache_dir}
                </code>
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Delete confirmation dialog */}
      <Dialog.Root
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTargetKey(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay
            className="fixed inset-0 z-50"
            style={{ backgroundColor: "var(--overlay-scrim)" }}
          />
          <Dialog.Content
            className="fixed left-1/2 top-1/2 z-50 w-[440px] max-w-[92vw] -translate-x-1/2 -translate-y-1/2 border p-5"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <Dialog.Title className="font-display text-[15px] font-semibold">
              {dict.modelManager.deleteCacheTitle}
            </Dialog.Title>
            {deleteTarget && (
              <>
                <p className="mt-2 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                  {fmt(dict.modelManager.deleteCacheBody, {
                    name: deleteTarget.display_name,
                  })}
                </p>
                {sharedPeersFor(deleteTarget.key, deleteTarget.model_id).length > 0 && (
                  <div
                    className="mt-3 border-l-2 p-2 text-[12px]"
                    style={{
                      backgroundColor: "var(--gate-amber-soft)",
                      borderColor: "var(--gate-amber)",
                      color: "var(--gate-amber)",
                    }}
                  >
                    {fmt(dict.modelManager.sharedDeleteWarning, {
                      models: sharedPeersFor(deleteTarget.key, deleteTarget.model_id)
                        .map((p) => p.display_name)
                        .join(", "),
                    })}
                  </div>
                )}
              </>
            )}
            <div className="mt-5 flex justify-end gap-2">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="border px-3 py-1.5 text-[12px]"
                  style={{ borderColor: "var(--border-strong)" }}
                >
                  {dict.common.cancel}
                </button>
              </Dialog.Close>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void confirmDelete()}
                className="border px-3 py-1.5 text-[12px] font-semibold disabled:opacity-50"
                style={{
                  backgroundColor: "var(--danger-crimson)",
                  borderColor: "var(--danger-crimson)",
                  color: "#FFFFFF",
                }}
              >
                {dict.common.confirmDelete}
              </button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
};
