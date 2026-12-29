import React, { useEffect } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { X } from "lucide-react";
import { CommandPalette } from "./components/common/CommandPalette";
import { PanelGuideDrawer } from "./components/common/PanelGuideDrawer";
import { ToastStack } from "./components/common/ToastStack";
import { DesktopSplash } from "./components/layout/DesktopSplash";
import { AmbientBackdrop } from "./components/layout/AmbientBackdrop";
import { DesktopStatusBar } from "./components/layout/DesktopStatusBar";
import { TopUtilityBar } from "./components/layout/TopUtilityBar";
import { VerticalNavRail } from "./components/layout/VerticalNavRail";
import { useWorkbench } from "./context/WorkbenchContext";
import { AboutView } from "./views/AboutView";
import { AiClassificationView } from "./views/AiClassificationView";
import { AnalyzerView } from "./views/AnalyzerView";
import { CalculatorView } from "./views/CalculatorView";
import { EditorView } from "./views/EditorView";
import { HashView } from "./views/HashView";
import { IqeView } from "./views/IqeView";
import { ModelManagerView } from "./views/ModelManagerView";
import { MorphView } from "./views/MorphView";
import { ProfileView } from "./views/ProfileView";
import { PythonLabView } from "./views/PythonLabView";
import { RenamerView } from "./views/RenamerView";
import { ResizerView } from "./views/ResizerView";
import { ScenarioWorkbenchView } from "./views/ScenarioWorkbenchView";
import { SettingsView } from "./views/SettingsView";
import { SmartStudioView } from "./views/SmartStudioView";

function matchesShortcut(e: KeyboardEvent, combo: string): boolean {
  const raw = (combo || "").trim();
  if (!raw) return false;
  const parts = raw.split("+").map((p) => p.trim().toLowerCase());
  const needCtrl = parts.includes("ctrl") || parts.includes("control") || parts.includes("cmd");
  const needAlt = parts.includes("alt");
  const needShift = parts.includes("shift");
  const mainKey = parts.filter(
    (p) => p !== "ctrl" && p !== "control" && p !== "cmd" && p !== "alt" && p !== "shift"
  )[0];
  if (!mainKey) return false;
  if ((e.ctrlKey || e.metaKey) !== needCtrl) return false;
  if (e.altKey !== needAlt) return false;
  if (e.shiftKey !== needShift && mainKey.length > 1) return false;
  return e.key.toLowerCase() === mainKey;
}

