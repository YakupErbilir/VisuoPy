import type {
  AiClassificationJobRequest,
  AnalyzerJobRequest,
  AppPreferences,
  AppSettings,
  CalculationResult,
  DisplayInfoResponse,
  EditorJobRequest,
  EditorPreviewResponse,
  ExcelInspectResponse,
  FeatureReadiness,
  FsBrowseResponse,
  FsInspectResponse,
  HashJobRequest,
  HealthResponse,
  IqeJobRequest,
  IqePreviewResponse,
  JobLaunchResponse,
  JobRecord,
  LogEntry,
  ModelsResponse,
  MorphJobRequest,
  MorphLandmarksResponse,
  MorphPreviewResponse,
  NotebooksResponse,
  PanelModelsResponse,
  PresetsResponse,
  ProfilesResponse,
  PythonLabRunRequest,
  PythonLabStatusResponse,
  PythonTemplateItem,
  RenamerJobRequest,
  ResizerJobRequest,
  SavedPythonScript,
  SavedScenario,
  ScenarioRunRequest,
  ScenarioStepInput,
  ScenarioValidationResponse,
  SmartStudioJobRequest,
  SmartStudioPreviewResponse,
  SystemAboutResponse,
} from "./types";

const DEFAULT_API_BASE = "http://127.0.0.1:8765";

function resolveApiBase(): string {
  const envBase = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/+$/, "");
  if (envBase) return envBase;
  if (typeof window !== "undefined") {
    const { protocol, port, origin } = window.location;
    if ((protocol === "http:" || protocol === "https:") && port !== "1420" && port !== "5173") {
      return origin;
    }
  }
  return DEFAULT_API_BASE;
}

export const API_BASE: string = resolveApiBase();

