import React, { useEffect, useState } from "react";
import { ExternalLink, FolderOpen, Mail } from "lucide-react";
import { api } from "../api/client";
import type { SystemAboutResponse } from "../api/types";
import { useWorkbench } from "../context/WorkbenchContext";
import { useI18n } from "../i18n";

export const AboutView: React.FC = () => {
  const { openInExplorer } = useWorkbench();
  const { dict, lang } = useI18n();
  const [info, setInfo] = useState<SystemAboutResponse | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getSystemAbout()
      .then((res) => {
        if (active) setInfo(res);
      })
      .catch(() => {
        // Keep page clean offline
      });
    return () => {
      active = false;
    };
  }, []);

  const dirs = info
    ? [
        { label: dict.phase5.dirConfig, path: info.directories.config_dir },
        { label: dict.phase5.dirProfiles, path: info.directories.profiles_dir },
        { label: dict.phase5.dirScenarios, path: info.directories.scenarios_dir },
        { label: dict.phase5.dirLogs, path: info.directories.logs_dir },
        { label: dict.phase5.dirHfCache, path: info.directories.hf_cache_dir },
      ]
    : [];

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto flex max-w-[920px] flex-col gap-5">
        {/* Hero Card */}
        <section
          className="glass-card ui-radius-lg flex flex-wrap items-center gap-6 border p-6"
          style={{
            borderColor: "var(--border-strong)",
          }}
        >
          <div
            className="ui-radius-lg flex h-20 w-20 shrink-0 items-center justify-center border"
            style={{
              background: "var(--accent-soft)",
              borderColor: "color-mix(in srgb, var(--accent) 45%, var(--border-strong))",
              boxShadow: "0 0 24px -6px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 110%), transparent)",
            }}
          >
            <svg width="44" height="44" viewBox="0 0 44 44" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="aboutBrandGrad" x1="0" y1="0" x2="44" y2="44" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="var(--accent)" />
                  <stop offset="100%" stopColor="var(--accent-2)" />
                </linearGradient>
              </defs>
              <circle cx="22" cy="22" r="14" stroke="url(#aboutBrandGrad)" strokeWidth="2.5" />
              <line x1="22" y1="3" x2="22" y2="41" stroke="var(--text-muted)" strokeWidth="1.2" />
              <line x1="3" y1="22" x2="41" y2="22" stroke="var(--text-muted)" strokeWidth="1.2" />
              <circle cx="22" cy="22" r="3.8" fill="url(#aboutBrandGrad)" />
            </svg>
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline gap-3">
              <h2 className="font-display text-[24px] font-semibold">
                {info?.app_name ?? "YERB Suite"}
              </h2>
              <span
                className="font-mono-num ui-radius-pill border px-2.5 py-0.5 text-[11px] font-semibold"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  borderColor: "color-mix(in srgb, var(--accent) 45%, transparent)",
                  color: "var(--accent)",
                }}
              >
                v{info?.version ?? "0.1.0"}
              </span>
            </div>
            <p className="mt-1 text-[13px]" style={{ color: "var(--text-secondary)" }}>
              {dict.about.subtitle}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-4 text-[12px]" style={{ color: "var(--text-muted)" }}>
              <span>
                {dict.about.developerLabel}:{" "}
                <strong style={{ color: "var(--text-primary)" }}>
                  {info?.developer ?? "Yakup Erbilir"}
                </strong>
              </span>
              <span className="font-mono-num">© {info?.copyright_year ?? "2025-2026"}</span>
            </div>
            {lang === "ku" && (
              <p className="mt-2 text-[12px] italic" style={{ color: "var(--accent)" }}>
                {dict.about.easterKu}
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href={`mailto:${info?.email ?? "yakuperbilir@gmail.com"}`}
              className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
              style={{
                backgroundColor: "var(--bg-elevated)",
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <Mail className="h-3.5 w-3.5" />
              <span>{dict.about.contactEmail}</span>
            </a>
            <a
              href={info?.github ?? "https://github.com/yakuperbilir"}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-medium"
              style={{
                backgroundColor: "var(--accent)",
                borderColor: "var(--accent)",
                color: "#FFFFFF",
              }}
            >
              <ExternalLink className="h-3.5 w-3.5" />
              <span>{dict.about.githubLink}</span>
            </a>
          </div>
        </section>

        {/* Purpose */}
        <section
          className="border p-5"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-hairline)",
          }}
        >
          <h3 className="font-display text-[14px] font-semibold">
            {dict.about.purposeTitle}
          </h3>
          <p className="mt-1.5 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
            {dict.about.purposeBody}
          </p>
          <p className="mt-2.5 text-[11.5px]" style={{ color: "var(--text-muted)" }}>
            {dict.about.modulesLabel}
          </p>
        </section>

        {/* Runtime & Data Directories */}
        <div className="grid gap-5 lg:grid-cols-2">
          <section
            className="border p-4"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <h3 className="font-display mb-3 text-[14px] font-semibold">
              {dict.about.runtimeTitle}
            </h3>
            <dl className="flex flex-col gap-2 text-[12px]">
              <div className="flex justify-between gap-2 border-b pb-1.5" style={{ borderColor: "var(--border-hairline)" }}>
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.pythonLabel}</dt>
                <dd className="font-mono-num">{info?.runtime.python_version ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-2 border-b pb-1.5" style={{ borderColor: "var(--border-hairline)" }}>
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.osLabel}</dt>
                <dd className="font-mono-num text-right">
                  {info ? `${info.runtime.os} (${info.runtime.arch})` : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b pb-1.5" style={{ borderColor: "var(--border-hairline)" }}>
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.torchLabel}</dt>
                <dd className="font-mono-num">{info?.runtime.torch_version ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-2 border-b pb-1.5" style={{ borderColor: "var(--border-hairline)" }}>
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.cudaLabel}</dt>
                <dd
                  className="font-mono-num text-right"
                  style={{
                    color: info?.runtime.cuda_available
                      ? "var(--ready-emerald)"
                      : "var(--text-secondary)",
                  }}
                >
                  {info
                    ? info.runtime.cuda_available
                      ? info.runtime.cuda_device || "CUDA"
                      : "CPU"
                    : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-2 border-b pb-1.5" style={{ borderColor: "var(--border-hairline)" }}>
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.onnxLabel}</dt>
                <dd className="font-mono-num">{info?.runtime.onnx_version ?? "—"}</dd>
              </div>
              <div className="flex flex-col gap-1 pt-0.5">
                <dt style={{ color: "var(--text-muted)" }}>{dict.about.providersLabel}</dt>
                <dd className="font-mono-num text-[11px]" style={{ color: "var(--text-secondary)" }}>
                  {info?.runtime.onnx_providers.join(", ") || "—"}
                </dd>
              </div>
            </dl>
          </section>

          <section
            className="border p-4"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <h3 className="font-display mb-3 text-[14px] font-semibold">
              {dict.about.directoriesTitle}
            </h3>
            <div className="flex flex-col gap-2">
              {dirs.map((d) => (
                <div
                  key={d.label}
                  className="flex items-center justify-between gap-2 border p-2 text-[11.5px]"
                  style={{
                    backgroundColor: "var(--bg-canvas)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  <div className="min-w-0 flex-1">
                    <div className="font-medium">{d.label}</div>
                    <div className="font-mono-num selectable truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {d.path}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void openInExplorer(d.path)}
                    title={dict.desktop.openOutputFolder}
                    className="flex h-7 w-7 shrink-0 items-center justify-center border hover:opacity-80"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-strong)",
                    }}
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* Libraries & Licenses */}
        <div className="grid gap-5 lg:grid-cols-2">
          <section
            className="border p-4"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <h3 className="font-display mb-3 text-[14px] font-semibold">
              {dict.about.librariesTitle}
            </h3>
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 text-[11.5px]">
              {(info?.libraries ?? []).map((lib) => (
                <div
                  key={lib.label}
                  className="flex items-center justify-between border px-2 py-1"
                  style={{
                    backgroundColor: "var(--bg-canvas)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  <span className="truncate">{lib.label}</span>
                  <span className="font-mono-num ml-2 shrink-0" style={{ color: "var(--text-muted)" }}>
                    {lib.version}
                  </span>
                </div>
              ))}
            </div>
          </section>

          <section
            className="border p-4"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <h3 className="font-display mb-3 text-[14px] font-semibold">
              {dict.about.licensesTitle}
            </h3>
            <table className="w-full text-left text-[11.5px]">
              <tbody>
                {(info?.licenses ?? []).map((lic) => (
                  <tr
                    key={lic.name}
                    className="border-b last:border-b-0"
                    style={{ borderColor: "var(--border-hairline)" }}
                  >
                    <td className="py-1.5 font-medium">{lic.name}</td>
                    <td className="font-mono-num py-1.5" style={{ color: "var(--accent)" }}>
                      {lic.license}
                    </td>
                    <td className="py-1.5 text-right" style={{ color: "var(--text-muted)" }}>
                      {lic.owner}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      </div>
    </div>
  );
};