export const App: React.FC = () => {
  const {
    activePanel,
    sidebarCollapsed,
    setSidebarCollapsed,
    commandPaletteOpen,
    setCommandPaletteOpen,
    logDrawerOpen,
    setLogDrawerOpen,
    helpOpen,
    setHelpOpen,
    fileMode,
    setFileMode,
    preferences,
    apiError,
    clearApiError,
  } = useWorkbench();

  // Dynamic global keyboard shortcuts driven by Settings -> Keyboard Shortcuts
  useEffect(() => {
    const kb = preferences.keybindings ?? {};
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      const isTyping = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if ((e.target as HTMLElement | null)?.dataset?.shortcutCapture === "true") {
        return;
      }

      const cmdCombo = kb.command_palette ?? "Ctrl+K";
      const logCombo = kb.log_drawer ?? "Ctrl+L";
      const railCombo = kb.toggle_sidebar ?? "[";
      const guideCombo = kb.panel_guide ?? "F1";
      const modeCombo = kb.toggle_file_mode ?? "Ctrl+M";

      if (matchesShortcut(e, cmdCombo)) {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
        return;
      }
      if (matchesShortcut(e, logCombo)) {
        e.preventDefault();
        setLogDrawerOpen(!logDrawerOpen);
        return;
      }
      if (matchesShortcut(e, guideCombo)) {
        e.preventDefault();
        setHelpOpen(!helpOpen);
        return;
      }
      if (matchesShortcut(e, modeCombo)) {
        e.preventDefault();
        setFileMode(fileMode === "single" ? "batch" : "single");
        return;
      }
      const railHasMod = railCombo.toLowerCase().includes("ctrl") || railCombo.toLowerCase().includes("alt");
      if ((!isTyping || railHasMod) && matchesShortcut(e, railCombo)) {
        e.preventDefault();
        setSidebarCollapsed(!sidebarCollapsed);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    preferences.keybindings,
    commandPaletteOpen,
    setCommandPaletteOpen,
    logDrawerOpen,
    setLogDrawerOpen,
    helpOpen,
    setHelpOpen,
    fileMode,
    setFileMode,
    sidebarCollapsed,
    setSidebarCollapsed,
  ]);

  const renderPanel = () => {
    switch (activePanel) {
      case "scenario":
        return <ScenarioWorkbenchView />;
      case "python_lab":
        return <PythonLabView />;
      case "analyzer":
        return <AnalyzerView />;
      case "smart_studio":
        return <SmartStudioView />;
      case "ai_classification":
        return <AiClassificationView />;
      case "iqe":
        return <IqeView />;
      case "calculator":
        return <CalculatorView />;
      case "models":
        return <ModelManagerView />;
      case "profile":
        return <ProfileView />;
      case "settings":
        return <SettingsView />;
      case "about":
        return <AboutView />;
      case "editor":
        return <EditorView />;
      case "resizer":
        return <ResizerView />;
      case "renamer":
        return <RenamerView />;
      case "hash":
        return <HashView />;
      case "morph":
        return <MorphView />;
      default:
        return <AnalyzerView />;
    }
  };

  const reducedMotionSetting = !preferences.animations
    ? "always"
    : preferences.motion_profile === "reduced"
      ? "user"
      : "never";

  const motionProfile = preferences.motion_profile || "normal";
  const panelTransitionDuration =
    motionProfile === "expressive" ? 0.22 : motionProfile === "reduced" ? 0.08 : 0.14;
  const panelInitial =
    motionProfile === "expressive"
      ? { opacity: 0, y: 8, scale: 0.992 }
      : motionProfile === "reduced"
        ? { opacity: 0 }
        : { opacity: 0, y: 5 };
  const panelExit =
    motionProfile === "expressive"
      ? { opacity: 0, y: -5, scale: 0.995 }
      : motionProfile === "reduced"
        ? { opacity: 0 }
        : { opacity: 0, y: -3 };

  return (
    <MotionConfig reducedMotion={reducedMotionSetting}>
      <div
        className="app-ambient-canvas relative flex h-full w-full overflow-hidden"
        style={{
          color: "var(--text-primary)",
        }}
        onContextMenu={(e) => {
          const el = e.target as HTMLElement | null;
          if (!el || !el.closest("input, textarea, pre, code, table, .selectable")) {
            e.preventDefault();
          }
        }}
      >
        <AmbientBackdrop />

        <div className="relative z-10 flex h-full w-full min-w-0 flex-1 overflow-hidden">
          <VerticalNavRail />

          <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
            <TopUtilityBar />

            {apiError && (
              <div
                className="flex shrink-0 items-center justify-between gap-2 border-b px-4 py-1.5 text-[11.5px]"
                style={{
                  backgroundColor: "var(--danger-crimson-soft)",
                  borderColor: "var(--danger-crimson)",
                  color: "var(--danger-crimson)",
                }}
              >
                <span className="truncate">{apiError}</span>
                <button type="button" onClick={clearApiError}>
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <main className="min-h-0 flex-1 overflow-hidden">
              <AnimatePresence mode="wait" initial={false}>
                <motion.div
                  key={activePanel}
                  className="h-full w-full"
                  initial={panelInitial}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={panelExit}
                  transition={{
                    duration: panelTransitionDuration,
                    ease: [0.22, 1, 0.36, 1],
                  }}
                >
                  {renderPanel()}
                </motion.div>
              </AnimatePresence>
            </main>
            <DesktopStatusBar />
          </div>
        </div>

        <PanelGuideDrawer />
        <CommandPalette />
        <ToastStack />
        <DesktopSplash />
      </div>
    </MotionConfig>
  );
};
export default App;