function wsBaseFromHttp(httpBase: string): string {
  return httpBase.replace(/^http/i, "ws");
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body?.detail) {
        detail = body.detail;
      }
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => requestJson<HealthResponse>("/api/health"),

  listModels: () => requestJson<ModelsResponse>("/api/models"),

  panelModels: (panelKey: string) =>
    requestJson<PanelModelsResponse>(`/api/models/panel/${encodeURIComponent(panelKey)}`),

  featureReadiness: (featureId: string) =>
    requestJson<FeatureReadiness>(
      `/api/models/readiness?feature_id=${encodeURIComponent(featureId)}`
    ),

  downloadModels: (keys: string[]) =>
    requestJson<{ job_id: string; keys: string[]; status: string }>("/api/models/download", {
      method: "POST",
      body: JSON.stringify({ keys }),
    }),

  deleteModelCache: (key: string) =>
    requestJson<{
      key: string;
      model_id: string;
      deleted_files: number;
      deleted_dirs: number;
      shared_with: string[];
    }>(`/api/models/${encodeURIComponent(key)}/cache`, {
      method: "DELETE",
    }),

  listJobs: () => requestJson<{ jobs: JobRecord[] }>("/api/jobs"),

  getJob: (jobId: string) => requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}`),

  cancelJob: (jobId: string) =>
    requestJson<JobRecord>(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
    }),

  validateScenario: (payload: {
    steps: ScenarioStepInput[];
    in_dir?: string;
    out_dir?: string;
  }) =>
    requestJson<ScenarioValidationResponse>("/api/scenario/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcPpd: (payload: {
    screen_width_px: number;
    screen_width_cm: number;
    distance_cm: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/ppd", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcFrameInfo: (payload: {
    refresh_rate_hz: number;
    desired_duration_ms?: number | null;
  }) =>
    requestJson<CalculationResult>("/api/calculator/frame-info", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcLag: (payload: {
    vsync: boolean;
    dual_monitor: boolean;
    dwm_enabled: boolean;
    usb_polling_hz: number;
    refresh_rate_hz?: number | null;
  }) =>
    requestJson<CalculationResult>("/api/calculator/lag", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getSettings: () => requestJson<AppSettings>("/api/settings"),

  updateSettings: (payload: {
    ui?: Record<string, unknown>;
    last_folder?: string;
    window?: Record<string, unknown>;
    max_recent_files?: number;
    preferences?: Partial<AppPreferences>;
  }) =>
    requestJson<AppSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  exportSettingsJson: () =>
    requestJson<{ exported_at: string; config: Record<string, unknown> }>(
      "/api/settings/export-json"
    ),

  importSettingsJson: (config: Record<string, unknown>) =>
    requestJson<AppSettings>("/api/settings/import-json", {
      method: "POST",
      body: JSON.stringify({ config }),
    }),

  downloadBackupZip: async (): Promise<Blob> => {
    const res = await fetch(`${API_BASE}/api/settings/backup-zip`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}: backup download failed`);
    }
    return await res.blob();
  },

  restoreBackupZip: (zipBase64: string) =>
    requestJson<{ ok: boolean; settings: AppSettings }>("/api/settings/restore-zip", {
      method: "POST",
      body: JSON.stringify({ zip_base64: zipBase64 }),
    }),

  clearTempCache: () =>
    requestJson<{ ok: boolean; deleted: number }>("/api/settings/clear-temp-cache", {
      method: "POST",
    }),

  getPresets: (toolKey: string) =>
    requestJson<PresetsResponse>(`/api/presets/${encodeURIComponent(toolKey)}`),

  savePreset: (toolKey: string, name: string, params: Record<string, unknown>) =>
    requestJson<{ ok: boolean; tool_key: string; name: string; presets: Record<string, Record<string, unknown>> }>(
      `/api/presets/${encodeURIComponent(toolKey)}`,
      {
        method: "POST",
        body: JSON.stringify({ name, params }),
      }
    ),

  inspectFolder: (path: string) =>
    requestJson<FsInspectResponse>(`/api/fs/inspect?path=${encodeURIComponent(path)}`),

  browseFolder: (path = "") =>
    requestJson<FsBrowseResponse>(`/api/fs/browse?path=${encodeURIComponent(path)}`),

  inspectExcel: (path: string) =>
    requestJson<ExcelInspectResponse>(`/api/excel/inspect?path=${encodeURIComponent(path)}`),

  hashAction: (payload: {
    action: "move" | "delete";
    file_paths: string[];
    destination_dir?: string;
  }) =>
    requestJson<{ ok: boolean; action: string; acted: number; errors: string[] }>(
      "/api/hash/action",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  undoRenamer: (pairs: { old_path: string; new_path: string }[]) =>
    requestJson<{ ok: boolean; restored: number; errors: string[] }>(
      "/api/renamer/undo",
      { method: "POST", body: JSON.stringify({ pairs }) }
    ),

  createRenamerTemplate: (payload: { input_dir: string; output_path?: string }) =>
    requestJson<{ ok: boolean; path: string; rows: number }>(
      "/api/renamer/excel-template",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  calcVisualAngle: (payload: {
    size_cm: number;
    distance_cm: number;
    use_57cm_rule?: boolean;
  }) =>
    requestJson<CalculationResult>("/api/calculator/visual-angle", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcEccentricity: (payload: {
    stimulus_x_px: number;
    stimulus_y_px: number;
    fovea_x_px: number;
    fovea_y_px: number;
    ppd: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/eccentricity", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcFrameDrops: (payload: {
    frame_timestamps_ms: number[];
    refresh_rate_hz: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/frame-drops", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  openFolder: (path: string) =>
    requestJson<{ ok: boolean; opened: string }>("/api/fs/open-folder", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),

  listLogs: (level = "", limit = 200) =>
    requestJson<{ logs: LogEntry[]; total: number }>(
      `/api/logs?level=${encodeURIComponent(level)}&limit=${encodeURIComponent(String(limit))}`
    ),

  clearLogs: () =>
    requestJson<{ ok: boolean; cleared: number }>("/api/logs", {
      method: "DELETE",
    }),

  runResizer: (payload: ResizerJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/resizer", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runRenamer: (payload: RenamerJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/renamer", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runEditor: (payload: EditorJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/editor", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAnalyzer: (payload: AnalyzerJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/analyzer", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runHash: (payload: HashJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/hash", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runScenario: (payload: ScenarioRunRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/scenario", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runSmartStudio: (payload: SmartStudioJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/smart-studio", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runIqe: (payload: IqeJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/iqe", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAiClassification: (payload: AiClassificationJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/ai-classification", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runMorph: (payload: MorphJobRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/morph", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  morphLandmarks: (payload: {
    source_a: string;
    source_b: string;
    engine?: string;
    fit_mode?: string;
    target_width?: number;
    target_height?: number;
    max_edge?: number;
  }) =>
    requestJson<MorphLandmarksResponse>("/api/morph/landmarks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  previewMorph: (payload: {
    source_a: string;
    source_b: string;
    alpha: number;
    apply_easing?: boolean;
    easing?: string;
    engine?: string;
    align?: boolean;
    fit_mode?: string;
    use_poisson?: boolean;
    max_edge?: number;
    manual_points_a?: number[][];
    manual_points_b?: number[][];
    manual_points_space?: number[];
  }) =>
    requestJson<MorphPreviewResponse>("/api/preview/morph", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  previewEditor: (payload: Record<string, unknown>) =>
    requestJson<EditorPreviewResponse>("/api/preview/editor", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  saveEditorSingle: (payload: Record<string, unknown>) =>
    requestJson<{ ok: boolean; output_path: string; output_dir: string }>(
      "/api/editor/save-single",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  previewIqe: (payload: Record<string, unknown>) =>
    requestJson<IqePreviewResponse>("/api/preview/iqe", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  previewSmartStudio: (payload: Record<string, unknown>) =>
    requestJson<SmartStudioPreviewResponse>("/api/preview/smart-studio", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deletePreset: (toolKey: string, name: string) =>
    requestJson<{ ok: boolean; tool_key: string; name: string; presets: Record<string, Record<string, unknown>> }>(
      `/api/presets/${encodeURIComponent(toolKey)}/${encodeURIComponent(name)}`,
      { method: "DELETE" }
    ),

  listScenarios: () => requestJson<{ scenarios: SavedScenario[] }>("/api/scenarios"),

  saveScenario: (payload: { name: string; steps: ScenarioStepInput[]; in_dir: string; out_dir: string }) =>
    requestJson<{ ok: boolean; scenarios: SavedScenario[] }>("/api/scenarios", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteScenario: (name: string) =>
    requestJson<{ ok: boolean; scenarios: SavedScenario[] }>(
      `/api/scenarios/${encodeURIComponent(name)}`,
      { method: "DELETE" }
    ),

  detectDisplay: () => requestJson<DisplayInfoResponse>("/api/calculator/display"),

  calcContrast: (payload: {
    lum_max: number;
    lum_min: number;
    contrast_type: "michelson" | "weber";
    lum_background?: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/contrast", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcAmbient: (payload: {
    ambient_lux: number;
    screen_max_nits: number;
    desired_contrast: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/ambient", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcGammaLut: (payload: {
    levels: number;
    display_gamma: number;
    bit_depth: number;
  }) =>
    requestJson<CalculationResult>("/api/calculator/gamma-lut", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Profiles, Notebooks, Presets Portability, Sharing & About
  listProfiles: () => requestJson<ProfilesResponse>("/api/profiles"),

  createProfile: (payload: {
    display_name: string;
    key?: string;
    description?: string;
    color?: string;
    contact_email?: string;
    contact_phone?: string;
    password?: string;
  }) =>
    requestJson<{ ok: boolean; key: string } & ProfilesResponse>("/api/profiles", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateProfile: (
    key: string,
    payload: {
      display_name?: string;
      description?: string;
      color?: string;
      contact_email?: string;
      contact_phone?: string;
    }
  ) =>
    requestJson<{ ok: boolean } & ProfilesResponse>(
      `/api/profiles/${encodeURIComponent(key)}`,
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  deleteProfile: (key: string) =>
    requestJson<{ ok: boolean } & ProfilesResponse>(
      `/api/profiles/${encodeURIComponent(key)}`,
      { method: "DELETE" }
    ),

  switchProfile: (key: string, password = "") =>
    requestJson<{ ok: boolean } & ProfilesResponse>("/api/profiles/switch", {
      method: "POST",
      body: JSON.stringify({ key, password }),
    }),

  updateProfilePassword: (
    key: string,
    payload: {
      action: "set" | "clear";
      current_password?: string;
      new_password?: string;
    }
  ) =>
    requestJson<{ ok: boolean } & ProfilesResponse>(
      `/api/profiles/${encodeURIComponent(key)}/password`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  updateProfileDefaults: (
    key: string,
    payload: { default_input_folder: string; default_output_folder: string }
  ) =>
    requestJson<{ ok: boolean } & ProfilesResponse>(
      `/api/profiles/${encodeURIComponent(key)}/defaults`,
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  exportProfile: (key: string) =>
    requestJson<{ key: string; profile: Record<string, unknown> }>(
      `/api/profiles/${encodeURIComponent(key)}/export`
    ),

  importProfile: (profileData: Record<string, unknown>) =>
    requestJson<{ ok: boolean; key: string } & ProfilesResponse>("/api/profiles/import", {
      method: "POST",
      body: JSON.stringify({ profile_data: profileData }),
    }),

  listNotebooks: () => requestJson<NotebooksResponse>("/api/profiles/notebooks"),

  createNotebook: (name: string) =>
    requestJson<{ ok: boolean; notebooks: NotebooksResponse["notebooks"] }>(
      "/api/profiles/notebooks",
      { method: "POST", body: JSON.stringify({ name }) }
    ),

  deleteNotebook: (name: string) =>
    requestJson<{ ok: boolean; notebooks: NotebooksResponse["notebooks"] }>(
      `/api/profiles/notebooks/${encodeURIComponent(name)}`,
      { method: "DELETE" }
    ),

  addNote: (notebook: string, text: string) =>
    requestJson<{ ok: boolean; notebooks: NotebooksResponse["notebooks"] }>(
      `/api/profiles/notebooks/${encodeURIComponent(notebook)}/notes`,
      { method: "POST", body: JSON.stringify({ text }) }
    ),

  deleteNote: (notebook: string, index: number) =>
    requestJson<{ ok: boolean; notebooks: NotebooksResponse["notebooks"] }>(
      `/api/profiles/notebooks/${encodeURIComponent(notebook)}/notes/${index}`,
      { method: "DELETE" }
    ),

  exportAllPresets: () =>
    requestJson<{ active_user: string; presets: Record<string, Record<string, unknown>> }>(
      "/api/profiles/presets/export"
    ),

  importAllPresets: (presets: Record<string, Record<string, unknown>>) =>
    requestJson<{ ok: boolean; presets: Record<string, Record<string, unknown>> }>(
      "/api/profiles/presets/import",
      { method: "POST", body: JSON.stringify({ presets }) }
    ),

  updateScenarioSharing: (
    name: string,
    payload: {
      visibility: "private" | "shared" | "public";
      shared_with?: string[];
      scenario_id?: string;
    }
  ) =>
    requestJson<{ ok: boolean; scenarios: SavedScenario[] }>(
      `/api/scenarios/${encodeURIComponent(name)}/sharing`,
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  getSystemAbout: () => requestJson<SystemAboutResponse>("/api/system/about"),

  getPythonLabStatus: () => requestJson<PythonLabStatusResponse>("/api/python-lab/status"),

  listPythonTemplates: () =>
    requestJson<{ templates: PythonTemplateItem[] }>("/api/python-lab/templates"),

  listPythonScripts: () =>
    requestJson<{ active_user: string; scripts: SavedPythonScript[] }>(
      "/api/python-lab/scripts"
    ),

  savePythonScript: (payload: {
    id?: string;
    name: string;
    description?: string;
    category?: string;
    tags?: string[] | string;
    code: string;
  }) =>
    requestJson<{ ok: boolean; script: SavedPythonScript; scripts: SavedPythonScript[] }>(
      "/api/python-lab/scripts",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  deletePythonScript: (scriptId: string) =>
    requestJson<{ ok: boolean; scripts: SavedPythonScript[] }>(
      `/api/python-lab/scripts/${encodeURIComponent(scriptId)}`,
      { method: "DELETE" }
    ),

  runPythonLab: (payload: PythonLabRunRequest) =>
    requestJson<JobLaunchResponse>("/api/jobs/python-lab", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

const TERMINAL = new Set(["completed", "failed", "cancelled"]);

export function subscribeJobProgress(
  jobId: string,
  onUpdate: (job: JobRecord) => void,
  onDone?: (job: JobRecord | null) => void
): () => void {
  let closed = false;
  let pollTimer: number | null = null;
  let ws: WebSocket | null = null;
  let settled = false;

  const finish = (job: JobRecord | null) => {
    if (settled) return;
    settled = true;
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
    onDone?.(job);
  };

  const startPolling = () => {
    if (closed || settled || pollTimer !== null) return;
    pollTimer = window.setInterval(async () => {
      if (closed || settled) return;
      try {
        const rec = await api.getJob(jobId);
        onUpdate(rec);
        if (TERMINAL.has(rec.status)) {
          finish(rec);
        }
      } catch {
        // Keep trying briefly until unmounted
      }
    }, 350);
  };

  try {
    ws = new WebSocket(`${wsBaseFromHttp(API_BASE)}/ws/jobs/${encodeURIComponent(jobId)}`);
    ws.onmessage = (evt) => {
      if (closed) return;
      try {
        const data = JSON.parse(String(evt.data)) as JobRecord & { error?: string };
        if (data && "status" in data && data.job_id) {
          onUpdate(data);
          if (TERMINAL.has(data.status)) {
            finish(data);
          }
        }
      } catch {
        // Ignore malformed frame
      }
    };
    ws.onerror = () => {
      if (!closed && !settled) {
        startPolling();
      }
    };
    ws.onclose = () => {
      if (!closed && !settled) {
        startPolling();
      }
    };
  } catch {
    startPolling();
  }

  return () => {
    closed = true;
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
    }
    if (ws && ws.readyState < WebSocket.CLOSING) {
      ws.close();
    }
  };
}
