import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api, subscribeJobProgress } from "../api/client";
import type {
  AccentPreset,
  AmbientFxMode,
  AppPreferences,
  AppSettings,
  FileMode,
  HealthResponse,
  JobRecord,
  Lang,
  LogEntry,
  LogLevel,
  ModelItem,
  NotificationItem,
  PanelId,
  SurfaceStyle,
  ThemeMode,
  UserProfile,
} from "../api/types";
import { normalizeLang, useI18n } from "../i18n";

export const DEFAULT_KEYBINDINGS: Record<string, string> = {
  command_palette: "Ctrl+K",
  log_drawer: "Ctrl+L",
  toggle_sidebar: "[",
  panel_guide: "F1",
  toggle_file_mode: "Ctrl+M",
};

export const DEFAULT_PREFERENCES: AppPreferences = {
  startup_panel: "analyzer",
  autosave: true,
  density: "normal",
  animations: true,
  motion_profile: "normal",
  accent_preset: "iris",
  surface_style: "glass",
  corner_radius: "balanced",
  icon_style: "chromatic",
  glow_intensity: "subtle",
  ambient_fx: "both",
  toast_enabled: true,
  toast_duration_ms: 4500,
  table_row_cap: 5000,
  log_level: "info",
  log_to_file: false,
  log_keep_days: 7,
  stop_on_error: true,
  overwrite_files: false,
  default_input_folder: "",
  default_output_folder: "",
  keybindings: { ...DEFAULT_KEYBINDINGS },
};

function readInitialPreferences(): AppPreferences {
  let accent: AccentPreset = DEFAULT_PREFERENCES.accent_preset;
  let surface: SurfaceStyle = DEFAULT_PREFERENCES.surface_style;
  let ambientFx: AmbientFxMode = DEFAULT_PREFERENCES.ambient_fx ?? "both";
  try {
    const a = window.localStorage.getItem("visuopy.accent");
    if (
      a === "cobalt" ||
      a === "amber" ||
      a === "emerald" ||
      a === "crimson" ||
      a === "iris" ||
      a === "graphite"
    ) {
      accent = a;
    }
    const s = window.localStorage.getItem("visuopy.surface");
    if (s === "flat" || s === "glass" || s === "liquid") {
      surface = s;
    }
    const fx = window.localStorage.getItem("visuopy.ambientFx");
    if (fx === "off" || fx === "waves" || fx === "synaptic" || fx === "both") {
      ambientFx = fx;
    }
  } catch {
    // ignore
  }
  return {
    ...DEFAULT_PREFERENCES,
    accent_preset: accent,
    surface_style: surface,
    ambient_fx: ambientFx,
    keybindings: { ...DEFAULT_KEYBINDINGS },
  };
}

const VALID_PANELS = new Set<PanelId>([
  "scenario",
  "python_lab",
  "editor",
  "smart_studio",
  "iqe",
  "morph",
  "resizer",
  "renamer",
  "analyzer",
  "ai_classification",
  "hash",
  "calculator",
  "models",
  "profile",
  "settings",
  "about",
]);

interface WorkbenchContextValue {
  activePanel: PanelId;
  setActivePanel: (panel: PanelId) => void;
  openModelInManager: (modelKey: string) => void;
  selectedModelKey: string | null;
  setSelectedModelKey: (key: string | null) => void;

  health: HealthResponse | null;
  sidecarOnline: boolean;
  booting: boolean;
  splashDismissed: boolean;
  dismissSplash: () => void;
  retryConnection: () => Promise<void>;

  fileMode: FileMode;
  setFileMode: (mode: FileMode) => void;

  logs: LogEntry[];
  logDrawerOpen: boolean;
  setLogDrawerOpen: (open: boolean) => void;
  refreshLogs: () => Promise<void>;
  clearLogs: () => Promise<void>;

