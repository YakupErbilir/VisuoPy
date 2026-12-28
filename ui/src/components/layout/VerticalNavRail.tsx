import React, { useState } from "react";
import { motion } from "motion/react";
import * as Popover from "@radix-ui/react-popover";
import * as Tooltip from "@radix-ui/react-tooltip";
import { Check, Lock, PanelLeftClose, PanelLeftOpen, Settings2 } from "lucide-react";
import type { UserProfile } from "../../api/types";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";
import { ProfilePasswordModal } from "../profile/ProfilePasswordModal";
import { NAV_GROUPS } from "./navConfig";

function groupAccentVar(groupId: string): string {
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

export const VerticalNavRail: React.FC = () => {
  const {
    activePanel,
    setActivePanel,
    sidebarCollapsed,
    setSidebarCollapsed,
    models,
    installedCount,
    totalCount,
    profiles,
    activeProfile,
    activeProfileKey,
    switchProfile,
    settings,
  } = useWorkbench();
  const { dict } = useI18n();
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [lockedTarget, setLockedTarget] = useState<UserProfile | null>(null);

  const profileName = activeProfile?.display_name || settings?.active_user || "Varsayilan";
  const profileColor = activeProfile?.color || "var(--accent)";
  const profileInitial = (profileName.trim()[0] || "Y").toUpperCase();

  const handleSelectProfile = async (p: UserProfile) => {
    if (p.key === activeProfileKey) {
      setSwitcherOpen(false);
      return;
    }
    if (p.password_enabled) {
      setSwitcherOpen(false);
      setLockedTarget(p);
      return;
    }
    const res = await switchProfile(p.key);
    if (res.ok) {
      setSwitcherOpen(false);
    } else if (res.requiresPassword) {
      setSwitcherOpen(false);
      setLockedTarget(p);
    }
  };

  const panelReadinessDot = (aiPanelKey?: string): "none" | "ready" | "partial" | "locked" => {
    if (!aiPanelKey) return "none";
    const req = models.filter((m) => m.used_in_panels.includes(aiPanelKey));
    if (req.length === 0) return "none";
    const inst = req.filter((m) => m.installed).length;
    if (inst === 0) return "locked";
    if (inst === req.length) return "ready";
    return "partial";
  };

  return (
    <aside
      aria-label={dict.appName}
      className="glass-shell surface-transition relative z-20 flex h-full shrink-0 flex-col border-r"
      style={{
        width: sidebarCollapsed ? 58 : 228,
        borderColor: "var(--border-hairline)",
      }}
    >
      {/* Brand header with spectrum emblem */}
      <div
        className="flex h-[48px] shrink-0 items-center justify-between border-b px-3"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div className="flex min-w-0 items-center gap-2.5 overflow-hidden">
          <div
            className="ui-radius-md flex h-7.5 w-7.5 shrink-0 items-center justify-center border"
            style={{
              borderColor: "color-mix(in srgb, var(--accent) 45%, var(--border-strong))",
              background: "var(--accent-soft)",
              boxShadow:
                "0 0 14px -4px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 100%), transparent)",
            }}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="navBrandGrad" x1="0" y1="0" x2="24" y2="24" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stopColor="var(--accent)" />
                  <stop offset="100%" stopColor="var(--accent-2)" />
                </linearGradient>
              </defs>
              <circle cx="12" cy="12" r="7.5" stroke="url(#navBrandGrad)" strokeWidth="2.1" />
              <line x1="12" y1="2" x2="12" y2="22" stroke="var(--text-muted)" strokeWidth="1.2" />
              <line x1="2" y1="12" x2="22" y2="12" stroke="var(--text-muted)" strokeWidth="1.2" />
              <circle cx="12" cy="12" r="2.3" fill="url(#navBrandGrad)" />
            </svg>
          </div>
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <div
                className="font-display truncate text-[13.5px] font-semibold leading-tight"
                style={{ color: "var(--text-primary)" }}
              >
                {dict.appName}
              </div>
              <div
                className="truncate text-[10.5px] leading-tight"
                style={{ color: "var(--text-muted)" }}
              >
                {dict.appTagline}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Grouped vertical tabs */}
      <nav className="flex-1 overflow-y-auto px-2 py-2.5">
        {NAV_GROUPS.map((group, gIdx) => {
          const grpColor = groupAccentVar(group.id);
          return (
            <div
              key={group.id}
              className={gIdx > 0 ? "mt-3 border-t pt-2.5" : ""}
              style={{ borderColor: "var(--border-hairline)" }}
            >
              {!sidebarCollapsed && (
                <div
                  className="mb-1.5 flex items-center gap-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.08em]"
                  style={{ color: "var(--text-muted)" }}
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: grpColor }}
                  />
                  <span>{dict.groups[group.id]}</span>
                </div>
              )}
              <div className="flex flex-col gap-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = activePanel === item.id;
                  const label = dict.panels[item.id];
                  const dot = panelReadinessDot(item.aiPanelKey);

                  const btn = (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setActivePanel(item.id)}
                      aria-current={isActive ? "page" : undefined}
                      className="surface-transition tactile-press ui-radius-md relative flex h-8 w-full items-center gap-2.5 px-2 text-left"
                      style={{
                        color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
                      }}
                      onMouseEnter={(e) => {
                        if (!isActive) e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                      }}
                      onMouseLeave={(e) => {
                        if (!isActive) e.currentTarget.style.backgroundColor = "transparent";
                      }}
                    >
                      {/* Sliding active pill backdrop */}
                      {isActive && (
                        <motion.span
                          layoutId="nav-active-pill"
                          transition={{ type: "spring", stiffness: 460, damping: 35 }}
                          className="ui-radius-md pointer-events-none absolute inset-0 border"
                          style={{
                            backgroundColor: "var(--accent-soft)",
                            borderColor: "color-mix(in srgb, var(--accent) 32%, var(--border-hairline))",
                            boxShadow:
                              "0 2px 12px -4px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 90%), transparent)",
                          }}
                        />
                      )}
                      {/* Luminous 3px gradient left indicator */}
                      {isActive && (
                        <motion.span
                          layoutId="nav-active-bar"
                          transition={{ type: "spring", stiffness: 480, damping: 36 }}
                          className="ui-radius-pill pointer-events-none absolute left-0 top-1.5 bottom-1.5 w-[3px]"
                          style={{
                            background: "var(--accent-gradient)",
                            boxShadow:
                              "0 0 8px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 140%), transparent)",
                          }}
                        />
                      )}

                      <span className="relative z-10 flex h-5 w-5 shrink-0 items-center justify-center">
                        <Icon
                          className="h-[16px] w-[16px]"
                          strokeWidth={isActive ? 2.1 : 1.75}
                          style={{
                            color: isActive ? "var(--accent)" : grpColor,
                          }}
                        />
                      </span>

                      {!sidebarCollapsed && (
                        <>
                          <span className="relative z-10 min-w-0 flex-1 truncate text-[12.5px] font-medium">
                            {label}
                          </span>
                          {item.id === "models" && (
                            <span
                              className="font-mono-num ui-radius-pill relative z-10 shrink-0 border px-1.5 py-0.5 text-[10px]"
                              style={{
                                borderColor: "var(--border-strong)",
                                color:
                                  installedCount > 0
                                    ? "var(--ready-emerald)"
                                    : "var(--gate-amber)",
                                backgroundColor: "color-mix(in srgb, var(--bg-canvas) 82%, transparent)",
                              }}
                            >
                              {installedCount}/{totalCount}
                            </span>
                          )}
                          {dot !== "none" && (
                            <span
                              className="relative z-10 h-1.5 w-1.5 shrink-0 rounded-full"
                              title={
                                dot === "locked"
                                  ? dict.common.missing
                                  : dot === "ready"
                                    ? dict.common.ready
                                    : dict.common.installed
                              }
                              style={{
                                backgroundColor:
                                  dot === "ready"
                                    ? "var(--ready-emerald)"
                                    : dot === "partial"
                                      ? "var(--accent)"
                                      : "var(--gate-amber)",
                              }}
                            />
                          )}
                        </>
                      )}
                      {sidebarCollapsed && dot !== "none" && (
                        <span
                          className="absolute right-1.5 top-1.5 z-10 h-1.5 w-1.5 rounded-full"
                          style={{
                            backgroundColor:
                              dot === "ready"
                                ? "var(--ready-emerald)"
                                : dot === "partial"
                                  ? "var(--accent)"
                                  : "var(--gate-amber)",
                          }}
                        />
                      )}
                    </button>
                  );

                  if (sidebarCollapsed) {
                    return (
                      <Tooltip.Root key={item.id} delayDuration={150}>
                        <Tooltip.Trigger asChild>{btn}</Tooltip.Trigger>
                        <Tooltip.Portal>
                          <Tooltip.Content
                            side="right"
                            sideOffset={8}
                            className="glass-popover z-50 border px-2.5 py-1.5 text-[12px] font-medium"
                            style={{
                              borderColor: "var(--border-strong)",
                              color: "var(--text-primary)",
                            }}
                          >
                            {label}
                            {item.id === "models" && (
                              <span
                                className="font-mono-num ml-2 text-[11px]"
                                style={{ color: "var(--text-muted)" }}
                              >
                                {installedCount}/{totalCount}
                              </span>
                            )}
                          </Tooltip.Content>
                        </Tooltip.Portal>
                      </Tooltip.Root>
                    );
                  }

                  return btn;
                })}
              </div>
            </div>
          );
        })}
      </nav>

      {/* Quick Profile Switcher */}
      <div
        className="shrink-0 border-t p-1.5"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <Popover.Root open={switcherOpen} onOpenChange={setSwitcherOpen}>
          <Popover.Trigger asChild>
            <button
              type="button"
              title={profileName}
              className="surface-transition tactile-press ui-radius-md flex h-9 w-full items-center gap-2 px-1.5 text-left"
              style={{
                backgroundColor: switcherOpen ? "var(--bg-elevated)" : "transparent",
                color: "var(--text-primary)",
              }}
              onMouseEnter={(e) => {
                if (!switcherOpen) e.currentTarget.style.backgroundColor = "var(--bg-hover)";
              }}
              onMouseLeave={(e) => {
                if (!switcherOpen) e.currentTarget.style.backgroundColor = "transparent";
              }}
            >
              <span
                className="font-display ui-radius-sm flex h-6 w-6 shrink-0 items-center justify-center text-[11px] font-semibold text-white"
                style={{ backgroundColor: profileColor }}
              >
                {profileInitial}
              </span>
              {!sidebarCollapsed && (
                <>
                  <span className="min-w-0 flex-1 truncate text-[12px] font-medium">
                    {profileName}
                  </span>
                  {activeProfile?.password_enabled && (
                    <Lock className="h-3 w-3 shrink-0" style={{ color: "var(--gate-amber)" }} />
                  )}
                </>
              )}
            </button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              side="right"
              align="end"
              sideOffset={8}
              className="glass-popover z-50 w-[236px] border p-1.5"
              style={{
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <div
                className="mb-1 border-b px-2 py-1 text-[10px] font-medium uppercase tracking-[0.08em]"
                style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
              >
                {dict.profile.title}
              </div>
              <div className="flex max-h-[220px] flex-col gap-0.5 overflow-y-auto">
                {profiles.map((p) => {
                  const isAct = p.key === activeProfileKey;
                  return (
                    <button
                      key={p.key}
                      type="button"
                      onClick={() => void handleSelectProfile(p)}
                      className="ui-radius-sm flex h-8 items-center gap-2 px-2 text-left text-[12px] hover:bg-[var(--bg-hover)]"
                      style={{
                        backgroundColor: isAct ? "var(--bg-surface)" : "transparent",
                      }}
                    >
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: p.color || "var(--accent)" }}
                      />
                      <span className="min-w-0 flex-1 truncate">{p.display_name}</span>
                      {p.password_enabled && (
                        <Lock className="h-3 w-3 shrink-0" style={{ color: "var(--gate-amber)" }} />
                      )}
                      {isAct && (
                        <Check className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--ready-emerald)" }} />
                      )}
                    </button>
                  );
                })}
              </div>
              <div className="mt-1 border-t pt-1" style={{ borderColor: "var(--border-hairline)" }}>
                <button
                  type="button"
                  onClick={() => {
                    setSwitcherOpen(false);
                    setActivePanel("profile");
                  }}
                  className="ui-radius-sm flex h-8 w-full items-center gap-2 px-2 text-[11.5px] font-medium hover:bg-[var(--bg-hover)]"
                  style={{ color: "var(--accent)" }}
                >
                  <Settings2 className="h-3.5 w-3.5" />
                  <span>{dict.profile.manageProfiles}</span>
                </button>
              </div>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      </div>

      {/* Collapse button */}
      <div
        className="shrink-0 border-t p-1.5"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <button
          type="button"
          onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
          title={sidebarCollapsed ? dict.common.expandSidebar : dict.common.collapseSidebar}
          className="surface-transition tactile-press ui-radius-md flex h-8 w-full items-center justify-center gap-2 px-2 text-[11.5px]"
          style={{ color: "var(--text-secondary)" }}
          onMouseEnter={(e) => {
            e.currentTarget.style.backgroundColor = "var(--bg-hover)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.backgroundColor = "transparent";
          }}
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <>
              <PanelLeftClose className="h-4 w-4" />
              <span className="flex-1 truncate text-left">{dict.common.collapseSidebar}</span>
            </>
          )}
        </button>
      </div>

      <ProfilePasswordModal
        profile={lockedTarget}
        open={Boolean(lockedTarget)}
        onOpenChange={(open) => {
          if (!open) setLockedTarget(null);
        }}
        onSubmit={async (pw) => {
          if (!lockedTarget) return { ok: false };
          return switchProfile(lockedTarget.key, pw);
        }}
      />
    </aside>
  );
};
