import {
  Activity,
  Calculator,
  Code2,
  Cpu,
  FileSignature,
  FolderKanban,
  GitBranch,
  Hash,
  Info,
  Layers,
  Maximize2,
  ScanSearch,
  Settings,
  SlidersHorizontal,
  Sparkles,
  UserCircle2,
  Wand2,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { PanelId } from "../../api/types";

export interface NavItemDef {
  id: PanelId;
  icon: LucideIcon;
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
      { id: "scenario", icon: GitBranch },
      { id: "python_lab", icon: Code2 },
    ],
  },
  {
    id: "stimulusLab",
    items: [
      { id: "editor", icon: SlidersHorizontal },
      { id: "smart_studio", icon: Wand2, aiPanelKey: "smart_studio" },
      { id: "iqe", icon: Sparkles, aiPanelKey: "image_quality_enhancer" },
      { id: "morph", icon: Layers },
      { id: "resizer", icon: Maximize2 },
      { id: "renamer", icon: FileSignature },
    ],
  },
  {
    id: "analysisAi",
    items: [
      { id: "analyzer", icon: ScanSearch, aiPanelKey: "analyzer" },
      { id: "ai_classification", icon: FolderKanban, aiPanelKey: "ai_classification" },
      { id: "hash", icon: Hash },
      { id: "calculator", icon: Calculator },
    ],
  },
  {
    id: "system",
    items: [
      { id: "models", icon: Cpu },
      { id: "profile", icon: UserCircle2 },
      { id: "settings", icon: Settings },
      { id: "about", icon: Info },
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

export const PANEL_ACTIVITY_ICON = Activity;
