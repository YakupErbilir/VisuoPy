import type React from "react";

/**
 * Zero-re-render pointer glow helper: writes `--mx` / `--my` directly onto the
 * hovered element so `.cursor-glow-surface` renders a soft rim light without
 * triggering React state updates on mouse movement.
 */
export function handleCursorGlowMove(e: React.PointerEvent<HTMLElement>): void {
  const el = e.currentTarget;
  const rect = el.getBoundingClientRect();
  el.style.setProperty("--mx", `${Math.round(e.clientX - rect.left)}px`);
  el.style.setProperty("--my", `${Math.round(e.clientY - rect.top)}px`);
}

export function handleCursorGlowLeave(e: React.PointerEvent<HTMLElement>): void {
  const el = e.currentTarget;
  el.style.setProperty("--mx", "-240px");
  el.style.setProperty("--my", "-240px");
}
