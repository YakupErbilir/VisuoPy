import type React from "react";
import { motion } from "motion/react";

export type TabIconComponent = React.ComponentType<{
  className?: string;
  strokeWidth?: number;
  style?: React.CSSProperties;
}>;

export interface KineticTabItem<T extends string> {
  id: T;
  label: string;
  icon?: TabIconComponent;
  badge?: string | number;
  color?: string;
}

interface KineticTabsProps<T extends string> {
  items: readonly KineticTabItem<T>[];
  value: T;
  onChange: (id: T) => void;
  layoutId: string;
  size?: "sm" | "md";
  fullWidth?: boolean;
  className?: string;
}

export function KineticTabs<T extends string>({
  items,
  value,
  onChange,
  layoutId,
  size = "md",
  fullWidth = false,
  className = "",
}: KineticTabsProps<T>) {
  const padCls = size === "sm" ? "px-2.5 py-1 text-[11px]" : "px-3.5 py-1.5 text-[12px]";
  const iconCls = size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5";

  return (
    <div
      role="tablist"
      className={`ui-radius-md inline-flex flex-wrap items-center gap-0.5 border p-0.5 backdrop-blur-md ${
        fullWidth ? "flex w-full" : "self-start"
      } ${className}`}
      style={{
        backgroundColor: "var(--liquid-btn-bg)",
        backgroundImage: "var(--liquid-specular)",
        borderColor: "var(--liquid-border)",
        boxShadow: "inset 0 1px 0 var(--glass-highlight)",
      }}
    >
      {items.map((item) => {
        const Icon = item.icon;
        const active = item.id === value;
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={`tactile-press ui-radius-sm relative inline-flex items-center justify-center gap-1.5 font-medium transition-colors ${padCls} ${
              fullWidth ? "min-w-0 flex-1" : ""
            }`}
            style={{
              color: active ? "var(--text-primary)" : "var(--text-secondary)",
            }}
          >
            {active && (
              <motion.span
                layoutId={layoutId}
                transition={{ type: "spring", stiffness: 480, damping: 36 }}
                className="nav-liquid-pill ui-radius-sm pointer-events-none absolute inset-0 border"
              />
            )}
            <span className="relative z-10 inline-flex min-w-0 items-center gap-1.5">
              {Icon && (
                <Icon
                  className={`${iconCls} shrink-0`}
                  style={{
                    color: active ? item.color || "var(--accent)" : "var(--text-muted)",
                  }}
                />
              )}
              <span className="truncate">{item.label}</span>
              {item.badge !== undefined && (
                <span
                  className="font-mono-num ui-radius-pill px-1.5 py-0 text-[10px] leading-tight"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "var(--bg-surface)",
                    color: active ? "var(--accent)" : "var(--text-muted)",
                  }}
                >
                  {item.badge}
                </span>
              )}
            </span>
          </button>
        );
      })}
    </div>
  );
}
