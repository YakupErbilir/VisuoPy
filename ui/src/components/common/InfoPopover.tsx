import React from "react";
import * as Popover from "@radix-ui/react-popover";
import { HelpCircle } from "lucide-react";

interface InfoPopoverProps {
  title: string;
  description: string;
  unit?: string;
  unitLabel?: string;
  badge?: string;
  children?: React.ReactNode;
}

export const InfoPopover: React.FC<InfoPopoverProps> = ({
  title,
  description,
  unit,
  unitLabel = "Unit",
  badge,
  children,
}) => {
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          type="button"
          aria-label={title}
          className="surface-transition inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-sm hover:opacity-100"
          style={{ color: "var(--text-muted)" }}
          onMouseEnter={(e) => {
            e.currentTarget.style.color = "var(--accent)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.color = "var(--text-muted)";
          }}
        >
          <HelpCircle className="h-3.5 w-3.5" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side="top"
          sideOffset={6}
          align="start"
          className="z-50 max-w-[320px] border p-3 text-left"
          style={{
            backgroundColor: "var(--bg-elevated)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="font-display text-[12.5px] font-semibold">{title}</div>
            {badge && (
              <span
                className="font-mono-num shrink-0 border px-1.5 py-0.5 text-[10px]"
                style={{
                  borderColor: "var(--border-strong)",
                  color: "var(--text-secondary)",
                }}
              >
                {badge}
              </span>
            )}
          </div>
          <p className="mt-1.5 text-[12px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            {description}
          </p>
          {unit && (
            <div
              className="mt-2 border-t pt-2 text-[11px]"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <span style={{ color: "var(--text-muted)" }}>{unitLabel}: </span>
              <code className="font-mono-num" style={{ color: "var(--text-primary)" }}>
                {unit}
              </code>
            </div>
          )}
          {children && (
            <div
              className="mt-2 border-t pt-2"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              {children}
            </div>
          )}
          <Popover.Arrow style={{ fill: "var(--border-strong)" }} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
};
