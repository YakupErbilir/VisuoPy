import React, { useId } from "react";

export interface VisuoPyLogoProps {
  size?: number;
  className?: string;
  showFrame?: boolean;
  animated?: boolean;
}

/**
 * VisuoPy Harmonic Ψ emblem:
 * Two opposing sinusoidal waves crossing a vertical optical axis inside
 * a soft rounded frame, anchored by a central focal node.
 */
export const VisuoPyLogo: React.FC<VisuoPyLogoProps> = ({
  size = 24,
  className = "",
  showFrame = false,
  animated = false,
}) => {
  const uid = useId().replace(/:/g, "");
  const gradId = `vpy-h-grad-${uid}`;
  const glowId = `vpy-h-glow-${uid}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="7" y1="6" x2="41" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="var(--accent, #6366F1)" />
          <stop offset="100%" stopColor="var(--accent-2, #A855F7)" />
        </linearGradient>
        <radialGradient id={glowId} cx="50%" cy="52%" r="48%">
          <stop offset="0%" stopColor="var(--accent-2, #A855F7)" stopOpacity="0.22" />
          <stop offset="100%" stopColor="var(--accent, #6366F1)" stopOpacity="0" />
        </radialGradient>
      </defs>

      {showFrame && (
        <rect
          x="1.5"
          y="1.5"
          width="45"
          height="45"
          rx="12"
          fill="var(--bg-surface, #0C0F14)"
          stroke="var(--border-strong, #364053)"
          strokeWidth="1.2"
        />
      )}

      {/* Integral Harmonic Ψ rounded squircle */}
      <rect
        x="5.5"
        y="5.5"
        width="37"
        height="37"
        rx="11"
        fill={`url(#${gradId})`}
        fillOpacity="0.09"
        stroke={`url(#${gradId})`}
        strokeWidth="1.7"
        strokeOpacity="0.52"
      />
      <circle cx="24" cy="25" r="14" fill={`url(#${glowId})`} />

      {/* Counter-phase harmonic wave */}
      <path
        d="M11.5 14 C12.5 20.5, 19.5 18.5, 24 25 C28.5 31.5, 35.5 29.5, 36.5 16.5"
        stroke={`url(#${gradId})`}
        strokeWidth="2.1"
        strokeOpacity="0.58"
        strokeLinecap="round"
        className={animated ? "vpy-wave-soft" : undefined}
      />

      {/* Primary harmonic wave forming Ψ cup */}
      <path
        d="M11.5 16.5 C12.5 29.5, 19.5 31.5, 24 25 C28.5 18.5, 35.5 20.5, 36.5 14"
        stroke={`url(#${gradId})`}
        strokeWidth="2.7"
        strokeLinecap="round"
      />

      {/* Vertical optical axis */}
      <line
        x1="24"
        y1="11.5"
        x2="24"
        y2="37.5"
        stroke={`url(#${gradId})`}
        strokeWidth="2.8"
        strokeLinecap="round"
      />

      {/* Subtle base tick */}
      <line
        x1="19.5"
        y1="37.5"
        x2="28.5"
        y2="37.5"
        stroke={`url(#${gradId})`}
        strokeWidth="2"
        strokeLinecap="round"
        strokeOpacity="0.72"
      />

      {/* Central focal node */}
      <circle
        cx="24"
        cy="25"
        r="2.3"
        fill="var(--bg-canvas, #0C0F14)"
        stroke={`url(#${gradId})`}
        strokeWidth="1.5"
      />
      <circle cx="24" cy="25" r="0.85" fill="#FFFFFF" fillOpacity="0.92" />
    </svg>
  );
};
