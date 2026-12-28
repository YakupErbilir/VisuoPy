import { motion } from "motion/react";
import type { LucideIcon } from "lucide-react";

export interface KineticTabItem<T extends string> {
  id: T;
  label: string;
  icon?: LucideIcon;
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
      className={`ui-radius-md inline-flex flex-wrap items-center gap-0.5 border p-0.5 ${
        fullWidth ? "flex w-full" : "self-start"
      } ${className}`}
      style={{
        backgroundColor: "color-mix(in srgb, var(--bg-canvas) 82%, transparent)",
        borderColor: "var(--border-hairline)",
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
                className="ui-radius-sm pointer-events-none absolute inset-0 border"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  backgroundImage:
                    "linear-gradient(180deg, rgba(255,255,255,0.06) 0%, transparent 100%)",
                  borderColor: "color-mix(in srgb, var(--accent) 38%, var(--border-strong))",
                  boxShadow:
                    "0 2px 8px -2px color-mix(in srgb, var(--accent) calc(var(--glow-alpha) * 70%), transparent)",
                }}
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
