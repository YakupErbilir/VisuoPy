import React, { useId } from "react";

export interface VisuoPyLogoProps {
  size?: number;
  className?: string;
  showFrame?: boolean;
  animated?: boolean;
  variant?: "badge" | "mark";
}

/**
 * VisuoPy Harmonic Ψ emblem:
 * Deep darkroom obsidian squircle with luminous Cortical V1 indigo→violet
 * gradient harmonic waves crossing a vertical optical axis, anchored by a
 * central focal node for instant legibility from 16px taskbar to 76px hero.
 */
export const VisuoPyLogo: React.FC<VisuoPyLogoProps> = ({
  size = 28,
  className = "",
  showFrame = false,
  animated = false,
  variant = "badge",
}) => {
  const uid = useId().replace(/:/g, "");
  const gradId = `vpy-h-grad-${uid}`;
  const bgId = `vpy-h-bg-${uid}`;
  const glowId = `vpy-h-glow-${uid}`;

  const isMark = variant === "mark";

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
        <linearGradient id={gradId} x1="6" y1="5" x2="42" y2="43" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="color-mix(in srgb, var(--accent, #6366F1) 76%, #FFFFFF)" />
          <stop offset="50%" stopColor="color-mix(in srgb, var(--accent, #6366F1) 42%, var(--accent-2, #A855F7) 58%)" />
          <stop offset="100%" stopColor="color-mix(in srgb, var(--accent-2, #A855F7) 82%, #FFFFFF)" />
        </linearGradient>
        <linearGradient id={bgId} x1="2" y1="2" x2="46" y2="46" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0B0E16" />
          <stop offset="100%" stopColor="#131829" />
        </linearGradient>
        <radialGradient id={glowId} cx="50%" cy="52%" r="50%">
          <stop offset="0%" stopColor="var(--accent-2, #A855F7)" stopOpacity="0.28" />
          <stop offset="62%" stopColor="var(--accent, #6366F1)" stopOpacity="0.1" />
          <stop offset="100%" stopColor="var(--accent, #6366F1)" stopOpacity="0" />
        </radialGradient>
      </defs>

      {!isMark && (
        <>
          {showFrame && (
            <rect
              x="0.75"
              y="0.75"
              width="46.5"
              height="46.5"
              rx="13.5"
              stroke={`url(#${gradId})`}
              strokeWidth="1.2"
              strokeOpacity="0.38"
            />
          )}
          {/* Full-bleed darkroom obsidian squircle with Cortical V1 gradient rim */}
          <rect
            x="1.5"
            y="1.5"
            width="45"
            height="45"
            rx="12.5"
            fill={`url(#${bgId})`}
            stroke={`url(#${gradId})`}
            strokeWidth="1.8"
            strokeOpacity="0.82"
          />
          <rect
            x="1.5"
            y="1.5"
            width="45"
            height="45"
            rx="12.5"
            fill={`url(#${gradId})`}
            fillOpacity="0.06"
          />
          <circle cx="24" cy="25" r="18" fill={`url(#${glowId})`} />
        </>
      )}

      {/* Counter-phase harmonic wave */}
      <path
        d="M8.5 14 C10.5 22, 18.5 19.5, 24 25 C29.5 30.5, 37.5 28, 39.5 17"
        stroke={`url(#${gradId})`}
        strokeWidth="2.5"
        strokeOpacity="0.62"
        strokeLinecap="round"
        className={animated ? "vpy-wave-soft" : undefined}
      />

      {/* Primary bold harmonic wave forming Ψ cup */}
      <path
        d="M8.5 17 C10.5 30.5, 18.5 32.5, 24 25 C29.5 17.5, 37.5 19.5, 39.5 14"
        stroke={`url(#${gradId})`}
        strokeWidth="3.8"
        strokeLinecap="round"
      />

      {/* Vertical optical axis */}
      <line
        x1="24"
        y1="9.5"
        x2="24"
        y2="39"
        stroke={`url(#${gradId})`}
        strokeWidth="3.8"
        strokeLinecap="round"
      />

      {/* Serif base tick */}
      <line
        x1="18.5"
        y1="39"
        x2="29.5"
        y2="39"
        stroke={`url(#${gradId})`}
        strokeWidth="2.8"
        strokeOpacity="0.85"
        strokeLinecap="round"
      />

      {/* Central focal node */}
      <circle
        cx="24"
        cy="25"
        r="3.2"
        fill="#0C0F14"
        stroke={`url(#${gradId})`}
        strokeWidth="2.0"
      />
      <circle cx="24" cy="25" r="1.1" fill="#FFFFFF" />
    </svg>
  );
};
