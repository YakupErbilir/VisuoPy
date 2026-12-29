import React from "react";

export type NeuroIconProps = React.SVGProps<SVGSVGElement> & {
  strokeWidth?: number;
};

/**
 * Unified Harmonic icon family (24×24 viewBox):
 * Matches VisuoPy's Harmonic Ψ logo language — smooth rounded geometry,
 * flowing dual-opacity strokes, soft translucent accents, and crisp focal dots.
 */

/* ── 16 Navigation Rail Icons ────────────────────────────────────────── */

/** 1. Scenario Studio — harmonic S-curve branches merging into output node */
export const NeuroWorkflowIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M7.5 6.8 C12.2 6.8, 11.4 12, 16.2 12" />
    <path d="M7.5 17.2 C12.2 17.2, 11.4 12, 16.2 12" strokeOpacity="0.55" />
    <circle cx="5.2" cy="6.8" r="2.2" fill="currentColor" fillOpacity="0.14" />
    <circle cx="5.2" cy="17.2" r="2.2" fill="currentColor" fillOpacity="0.08" />
    <circle cx="18.8" cy="12" r="2.7" fill="currentColor" fillOpacity="0.18" />
    <circle cx="18.8" cy="12" r="1.05" fill="currentColor" stroke="none" />
  </svg>
);

/** 2. Python Studio — miniature Harmonic Ψ paired with crisp code chevron */
export const PsiCodeIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M4.2 7.8 C4.8 14.5, 8.2 15.2, 9.8 12 C11.4 8.8, 14.8 9.5, 15.4 6.5" />
    <path d="M4.2 6.5 C4.8 9.5, 8.2 8.8, 9.8 12 C11.4 15.2, 14.8 14.5, 15.4 7.8" strokeOpacity="0.45" />
    <line x1="9.8" y1="4.8" x2="9.8" y2="19.2" />
    <line x1="7.8" y1="19.2" x2="11.8" y2="19.2" strokeOpacity="0.65" />
    <path d="M17.6 8.8 L20.8 12 L17.6 15.2" />
    <circle cx="9.8" cy="12" r="1.1" fill="currentColor" stroke="none" />
  </svg>
);

/** 3. Stimulus Editor — rounded Gabor aperture with tapered harmonic bands */
export const GaborGratingIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="3.5" width="17" height="17" rx="6" fill="currentColor" fillOpacity="0.08" />
    <line x1="7" y1="13" x2="13" y2="7" strokeOpacity="0.45" />
    <line x1="7.6" y1="16.4" x2="16.4" y2="7.6" />
    <line x1="11" y1="17" x2="17" y2="11" strokeOpacity="0.45" />
    <circle cx="12" cy="12" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

/** 4. Smart Studio — soft corner focus arcs around harmonic subject silhouette */
export const RetinalFocusIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M3.8 8.2 V6.2 A2.4 2.4 0 0 1 6.2 3.8 H8.2" strokeOpacity="0.65" />
    <path d="M15.8 3.8 H17.8 A2.4 2.4 0 0 1 20.2 6.2 V8.2" strokeOpacity="0.65" />
    <path d="M20.2 15.8 V17.8 A2.4 2.4 0 0 1 17.8 20.2 H15.8" strokeOpacity="0.65" />
    <path d="M8.2 20.2 H6.2 A2.4 2.4 0 0 1 3.8 17.8 V15.8" strokeOpacity="0.65" />
    <circle cx="12" cy="9.4" r="2.5" fill="currentColor" fillOpacity="0.14" />
    <path d="M7.6 16.8 C8.5 14, 10.2 12.8, 12 12.8 C13.8 12.8, 15.5 14, 16.4 16.8" />
    <circle cx="12" cy="9.4" r="0.9" fill="currentColor" stroke="none" />
  </svg>
);

/** 5. Quality Enhancer (IQE) — sleek 4-point optical star + harmonic wave */
export const HarmonicEnhanceIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M11 3.5 C11.6 7.8, 14.2 10.4, 18.5 11 C14.2 11.6, 11.6 14.2, 11 18.5 C10.4 14.2, 7.8 11.6, 3.5 11 C7.8 10.4, 10.4 7.8, 11 3.5 Z" fill="currentColor" fillOpacity="0.12" />
    <path d="M15.5 18.8 C17 16.8, 18.5 20.8, 20.2 18.4" strokeOpacity="0.58" />
    <circle cx="18.2" cy="5.8" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

/** 6. Morph Studio — twin intertwined phase-shifted sine waves (Harmonic Ψ cousin) */
export const NeuralMorphIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M3 10.5 C6.2 4.8, 10.2 4.8, 12 12 C13.8 19.2, 17.8 19.2, 21 13.5" />
    <path d="M3 13.5 C6.2 19.2, 10.2 19.2, 12 12 C13.8 4.8, 17.8 4.8, 21 10.5" strokeOpacity="0.52" />
    <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
  </svg>
);