  toasts: NotificationItem[];
  notifications: NotificationItem[];
  unreadCount: number;
  pushNotification: (input: {
    level: LogLevel;
    title: string;
    message: string;
    outputDir?: string;
  }) => void;
  dismissToast: (id: string) => void;
  markAllNotificationsRead: () => void;
  clearNotifications: () => void;
  openInExplorer: (path: string) => Promise<void>;

  models: ModelItem[];
  modelsByKey: Record<string, ModelItem>;
  installedCount: number;
  totalCount: number;
  cacheRoot: string;
  modelsLoading: boolean;
  refreshModels: () => Promise<void>;

  jobs: JobRecord[];
  activeDownloadsByKey: Record<string, JobRecord>;
  trackJob: (jobId: string, kind: string, message?: string) => void;
  startModelDownload: (keys: string[]) => Promise<string | null>;
  cancelJob: (jobId: string) => Promise<void>;
  deleteModelCache: (key: string) => Promise<{
    deleted_files: number;
    deleted_dirs: number;
    shared_with: string[];
  }>;

  theme: ThemeMode;
  setTheme: (theme: ThemeMode) => void;
  highContrast: boolean;
  setHighContrast: (enabled: boolean) => void;
  fontScale: number;
  setFontScale: (scale: number) => void;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  changeLanguage: (lang: Lang) => void;
  settings: AppSettings | null;
  preferences: AppPreferences;
  updatePreferences: (patch: Partial<AppPreferences>) => Promise<void>;
  reloadSettings: () => Promise<void>;

  profiles: UserProfile[];
  activeProfileKey: string;
  activeProfile: UserProfile | null;
  profileRevision: number;
  refreshProfiles: () => Promise<void>;
  switchProfile: (
    key: string,
    password?: string
  ) => Promise<{ ok: boolean; error?: string; requiresPassword?: boolean }>;

  helpOpen: boolean;
  setHelpOpen: (open: boolean) => void;
  commandPaletteOpen: boolean;
  setCommandPaletteOpen: (open: boolean) => void;
  apiError: string | null;
  clearApiError: () => void;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

const TERMINAL_JOB_STATUSES = new Set(["completed", "failed", "cancelled"]);

export const WorkbenchProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { setLang, dict } = useI18n();

