import React, { useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Languages, SunMoon } from "lucide-react";
import {
  HarmonicGuideIcon,
  HarmonicModelIcon,
  HarmonicSearchIcon,
} from "./NeuroIcons";
import { VisuoPyLogo } from "./VisuoPyLogo";
import { useWorkbench } from "../../context/WorkbenchContext";
import { pickLocalized, useI18n } from "../../i18n";
import { NAV_GROUPS } from "../layout/navConfig";

export const CommandPalette: React.FC = () => {
  const {
    commandPaletteOpen,
    setCommandPaletteOpen,
    setActivePanel,
    openModelInManager,
    models,
    changeLanguage,
    theme,
    setTheme,
    setHelpOpen,
  } = useWorkbench();
  const { dict, lang } = useI18n();
  const [query, setQuery] = useState("");

  const q = query.trim().toLowerCase();

  const matchingPanels = useMemo(
    () =>
      NAV_GROUPS.flatMap((g) => g.items).filter((item) => {
        if (!q) return true;
        return (
          dict.panels[item.id].toLowerCase().includes(q) ||
          item.id.toLowerCase().includes(q)
        );
      }),
    [q, dict]
  );

  const matchingModels = useMemo(
    () =>
      models.filter((m) => {
        if (!q) return true;
        const purpose = pickLocalized(lang, {
          tr: m.purpose_tr,
          en: m.purpose_en,
        });
        return (
          m.display_name.toLowerCase().includes(q) ||
          m.key.toLowerCase().includes(q) ||
          m.model_id.toLowerCase().includes(q) ||
          purpose.toLowerCase().includes(q)
        );
      }),
    [q, models, lang]
  );

  const closeAndReset = () => {
    setCommandPaletteOpen(false);
    setQuery("");
  };

  return (
    <Dialog.Root
      open={commandPaletteOpen}
      onOpenChange={(open) => {
        setCommandPaletteOpen(open);
        if (!open) setQuery("");
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay
          className="fixed inset-0 z-50 backdrop-blur-[3px]"
          style={{ backgroundColor: "var(--overlay-scrim)" }}
        />
        <Dialog.Content
          aria-label={dict.common.commandPalette}
          className="liquid-menu fixed left-1/2 top-[12vh] z-50 flex w-[560px] max-w-[92vw] -translate-x-1/2 flex-col overflow-hidden border"
          style={{
            color: "var(--text-primary)",
          }}
        >
          <Dialog.Title className="sr-only">{dict.common.commandPalette}</Dialog.Title>
          <div
            className="flex h-11 items-center gap-2.5 border-b px-3"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <VisuoPyLogo size={18} className="shrink-0" />
            <HarmonicSearchIcon className="h-4 w-4 shrink-0" style={{ color: "var(--text-muted)" }} />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={dict.common.commandPlaceholder}
              className="flex-1 bg-transparent text-[13px] outline-none"
            />
            <kbd
              className="font-mono-num border px-1.5 py-0.5 text-[10px]"
              style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
            >
              ESC
            </kbd>
          </div>

          <div className="max-h-[420px] overflow-y-auto p-2">
            {/* Panels */}
            {matchingPanels.length > 0 && (
              <div className="mb-2">
                <div
                  className="px-2 py-1 text-[10px] font-medium uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {dict.command.panelsGroup}
                </div>
                {matchingPanels.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setActivePanel(item.id);
                        closeAndReset();
                      }}
                      className="flex w-full items-center gap-2.5 px-2.5 py-1.5 text-left text-[12.5px]"
                      onMouseEnter={(e) => {
                        e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.backgroundColor = "transparent";
                      }}
                    >
                      <Icon className="h-4 w-4 shrink-0" style={{ color: "var(--text-muted)" }} />
                      <span>{dict.panels[item.id]}</span>
                    </button>
                  );
                })}
              </div>
            )}

            {/* AI Models */}
            {matchingModels.length > 0 && (
              <div
                className="mb-2 border-t pt-2"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <div
                  className="px-2 py-1 text-[10px] font-medium uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {dict.command.modelsGroup}
                </div>
                {matchingModels.slice(0, 8).map((m) => (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => {
                      openModelInManager(m.key);
                      closeAndReset();
                    }}
                    className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left text-[12.5px]"
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = "transparent";
                    }}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <HarmonicModelIcon className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
                      <span className="truncate">{m.display_name}</span>
                    </div>
                    <span
                      className="font-mono-num shrink-0 text-[10.5px]"
                      style={{
                        color: m.installed ? "var(--ready-emerald)" : "var(--gate-amber)",
                      }}
                    >
                      {m.installed ? dict.common.ready : `${m.approx_size_mb} MB`}
                    </span>
                  </button>
                ))}
              </div>
            )}

            {/* Quick actions */}
            <div className="border-t pt-2" style={{ borderColor: "var(--border-hairline)" }}>
              <div
                className="px-2 py-1 text-[10px] font-medium uppercase tracking-[0.08em]"
                style={{ color: "var(--text-muted)" }}
              >
                {dict.command.actionsGroup}
              </div>
              <button
                type="button"
                onClick={() => {
                  closeAndReset();
                  setHelpOpen(true);
                }}
                className="flex w-full items-center gap-2.5 px-2.5 py-1.5 text-left text-[12.5px]"
                onMouseEnter={(e) => {
                  e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.backgroundColor = "transparent";
                }}
              >
                <HarmonicGuideIcon className="h-4 w-4" style={{ color: "var(--text-muted)" }} />
                <span>{dict.command.openGuide}</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setTheme(theme === "darkroom" ? "daylight" : "darkroom");
                  closeAndReset();
                }}
                className="flex w-full items-center gap-2.5 px-2.5 py-1.5 text-left text-[12.5px]"
                onMouseEnter={(e) => {
                  e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.backgroundColor = "transparent";
                }}
              >
                <SunMoon className="h-4 w-4" style={{ color: "var(--text-muted)" }} />
                <span>{dict.common.toggleTheme}</span>
              </button>
              {(
                [
                  { code: "tr", label: dict.command.switchToTr },
                  { code: "en", label: dict.command.switchToEn },
                ] as const
              ).map((entry) => (
                <button
                  key={entry.code}
                  type="button"
                  onClick={() => {
                    changeLanguage(entry.code);
                    closeAndReset();
                  }}
                  className="flex w-full items-center gap-2.5 px-2.5 py-1.5 text-left text-[12.5px]"
                  onMouseEnter={(e) => {
                    e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.backgroundColor = "transparent";
                  }}
                >
                  <Languages className="h-4 w-4" style={{ color: "var(--text-muted)" }} />
                  <span>{entry.label}</span>
                </button>
              ))}
            </div>

            {matchingPanels.length === 0 && matchingModels.length === 0 && (
              <div className="py-6 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                {dict.common.noResults}
              </div>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