/** 7. Resizer — nested rounded frames with diagonal scale stroke */
export const HarmonicResizeIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="3.5" width="17" height="17" rx="4.5" strokeOpacity="0.45" strokeDasharray="3 2.5" />
    <rect x="4" y="10" width="10" height="10" rx="3" fill="currentColor" fillOpacity="0.12" />
    <path d="M13 11 L18 6" />
    <path d="M14.2 6 H18 V9.8" />
    <circle cx="9" cy="15" r="1.1" fill="currentColor" stroke="none" />
  </svg>
);

/** 8. Renamer — rounded file card with harmonic signature wave & cursor */
export const HarmonicRenameIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="5" width="17" height="14" rx="4" fill="currentColor" fillOpacity="0.08" />
    <path d="M6.8 12.2 C8.2 9.4, 9.6 15, 11.2 12.2 C12.4 10, 13.4 14.2, 14.5 12.2" />
    <line x1="16.8" y1="8.8" x2="16.8" y2="15.2" strokeOpacity="0.72" />
    <circle cx="16.8" cy="15.2" r="0.9" fill="currentColor" stroke="none" />
  </svg>
);

/** 9. Visual Analyzer — concentric rings with 4 cardinal ticks & center dot */
export const FovealReticleIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="12" cy="12" r="8.2" fill="currentColor" fillOpacity="0.06" />
    <circle cx="12" cy="12" r="4.2" strokeOpacity="0.55" />
    <line x1="12" y1="2.2" x2="12" y2="5.6" strokeOpacity="0.7" />
    <line x1="12" y1="18.4" x2="12" y2="21.8" strokeOpacity="0.7" />
    <line x1="2.2" y1="12" x2="5.6" y2="12" strokeOpacity="0.7" />
    <line x1="18.4" y1="12" x2="21.8" y2="12" strokeOpacity="0.7" />
    <circle cx="12" cy="12" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

/** 10. AI Classification — smooth Bezier hierarchy nodes */
export const CorticalClassifyIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M6.6 12 C9 12, 9 7.2, 11 7.2" strokeOpacity="0.65" />
    <path d="M6.6 12 C9 12, 9 16.8, 11 16.8" strokeOpacity="0.65" />
    <path d="M14 7.2 C16 7.2, 16 5.6, 17.8 5.6" strokeOpacity="0.48" />
    <path d="M14 7.2 C16 7.2, 16 12, 17.8 12" strokeOpacity="0.48" />
    <path d="M14 16.8 C16 16.8, 16 12, 17.8 12" strokeOpacity="0.48" />
    <path d="M14 16.8 C16 16.8, 16 18.4, 17.8 18.4" strokeOpacity="0.48" />
    <circle cx="4.8" cy="12" r="1.9" fill="currentColor" fillOpacity="0.16" />
    <circle cx="12.4" cy="7.2" r="1.7" fill="currentColor" fillOpacity="0.12" />
    <circle cx="12.4" cy="16.8" r="1.7" fill="currentColor" fillOpacity="0.12" />
    <circle cx="19.3" cy="5.6" r="1.4" fill="currentColor" stroke="none" fillOpacity="0.7" />
    <circle cx="19.3" cy="12" r="1.5" fill="currentColor" stroke="none" />
    <circle cx="19.3" cy="18.4" r="1.4" fill="currentColor" stroke="none" fillOpacity="0.7" />
  </svg>
);

/** 11. Hash & Dedup — twin concentric perceptual-hash rings with harmonic weave */
export const HarmonicHashIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="9.6" cy="12" r="5.6" fill="currentColor" fillOpacity="0.08" />
    <circle cx="14.4" cy="12" r="5.6" strokeOpacity="0.58" />
    <path d="M8.5 8.5 L15.5 15.5" strokeOpacity="0.48" />
    <path d="M15.5 8.5 L8.5 15.5" strokeOpacity="0.48" />
    <circle cx="12" cy="12" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

/** 12. Vision Calculator — visual-angle cone with harmonic θ arc */
export const OpticDegreeIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <line x1="4.2" y1="12" x2="19.2" y2="5.2" />
    <line x1="4.2" y1="12" x2="19.2" y2="18.8" strokeOpacity="0.72" />
    <line x1="19.2" y1="4.6" x2="19.2" y2="19.4" strokeOpacity="0.48" />
    <path d="M10.8 9 A7.2 7.2 0 0 1 10.8 15" />
    <circle cx="4.2" cy="12" r="1.6" fill="currentColor" stroke="none" />
    <circle cx="19.2" cy="12" r="1.05" fill="currentColor" stroke="none" />
  </svg>
);

