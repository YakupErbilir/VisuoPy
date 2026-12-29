import type React from "react";
import {
  CorticalClassifyIcon,
  FovealReticleIcon,
  GaborGratingIcon,
  HarmonicEnhanceIcon,
  HarmonicHashIcon,
  HarmonicInfoIcon,
  HarmonicModelIcon,
  HarmonicProfileIcon,
  HarmonicPulseIcon,
  HarmonicRenameIcon,
  HarmonicResizeIcon,
  HarmonicSettingsIcon,
  NeuralMorphIcon,
  NeuroWorkflowIcon,
  OpticDegreeIcon,
  PsiCodeIcon,
  RetinalFocusIcon,
} from "../common/NeuroIcons";
import type { PanelId } from "../../api/types";

export type NavIconComponent = React.ComponentType<{
  className?: string;
  strokeWidth?: number;
  style?: React.CSSProperties;
}>;

export interface NavItemDef {
  id: PanelId;
  icon: NavIconComponent;
  aiPanelKey?: string;
}

export interface NavGroupDef {
  id: "workbench" | "stimulusLab" | "analysisAi" | "system";
  items: NavItemDef[];
}

export const NAV_GROUPS: NavGroupDef[] = [
  {
    id: "workbench",
    items: [
      { id: "scenario", icon: NeuroWorkflowIcon },
      { id: "python_lab", icon: PsiCodeIcon },
    ],
  },
  {
    id: "stimulusLab",
    items: [
      { id: "editor", icon: GaborGratingIcon },
      { id: "smart_studio", icon: RetinalFocusIcon, aiPanelKey: "smart_studio" },
      { id: "iqe", icon: HarmonicEnhanceIcon, aiPanelKey: "image_quality_enhancer" },
      { id: "morph", icon: NeuralMorphIcon },
      { id: "resizer", icon: HarmonicResizeIcon },
      { id: "renamer", icon: HarmonicRenameIcon },
    ],
  },
  {
    id: "analysisAi",
    items: [
      { id: "analyzer", icon: FovealReticleIcon, aiPanelKey: "analyzer" },
      { id: "ai_classification", icon: CorticalClassifyIcon, aiPanelKey: "ai_classification" },
      { id: "hash", icon: HarmonicHashIcon },
      { id: "calculator", icon: OpticDegreeIcon },
    ],
  },
  {
    id: "system",
    items: [
      { id: "models", icon: HarmonicModelIcon },
      { id: "profile", icon: HarmonicProfileIcon },
      { id: "settings", icon: HarmonicSettingsIcon },
      { id: "about", icon: HarmonicInfoIcon },
    ],
  },
];

export const ALL_PANEL_IDS: PanelId[] = NAV_GROUPS.flatMap((g) =>
  g.items.map((i) => i.id)
);

export const PANEL_TO_BACKEND_KEY: Record<PanelId, string> = {
  scenario: "scenario",
  python_lab: "python_lab",
  editor: "editor",
  smart_studio: "smart_studio",
  iqe: "image_quality_enhancer",
  morph: "morph",
  resizer: "resizer",
  renamer: "renamer",
  analyzer: "analyzer",
  ai_classification: "ai_classification",
  hash: "hash",
  calculator: "calculator",
  models: "models",
  profile: "profile",
  settings: "settings",
  about: "about",
};

export const BACKEND_KEY_TO_PANEL: Record<string, PanelId> = {
  analyzer: "analyzer",
  ai_classification: "ai_classification",
  smart_studio: "smart_studio",
  image_quality_enhancer: "iqe",
  iqe: "iqe",
  editor: "editor",
  morph: "morph",
  resizer: "resizer",
  renamer: "renamer",
  hash: "hash",
  calculator: "calculator",
  scenario: "scenario",
  python_lab: "python_lab",
  profile: "profile",
  about: "about",
};

export const PANEL_ACTIVITY_ICON = HarmonicPulseIcon;