  const [activePanel, setActivePanel] = useState<PanelId>("analyzer");
  const [selectedModelKey, setSelectedModelKey] = useState<string | null>("siglip");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sidecarOnline, setSidecarOnline] = useState<boolean>(false);
  const [booting, setBooting] = useState<boolean>(true);
  const [splashDismissed, setSplashDismissed] = useState<boolean>(false);

  const [fileMode, setFileModeState] = useState<FileMode>(() => {
    try {
      const stored = window.localStorage.getItem("visuopy.fileMode");
      if (stored === "single" || stored === "batch") return stored;
    } catch {
      // ignore
    }
    return "batch";
  });

  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [logDrawerOpen, setLogDrawerOpen] = useState<boolean>(false);
  const [toasts, setToasts] = useState<NotificationItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const [models, setModels] = useState<ModelItem[]>([]);
  const [cacheRoot, setCacheRoot] = useState<string>("");
  const [modelsLoading, setModelsLoading] = useState<boolean>(true);

  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [preferences, setPreferences] = useState<AppPreferences>(readInitialPreferences);
  const startupAppliedRef = useRef<boolean>(false);
  const preferencesRef = useRef<AppPreferences>(preferences);
  useEffect(() => {
    preferencesRef.current = preferences;
  }, [preferences]);
  const [profiles, setProfiles] = useState<UserProfile[]>([]);
  const [activeProfileKey, setActiveProfileKey] = useState<string>("Varsayilan");
  const [profileRevision, setProfileRevision] = useState<number>(0);

  const [theme, setThemeState] = useState<ThemeMode>(() => {
    try {
      const stored = window.localStorage.getItem("visuopy.theme");
      if (stored === "darkroom" || stored === "daylight") return stored;
    } catch {
      // ignore
    }
    return "darkroom";
  });
  const [highContrast, setHighContrastState] = useState<boolean>(false);
  const [fontScale, setFontScaleState] = useState<number>(1.0);
  const [sidebarCollapsed, setSidebarCollapsedState] = useState<boolean>(false);

  const [helpOpen, setHelpOpen] = useState<boolean>(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState<boolean>(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const unsubsRef = useRef<Map<string, () => void>>(new Map());
  const toastTimersRef = useRef<Map<string, number>>(new Map());
  const dictRef = useRef(dict);
  useEffect(() => {
    dictRef.current = dict;
  }, [dict]);

  const dismissToast = useCallback((id: string) => {
    const timer = toastTimersRef.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      toastTimersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushNotification = useCallback(
    (input: { level: LogLevel; title: string; message: string; outputDir?: string }) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const item: NotificationItem = {
        id,
        timestamp: new Date().toISOString(),
        level: input.level,
        title: input.title,
        message: input.message,
        outputDir: input.outputDir,
        read: false,
      };
      setNotifications((prev) => [item, ...prev].slice(0, 50));
      const prefs = preferencesRef.current;
      if (prefs.toast_enabled !== false) {
        const dur = Math.max(2000, Math.min(10000, prefs.toast_duration_ms || 4500));
        setToasts((prev) => [item, ...prev].slice(0, 4));
        const timer = window.setTimeout(() => {
          toastTimersRef.current.delete(id);
          setToasts((prev) => prev.filter((t) => t.id !== id));
        }, dur);
        toastTimersRef.current.set(id, timer);
      }
    },
    []
  );

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => (n.read ? n : { ...n, read: true })));
  }, []);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
  }, []);

  const refreshLogs = useCallback(async () => {
    try {
      const res = await api.listLogs("", 200);
      setLogs(res.logs);
    } catch {
      // Ignore transient offline errors
    }
  }, []);

  const clearLogs = useCallback(async () => {
    try {
      await api.clearLogs();
      setLogs([]);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const refreshProfiles = useCallback(async () => {
    try {
      const res = await api.listProfiles();
      setProfiles(res.profiles);
      setActiveProfileKey(res.active_user);
    } catch {
      // Ignore transient offline errors
    }
  }, []);

  const switchProfile = useCallback(
    async (
      key: string,
      password = ""
    ): Promise<{ ok: boolean; error?: string; requiresPassword?: boolean }> => {
      try {
        const res = await api.switchProfile(key, password);
        setProfiles(res.profiles);
        setActiveProfileKey(res.active_user);
        setProfileRevision((v) => v + 1);
        const s = await api.getSettings().catch(() => null);
        if (s) setSettings(s);
        return { ok: true };
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        const requiresPassword = msg.toLowerCase().includes("password");
        return { ok: false, error: msg, requiresPassword };
      }
    },
    []
  );

  const openInExplorer = useCallback(
    async (path: string) => {
      try {
        await api.openFolder(path);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        pushNotification({
          level: "error",
          title: dictRef.current.desktop.openOutputFolder,
          message: msg,
        });
      }
    },
    [pushNotification]
  );

  // Apply theme, contrast, and font scale to root element
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem("visuopy.theme", theme);
    } catch {
      // ignore
    }
  }, [theme]);

  useEffect(() => {
    if (highContrast) {
      document.documentElement.setAttribute("data-contrast", "high");
    } else {
      document.documentElement.removeAttribute("data-contrast");
    }
  }, [highContrast]);

  useEffect(() => {
    document.documentElement.style.fontSize = `${Math.round(13 * fontScale * 10) / 10}px`;
  }, [fontScale]);

  useEffect(() => {
    document.documentElement.setAttribute("data-density", preferences.density || "normal");
  }, [preferences.density]);

  useEffect(() => {
    const motionAttr = !preferences.animations ? "off" : preferences.motion_profile || "normal";
    document.documentElement.setAttribute("data-motion", motionAttr);
  }, [preferences.animations, preferences.motion_profile]);

  useEffect(() => {
    const accent = preferences.accent_preset || "iris";
    document.documentElement.setAttribute("data-accent", accent);
    try {
      window.localStorage.setItem("visuopy.accent", accent);
    } catch {
      // ignore
    }
  }, [preferences.accent_preset]);

  useEffect(() => {
    const surface = preferences.surface_style || "glass";
    document.documentElement.setAttribute("data-surface", surface);
    try {
      window.localStorage.setItem("visuopy.surface", surface);
    } catch {
      // ignore
    }
  }, [preferences.surface_style]);

  useEffect(() => {
    document.documentElement.setAttribute("data-radius", preferences.corner_radius || "balanced");
  }, [preferences.corner_radius]);

  useEffect(() => {
    document.documentElement.setAttribute("data-icons", preferences.icon_style || "chromatic");
  }, [preferences.icon_style]);

  useEffect(() => {
    document.documentElement.setAttribute("data-glow", preferences.glow_intensity || "subtle");
  }, [preferences.glow_intensity]);

  useEffect(() => {
    const fx = preferences.ambient_fx || "both";
    document.documentElement.setAttribute("data-ambient-fx", fx);
    try {
      window.localStorage.setItem("visuopy.ambientFx", fx);
    } catch {
      // ignore
    }
  }, [preferences.ambient_fx]);

  const upsertJob = useCallback((rec: JobRecord) => {
    setJobs((prev) => {
      const idx = prev.findIndex((j) => j.job_id === rec.job_id);
      if (idx === -1) return [rec, ...prev];
      const next = [...prev];
      next[idx] = rec;
      return next;
    });
  }, []);

  const refreshModels = useCallback(async () => {
    setModelsLoading(true);
    try {
      const res = await api.listModels();
      setModels(res.models);
      setCacheRoot(res.cache_root);
      setSidecarOnline(true);
      setApiError(null);
      setSelectedModelKey((curr) =>
        curr && res.models.some((m) => m.key === curr)
          ? curr
          : res.models[0]?.key ?? null
      );
    } catch (err) {
      setSidecarOnline(false);
      setApiError(err instanceof Error ? err.message : String(err));
    } finally {
      setModelsLoading(false);
    }
  }, []);

  const watchJob = useCallback(
    (jobId: string) => {
      if (unsubsRef.current.has(jobId)) return;
      const unsub = subscribeJobProgress(
        jobId,
        (rec) => {
          upsertJob(rec);
        },
        (finalRec) => {
          unsubsRef.current.delete(jobId);
          if (finalRec) {
            upsertJob(finalRec);
            if (finalRec.kind === "model_download") {
              void refreshModels();
            } else {
              void refreshProfiles();
            }
            void refreshLogs();
            const d = dictRef.current;
            const outDir =
              typeof finalRec.result?.output_dir === "string" && finalRec.result.output_dir.trim()
                ? finalRec.result.output_dir
                : undefined;
            if (finalRec.status === "completed") {
              pushNotification({
                level: "success",
                title: d.desktop.jobCompletedToast,
                message: finalRec.message || finalRec.kind,
                outputDir: outDir,
              });
            } else if (finalRec.status === "failed") {
              pushNotification({
                level: "error",
                title: d.desktop.jobFailedToast,
                message: finalRec.error || finalRec.message || finalRec.kind,
              });
            } else if (finalRec.status === "cancelled") {
              pushNotification({
                level: "warn",
                title: d.desktop.jobCancelledToast,
                message: finalRec.message || finalRec.kind,
              });
            }
          }
        }
      );
      unsubsRef.current.set(jobId, unsub);
    },
    [upsertJob, refreshModels, refreshProfiles, refreshLogs, pushNotification]
  );

  const bootstrap = useCallback(async () => {
    try {
      const [h, m, s, j, l, p] = await Promise.all([
        api.health(),
        api.listModels(),
        api.getSettings(),
        api.listJobs(),
        api.listLogs("", 200).catch(() => ({ logs: [], total: 0 })),
        api.listProfiles().catch(() => ({ active_user: "Varsayilan", profiles: [] })),
      ]);
      setHealth(h);
      setSidecarOnline(true);
      setModels(m.models);
      setCacheRoot(m.cache_root);
      setModelsLoading(false);
      setSettings(s);
      if (s.preferences) {
        setPreferences({
          ...DEFAULT_PREFERENCES,
          ...s.preferences,
          keybindings: { ...DEFAULT_KEYBINDINGS, ...(s.preferences.keybindings ?? {}) },
        });
        if (
          !startupAppliedRef.current &&
          s.preferences.startup_panel &&
          VALID_PANELS.has(s.preferences.startup_panel)
        ) {
          startupAppliedRef.current = true;
          setActivePanel(s.preferences.startup_panel);
        }
      }
      setJobs(j.jobs);
      setLogs(l.logs);
      if (p.profiles.length > 0) {
        setProfiles(p.profiles);
        setActiveProfileKey(p.active_user);
      } else if (s.active_user) {
        setActiveProfileKey(s.active_user);
      }
      setApiError(null);

      // Sync persisted UI preferences
      if (s.ui?.language) {
        setLang(normalizeLang(s.ui.language));
      }
      if (s.ui?.file_mode === "single" || s.ui?.file_mode === "batch") {
        setFileModeState(s.ui.file_mode);
      }
      if (s.ui?.theme === "daylight" || s.ui?.theme === "light") {
        setThemeState("daylight");
      } else if (s.ui?.theme === "darkroom" || s.ui?.theme === "dark") {
        setThemeState("darkroom");
      }
      if (typeof s.ui?.high_contrast === "boolean") {
        setHighContrastState(s.ui.high_contrast);
      }
      if (typeof s.ui?.font_scale === "number" && s.ui.font_scale > 0.7 && s.ui.font_scale < 1.5) {
        setFontScaleState(s.ui.font_scale);
      }
      if (typeof s.ui?.sidebar_collapsed === "boolean") {
        setSidebarCollapsedState(s.ui.sidebar_collapsed);
      } else if (typeof s.window?.sidebar_collapsed === "boolean") {
        setSidebarCollapsedState(s.window.sidebar_collapsed);
      }

      // Resume WS watching for any active jobs
      for (const job of j.jobs) {
        if (!TERMINAL_JOB_STATUSES.has(job.status)) {
          watchJob(job.job_id);
        }
      }
    } catch (err) {
      setSidecarOnline(false);
      setModelsLoading(false);
      setApiError(err instanceof Error ? err.message : String(err));
    } finally {
      setBooting(false);
    }
  }, [setLang, watchJob]);

  useEffect(() => {
    void bootstrap();
    const unsubs = unsubsRef.current;
    const timers = toastTimersRef.current;
    return () => {
      for (const fn of unsubs.values()) {
        fn();
      }
      unsubs.clear();
      for (const id of timers.values()) {
        window.clearTimeout(id);
      }
      timers.clear();
    };
  }, [bootstrap]);

  const persistUiPatch = useCallback(async (patch: Record<string, unknown>) => {
    try {
      const updated = await api.updateSettings({ ui: patch });
      setSettings(updated);
    } catch {
      // Allow UI to remain responsive offline
    }
  }, []);

  const updatePreferences = useCallback(async (patch: Partial<AppPreferences>) => {
    setPreferences((prev) => ({
      ...prev,
      ...patch,
      keybindings: patch.keybindings
        ? { ...prev.keybindings, ...patch.keybindings }
        : prev.keybindings,
    }));
    try {
      const updated = await api.updateSettings({ preferences: patch });
      setSettings(updated);
      if (updated.preferences) {
        setPreferences({
          ...DEFAULT_PREFERENCES,
          ...updated.preferences,
          keybindings: { ...DEFAULT_KEYBINDINGS, ...(updated.preferences.keybindings ?? {}) },
        });
      }
    } catch (err) {
      setApiError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const reloadSettings = useCallback(async () => {
    try {
      const s = await api.getSettings();
      setSettings(s);
      if (s.preferences) {
        setPreferences({
          ...DEFAULT_PREFERENCES,
          ...s.preferences,
          keybindings: { ...DEFAULT_KEYBINDINGS, ...(s.preferences.keybindings ?? {}) },
        });
      }
    } catch (err) {
      setApiError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const setTheme = useCallback(
    (next: ThemeMode) => {
      setThemeState(next);
      void persistUiPatch({ theme: next });
    },
    [persistUiPatch]
  );

  const setHighContrast = useCallback(
    (enabled: boolean) => {
      setHighContrastState(enabled);
      void persistUiPatch({ high_contrast: enabled });
    },
    [persistUiPatch]
  );

  const setFontScale = useCallback(
    (scale: number) => {
      setFontScaleState(scale);
      void persistUiPatch({ font_scale: scale });
    },
    [persistUiPatch]
  );

  const setSidebarCollapsed = useCallback(
    (collapsed: boolean) => {
      setSidebarCollapsedState(collapsed);
      void persistUiPatch({ sidebar_collapsed: collapsed });
    },
    [persistUiPatch]
  );

  const changeLanguage = useCallback(
    (next: Lang) => {
      setLang(next);
      void persistUiPatch({ language: next });
    },
    [setLang, persistUiPatch]
  );

  const setFileMode = useCallback(
    (next: FileMode) => {
      setFileModeState(next);
      try {
        window.localStorage.setItem("visuopy.fileMode", next);
      } catch {
        // ignore
      }
      void persistUiPatch({ file_mode: next });
    },
    [persistUiPatch]
  );

  const dismissSplash = useCallback(() => {
    setSplashDismissed(true);
  }, []);

  const activeProfile = useMemo(
    () => profiles.find((p) => p.key === activeProfileKey) ?? null,
    [profiles, activeProfileKey]
  );

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.read).length,
    [notifications]
  );

  const trackJob = useCallback(
    (jobId: string, kind: string, message = "") => {
      const optimistic: JobRecord = {
        job_id: jobId,
        kind,
        status: "queued",
        progress: 0,
        message: message || kind,
        payload: {},
        result: null,
        error: null,
        cancel_requested: false,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      upsertJob(optimistic);
      watchJob(jobId);
    },
    [upsertJob, watchJob]
  );

  const startModelDownload = useCallback(
    async (keys: string[]): Promise<string | null> => {
      try {
        const res = await api.downloadModels(keys);
        const optimistic: JobRecord = {
          job_id: res.job_id,
          kind: "model_download",
          status: "queued",
          progress: 0,
          message: `Queued ${keys.join(", ")}`,
          payload: { keys },
          result: { current_key: keys[0] },
          error: null,
          cancel_requested: false,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        upsertJob(optimistic);
        watchJob(res.job_id);
        setApiError(null);
        return res.job_id;
      } catch (err) {
        setApiError(err instanceof Error ? err.message : String(err));
        return null;
      }
    },
    [upsertJob, watchJob]
  );

  const cancelJob = useCallback(
    async (jobId: string) => {
      try {
        const rec = await api.cancelJob(jobId);
        upsertJob(rec);
      } catch (err) {
        setApiError(err instanceof Error ? err.message : String(err));
      }
    },
    [upsertJob]
  );

  const deleteModelCache = useCallback(
    async (key: string) => {
      const res = await api.deleteModelCache(key);
      await refreshModels();
      return res;
    },
    [refreshModels]
  );

  const openModelInManager = useCallback((modelKey: string) => {
    setSelectedModelKey(modelKey);
    setActivePanel("models");
  }, []);

  const modelsByKey = useMemo(() => {
    const map: Record<string, ModelItem> = {};
    for (const m of models) {
      map[m.key] = m;
    }
    return map;
  }, [models]);

  const installedCount = useMemo(
    () => models.filter((m) => m.installed).length,
    [models]
  );

  const activeDownloadsByKey = useMemo(() => {
    const map: Record<string, JobRecord> = {};
    for (const job of jobs) {
      if (job.kind !== "model_download" || TERMINAL_JOB_STATUSES.has(job.status)) {
        continue;
      }
      const payloadKeys = Array.isArray(job.payload.keys)
        ? (job.payload.keys as string[])
        : [];
      for (const k of payloadKeys) {
        if (!map[k]) {
          map[k] = job;
        }
      }
    }
    return map;
  }, [jobs]);

  const value = useMemo<WorkbenchContextValue>(
    () => ({
      activePanel,
      setActivePanel,
      openModelInManager,
      selectedModelKey,
      setSelectedModelKey,
      health,
      sidecarOnline,
      booting,
      splashDismissed,
      dismissSplash,
      retryConnection: bootstrap,
      fileMode,
      setFileMode,
      logs,
      logDrawerOpen,
      setLogDrawerOpen,
      refreshLogs,
      clearLogs,
      toasts,
      notifications,
      unreadCount,
      pushNotification,
      dismissToast,
      markAllNotificationsRead,
      clearNotifications,
      openInExplorer,
      models,
      modelsByKey,
      installedCount,
      totalCount: models.length || 16,
      cacheRoot,
      modelsLoading,
      refreshModels,
      jobs,
      activeDownloadsByKey,
      trackJob,
      startModelDownload,
      cancelJob,
      deleteModelCache,
      theme,
      setTheme,
      highContrast,
      setHighContrast,
      fontScale,
      setFontScale,
      sidebarCollapsed,
      setSidebarCollapsed,
      changeLanguage,
      settings,
      preferences,
      updatePreferences,
      reloadSettings,
      profiles,
      activeProfileKey,
      activeProfile,
      profileRevision,
      refreshProfiles,
      switchProfile,
      helpOpen,
      setHelpOpen,
      commandPaletteOpen,
      setCommandPaletteOpen,
      apiError,
      clearApiError: () => setApiError(null),
    }),
    [
      activePanel,
      openModelInManager,
      selectedModelKey,
      health,
      sidecarOnline,
      booting,
      splashDismissed,
      dismissSplash,
      bootstrap,
      fileMode,
      setFileMode,
      logs,
      logDrawerOpen,
      refreshLogs,
      clearLogs,
      toasts,
      notifications,
      unreadCount,
      pushNotification,
      dismissToast,
      markAllNotificationsRead,
      clearNotifications,
      openInExplorer,
      models,
      modelsByKey,
      installedCount,
      cacheRoot,
      modelsLoading,
      refreshModels,
      jobs,
      activeDownloadsByKey,
      trackJob,
      startModelDownload,
      cancelJob,
      deleteModelCache,
      theme,
      setTheme,
      highContrast,
      setHighContrast,
      fontScale,
      setFontScale,
      sidebarCollapsed,
      setSidebarCollapsed,
      changeLanguage,
      settings,
      preferences,
      updatePreferences,
      reloadSettings,
      profiles,
      activeProfileKey,
      activeProfile,
      profileRevision,
      refreshProfiles,
      switchProfile,
      helpOpen,
      commandPaletteOpen,
      apiError,
    ]
  );

  return (
    <WorkbenchContext.Provider value={value}>
      {children}
    </WorkbenchContext.Provider>
  );
};

export function useWorkbench(): WorkbenchContextValue {
  const ctx = useContext(WorkbenchContext);
  if (!ctx) throw new Error("useWorkbench must be used inside WorkbenchProvider");
  return ctx;
}
