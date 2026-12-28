import React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { CheckCircle2, Lock, X } from "lucide-react";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";
import { PANEL_TO_BACKEND_KEY } from "../layout/navConfig";

export const PanelGuideDrawer: React.FC = () => {
  const { activePanel, helpOpen, setHelpOpen, models, openModelInManager } = useWorkbench();
  const { dict } = useI18n();

  const guide = dict.guides[activePanel];
  const backendKey = PANEL_TO_BACKEND_KEY[activePanel];
  const linkedModels = models.filter((m) => m.used_in_panels.includes(backendKey));

  return (
    <Dialog.Root open={helpOpen} onOpenChange={setHelpOpen}>
      <Dialog.Portal>
        <Dialog.Overlay
          className="fixed inset-0 z-40 backdrop-blur-[2px]"
          style={{ backgroundColor: "var(--overlay-scrim)" }}
        />
        <Dialog.Content
          className="glass-popover fixed right-0 top-0 bottom-0 z-50 flex w-[400px] max-w-[92vw] flex-col rounded-none border-l"
          style={{
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          <div
            className="flex h-[48px] shrink-0 items-center justify-between border-b px-4"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <Dialog.Title className="font-display text-[14px] font-semibold">
              {guide.title}
            </Dialog.Title>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label={dict.common.close}
                className="flex h-7 w-7 items-center justify-center border"
                style={{
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-secondary)",
                }}
              >
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            <p className="text-[12.5px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {guide.summary}
            </p>

            {/* Workflow steps */}
            <div className="mt-5 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
              <h3
                className="mb-2.5 text-[11px] font-medium uppercase tracking-[0.08em]"
                style={{ color: "var(--text-muted)" }}
              >
                {dict.common.info}
              </h3>
              <ol className="flex flex-col gap-2">
                {guide.steps.map((step, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-[12.5px]">
                    <span
                      className="font-mono-num mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center border text-[10.5px]"
                      style={{
                        borderColor: "var(--border-strong)",
                        backgroundColor: "var(--bg-elevated)",
                        color: "var(--text-primary)",
                      }}
                    >
                      {i + 1}
                    </span>
                    <span style={{ color: "var(--text-secondary)" }}>{step}</span>
                  </li>
                ))}
              </ol>
            </div>

            {/* Tips */}
            {guide.tips.length > 0 && (
              <div className="mt-5 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
                <h3
                  className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {dict.common.warnings}
                </h3>
                <ul className="flex flex-col gap-1.5">
                  {guide.tips.map((tip, i) => (
                    <li
                      key={i}
                      className="border-l-2 pl-2.5 text-[12px]"
                      style={{
                        borderColor: "var(--accent)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {tip}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Linked AI Models */}
            {linkedModels.length > 0 && (
              <div className="mt-5 border-t pt-4" style={{ borderColor: "var(--border-hairline)" }}>
                <h3
                  className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {dict.command.modelsGroup} ({linkedModels.filter((m) => m.installed).length}/
                  {linkedModels.length})
                </h3>
                <div className="flex flex-col gap-1.5">
                  {linkedModels.map((m) => (
                    <button
                      key={m.key}
                      type="button"
                      onClick={() => {
                        setHelpOpen(false);
                        openModelInManager(m.key);
                      }}
                      className="surface-transition flex items-center justify-between border px-2.5 py-2 text-left"
                      style={{
                        backgroundColor: "var(--bg-elevated)",
                        borderColor: m.installed
                          ? "var(--border-hairline)"
                          : "var(--gate-amber-border)",
                      }}
                    >
                      <div className="flex min-w-0 items-center gap-2">
                        {m.installed ? (
                          <CheckCircle2
                            className="h-3.5 w-3.5 shrink-0"
                            style={{ color: "var(--ready-emerald)" }}
                          />
                        ) : (
                          <Lock
                            className="h-3.5 w-3.5 shrink-0"
                            style={{ color: "var(--gate-amber)" }}
                          />
                        )}
                        <span className="truncate text-[12px] font-medium">{m.display_name}</span>
                      </div>
                      <span className="font-mono-num ml-2 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                        {m.approx_size_mb} MB
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