/** 13. Model Manager — rounded squircle module with internal harmonic wave */
export const HarmonicModelIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="5" y="5" width="14" height="14" rx="4.5" fill="currentColor" fillOpacity="0.09" />
    <path d="M8.2 12 C9.4 8.6, 10.8 15.4, 12 12 C13.2 8.6, 14.6 15.4, 15.8 12" />
    <line x1="9.5" y1="2.4" x2="9.5" y2="5" strokeOpacity="0.55" />
    <line x1="14.5" y1="2.4" x2="14.5" y2="5" strokeOpacity="0.55" />
    <line x1="9.5" y1="19" x2="9.5" y2="21.6" strokeOpacity="0.55" />
    <line x1="14.5" y1="19" x2="14.5" y2="21.6" strokeOpacity="0.55" />
    <line x1="2.4" y1="12" x2="5" y2="12" strokeOpacity="0.55" />
    <line x1="19" y1="12" x2="21.6" y2="12" strokeOpacity="0.55" />
  </svg>
);

/** 14. User Profiles — rounded frame enclosing smooth silhouette & head halo */
export const HarmonicProfileIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="12" cy="12" r="8.6" strokeOpacity="0.48" fill="currentColor" fillOpacity="0.06" />
    <circle cx="12" cy="9.4" r="2.7" fill="currentColor" fillOpacity="0.14" />
    <path d="M6.8 18.2 C7.8 14.9, 9.7 13.7, 12 13.7 C14.3 13.7, 16.2 14.9, 17.2 18.2" />
  </svg>
);

/** 15. Settings — 3 horizontal rails with alternating harmonic slider nodes */
export const HarmonicSettingsIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <line x1="4" y1="7" x2="20" y2="7" strokeOpacity="0.45" />
    <line x1="4" y1="12" x2="20" y2="12" strokeOpacity="0.45" />
    <line x1="4" y1="17" x2="20" y2="17" strokeOpacity="0.45" />
    <circle cx="9" cy="7" r="2.1" fill="currentColor" fillOpacity="0.18" />
    <circle cx="15.5" cy="12" r="2.1" fill="currentColor" />
    <circle cx="10.5" cy="17" r="2.1" fill="currentColor" fillOpacity="0.18" />
  </svg>
);

/** 16. About — rounded squircle with calm minimal i and subtle dot */
export const HarmonicInfoIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.8" y="3.8" width="16.4" height="16.4" rx="5.8" fill="currentColor" fillOpacity="0.08" />
    <line x1="12" y1="11.2" x2="12" y2="16.4" />
    <circle cx="12" cy="8" r="1.2" fill="currentColor" stroke="none" />
  </svg>
);

/* ── Core Shell & Chrome Harmonic Utility Icons ──────────────────────── */

/** Single mode — single rounded frame with center focal dot */
export const HarmonicSingleIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="4.5" y="4.5" width="15" height="15" rx="4.5" fill="currentColor" fillOpacity="0.10" />
    <path d="M8.5 14.5 C10 12.2, 11.4 13.8, 13.4 11.2 C14.4 9.8, 15.2 10.8, 16 10" strokeOpacity="0.6" />
    <circle cx="9.2" cy="9.2" r="1.2" fill="currentColor" stroke="none" />
  </svg>
);

/** Batch mode & Glass surface — stacked translucent frames with harmonic offset */
export const HarmonicBatchIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="7.5" y="3.8" width="12.7" height="12.7" rx="3.8" strokeOpacity="0.45" />
    <rect x="3.8" y="7.5" width="12.7" height="12.7" rx="3.8" fill="currentColor" fillOpacity="0.12" />
    <circle cx="10.2" cy="13.8" r="1.15" fill="currentColor" stroke="none" />
  </svg>
);

/** Search / Command Palette — lens loupe with internal crescent sheen */
export const HarmonicSearchIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="10.8" cy="10.8" r="6.4" fill="currentColor" fillOpacity="0.08" />
    <path d="M8 9.2 A3.6 3.6 0 0 1 11.8 7" strokeOpacity="0.55" />
    <line x1="15.6" y1="15.6" x2="20" y2="20" />
  </svg>
);

/** Notifications — harmonic bell contour with soft acoustic arc */
export const HarmonicBellIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M6.2 15.8 C6.8 14, 7.2 12.2, 7.2 10.2 A4.8 4.8 0 0 1 16.8 10.2 C16.8 12.2, 17.2 14, 17.8 15.8 H6.2 Z" fill="currentColor" fillOpacity="0.10" />
    <path d="M10.2 18.4 A2 2 0 0 0 13.8 18.4" />
    <path d="M18.6 6.2 A5.2 5.2 0 0 1 20.2 9.4" strokeOpacity="0.48" />
  </svg>
);

/** Active Jobs / Pulse — smooth harmonic sine wave with anchor dot */
export const HarmonicPulseIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M2.8 12 C5.2 12, 6.2 12, 7.5 8.5 C8.8 5, 10.2 19, 12 12 C13.8 5, 15.2 17, 16.6 12 C17.8 12, 18.8 12, 21.2 12" />
    <circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none" />
  </svg>
);

/** Light theme — optical sun with 4 soft cardinal rays */
export const HarmonicSunIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="12" cy="12" r="4.4" fill="currentColor" fillOpacity="0.14" />
    <line x1="12" y1="3" x2="12" y2="5.4" />
    <line x1="12" y1="18.6" x2="12" y2="21" />
    <line x1="3" y1="12" x2="5.4" y2="12" />
    <line x1="18.6" y1="12" x2="21" y2="12" />
    <circle cx="17.8" cy="6.2" r="0.9" fill="currentColor" stroke="none" fillOpacity="0.55" />
    <circle cx="6.2" cy="17.8" r="0.9" fill="currentColor" stroke="none" fillOpacity="0.55" />
  </svg>
);

/** Dark theme — smooth crescent with focal star dot */
export const HarmonicMoonIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M18.8 14.6 A7.2 7.2 0 1 1 9.4 5.2 A5.8 5.8 0 0 0 18.8 14.6 Z" fill="currentColor" fillOpacity="0.12" />
    <circle cx="17.4" cy="6.6" r="1.15" fill="currentColor" stroke="none" />
  </svg>
);

/** Panel Guide — harmonic rounded aperture with calm ? mark */
export const HarmonicGuideIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="12" cy="12" r="8.4" fill="currentColor" fillOpacity="0.08" />
    <path d="M9.6 9.5 A2.4 2.4 0 1 1 13.6 11.4 C12.8 12.1, 12 12.5, 12 13.6" />
    <circle cx="12" cy="16.4" r="1.1" fill="currentColor" stroke="none" />
  </svg>
);

/** Log Drawer — rounded console frame with chevron & pulse dot */
export const HarmonicTerminalIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="4.2" fill="currentColor" fillOpacity="0.08" />
    <path d="M7.5 9.2 L10.6 12 L7.5 14.8" />
    <line x1="12.6" y1="14.8" x2="16.4" y2="14.8" strokeOpacity="0.6" />
    <circle cx="16.5" cy="9.2" r="1.05" fill="currentColor" stroke="none" />
  </svg>
);

/** Sidebar Collapse */
export const HarmonicRailCollapseIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="4" fill="currentColor" fillOpacity="0.06" />
    <line x1="9" y1="4.5" x2="9" y2="19.5" strokeOpacity="0.55" />
    <path d="M15.6 9.5 L13 12 L15.6 14.5" />
  </svg>
);

/** Sidebar Expand */
export const HarmonicRailExpandIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="4" fill="currentColor" fillOpacity="0.06" />
    <line x1="9" y1="4.5" x2="9" y2="19.5" strokeOpacity="0.55" />
    <path d="M13 9.5 L15.6 12 L13 14.5" />
  </svg>
);

/** Rounded optical play glyph */
export const HarmonicPlayIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M8 5.8 C8 4.8, 9.1 4.2, 9.9 4.8 L18.4 10.9 C19.1 11.4, 19.1 12.6, 18.4 13.1 L9.9 19.2 C9.1 19.8, 8 19.2, 8 18.2 Z" fill="currentColor" fillOpacity="0.22" />
  </svg>
);

/** Appearance / Palette — rounded droplet ring with dual dots */
export const HarmonicPaletteIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <circle cx="12" cy="12" r="8.2" fill="currentColor" fillOpacity="0.08" />
    <path d="M7.5 14.5 C9.2 11.5, 11.8 11.5, 13.2 14 C14.5 16.2, 16.2 15.2, 17 13.2" strokeOpacity="0.55" />
    <circle cx="9.2" cy="9" r="1.3" fill="currentColor" stroke="none" />
    <circle cx="14.2" cy="8.2" r="1.15" fill="currentColor" stroke="none" fillOpacity="0.65" />
  </svg>
);

/** Liquid Glass surface finish — smooth droplet with internal sheen arc */
export const HarmonicLiquidIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <path d="M12 3.8 C12 3.8, 5.8 10.4, 5.8 14.6 A6.2 6.2 0 0 0 18.2 14.6 C18.2 10.4, 12 3.8, 12 3.8 Z" fill="currentColor" fillOpacity="0.14" />
    <path d="M9.4 14.8 A2.8 2.8 0 0 0 12 17.5" strokeOpacity="0.65" />
  </svg>
);

/** Flat Matte surface finish — calm single rounded square */
export const HarmonicFlatIcon: React.FC<NeuroIconProps> = ({
  strokeWidth = 1.75,
  ...props
}) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" {...props}>
    <rect x="4.5" y="4.5" width="15" height="15" rx="4" fill="currentColor" fillOpacity="0.06" />
  </svg>
);
