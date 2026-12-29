export type Lang = "tr" | "en";
export type ThemeMode = "darkroom" | "daylight";
export type FileMode = "single" | "batch";
export type LogLevel = "info" | "success" | "warn" | "error";
export type AccentPreset = "cobalt" | "amber" | "emerald" | "crimson" | "iris" | "graphite";
export type SurfaceStyle = "flat" | "glass" | "liquid";
export type CornerRadius = "sharp" | "balanced" | "soft";
export type IconStyle = "chromatic" | "mono";
export type GlowIntensity = "off" | "subtle" | "vivid";
export type AmbientFxMode = "off" | "waves" | "synaptic" | "both";

export interface LogEntry {
  id: number;
  timestamp: string;
  level: LogLevel;
  source: string;
  message: string;
}

export interface NotificationItem {
  id: string;
  timestamp: string;
  level: LogLevel;
  title: string;
  message: string;
  outputDir?: string;
  read: boolean;
}

export type PanelId =
  | "scenario"
  | "python_lab"
  | "editor"
  | "smart_studio"
  | "iqe"
  | "morph"
  | "resizer"
  | "renamer"
  | "analyzer"
  | "ai_classification"
  | "hash"
  | "calculator"
  | "models"
  | "profile"
  | "settings"
  | "about";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  models_total: number;
  models_installed: number;
}

export interface ModelItem {
  key: string;
  model_id: string;
  display_name: string;
  category: "analysis" | "smart_studio" | "iqe" | string;
  used_in_panels: string[];
  used_in_features: string[];
  purpose_tr: string;
  purpose_en: string;
  approx_size_mb: number;
  license: string;
  commercial_ok: boolean;
  recommended: boolean;
  shared_repo_note_tr: string;
  shared_repo_note_en: string;
  installed: boolean;
  cache_dir: string;
  size_bytes: number;
  size_human: string;
  updated_at: string;
}

export interface ModelsResponse {
  models: ModelItem[];
  total: number;
  installed: number;
  cache_root: string;
}

export interface FeatureReadiness {
  feature_id: string;
  panel_key: string;
  requires_model: boolean;
  match_mode: "none" | "all" | "any";
  ready: boolean;
  required_models: string[];
  installed_models: string[];
  missing_models: string[];
}

export interface PanelModelsResponse {
  panel_key: string;
  requires_any_model: boolean;
  models_total: number;
  models_installed: number;
  any_installed: boolean;
  all_installed: boolean;
  models: ModelItem[];
  features: FeatureReadiness[];
}

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface JobRecord {
  job_id: string;
  kind: string;
  status: JobStatus;
  progress: number;
  message: string;
  payload: Record<string, unknown>;
  result: ({
    current_key?: string;
    current_model_id?: string;
    loaded_keys?: string[];
    loaded_ids?: string[];
    errors?: string[];
    live_thumb?: string;
    live_file?: string;
    live_index?: number;
    live_total?: number;
  } & Record<string, unknown>) | null;
  error: string | null;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
}

export interface ScenarioStepInput {
  tool: string;
  params: Record<string, unknown>;
}

export interface ScenarioStepReport {
  index: number;
  tool: string;
  params: Record<string, unknown>;
  warnings: string[];
  errors: string[];
}

export interface ScenarioValidationResponse {
  ok: boolean;
  errors: string[];
  warnings: string[];
  sanitized_steps: ScenarioStepInput[];
  step_reports: ScenarioStepReport[];
}

export interface CalculationResult {
  category: "spatial" | "timing" | "lighting";
  operation: string;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
  warnings: string[];
  timestamp?: string;
}

export interface AppPreferences {
  startup_panel: PanelId;
  autosave: boolean;
  density: "compact" | "normal" | "comfortable";
  animations: boolean;
  motion_profile: "reduced" | "normal" | "expressive";
  accent_preset: AccentPreset;
  surface_style: SurfaceStyle;
  corner_radius: CornerRadius;
  icon_style: IconStyle;
  glow_intensity: GlowIntensity;
  ambient_fx?: AmbientFxMode;
  toast_enabled: boolean;
  toast_duration_ms: number;
  table_row_cap: number;
  log_level: "info" | "debug" | "error";
  log_to_file: boolean;
  log_keep_days: number;
  stop_on_error: boolean;
  overwrite_files: boolean;
  default_input_folder: string;
  default_output_folder: string;
  keybindings: Record<string, string>;
}

export interface AppSettings {
  ui: {
    theme?: string;
    language?: string;
    font_scale?: number;
    high_contrast?: boolean;
    sidebar_collapsed?: boolean;
    [key: string]: unknown;
  };
  last_folder: string;
  window: {
    width?: number;
    height?: number;
    maximized?: boolean;
    sidebar_collapsed?: boolean;
    [key: string]: unknown;
  };
  max_recent_files: number;
  active_user: string;
  hf_cache_dir: string;
  preferences?: AppPreferences;
  directories?: {
    config_dir: string;
    profiles_dir: string;
    scenarios_dir: string;
    logs_dir: string;
  };
}

export interface PresetsResponse {
  tool_key: string;
  presets: Record<string, Record<string, unknown>>;
}

export interface FsInspectResponse {
  path: string;
  exists: boolean;
  is_dir: boolean;
  is_file?: boolean;
  image_count: number;
  sample_files: string[];
}

export interface JobLaunchResponse {
  job_id: string;
  status: string;
}

export interface ResizerJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  format: string;
  quality: number;
  size_mode: "pixels" | "ratio";
  width: number;
  height: number;
  ratio: number;
  resize_method: "crop" | "stretch";
  vert_to_hor: boolean;
  hor_to_vert: boolean;
  rotate_deg: number;
}

export interface RenamerRule {
  tip: "text" | "number" | "letter" | "regex";
  val: string;
}

export interface RenamerJobRequest {
  input_dir: string;
  single_file?: string;
  mode?: "rules" | "excel";
  rules: RenamerRule[];
  separator: string;
  exts?: string[];
  excel_path?: string;
  excel_sheet_name?: string;
  excel_old_col?: string;
  excel_new_col?: string;
  dry_run: boolean;
}

export interface EditorPipelineStep {
  type: string;
  params: Record<string, unknown>;
}

export interface EditorJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  do_lum?: boolean;
  auto_lum?: boolean;
  lum_val?: number;
  do_rms?: boolean;
  auto_rms?: boolean;
  rms_val?: number;
  do_sat?: boolean;
  sat_val?: number;
  do_rgb?: boolean;
  r_val?: number;
  g_val?: number;
  b_val?: number;
  do_gamma?: boolean;
  gamma_val?: number;
  do_grayscale?: boolean;
  do_padding?: boolean;
  pad_width?: number;
  pad_height?: number;
  pad_color?: number[];
  do_sf?: boolean;
  sf_batch_mode?: number;
  sf_ppd?: number;
  sf_low_cpd?: number;
  sf_high_cpd?: number;
  sf_screen_w_px?: number;
  sf_screen_w_cm?: number;
  sf_view_dist_cm?: number;
  sf_cutoff_cpd?: number;
  sf_cutoff_high_cpd?: number;
  sf_order?: number;
  do_blur_sharpen?: boolean;
  blur_sharpen_val?: number;
  use_pipeline?: boolean;
  pipeline_steps?: EditorPipelineStep[];
  do_noise?: boolean;
  noise_type?: string;
  noise_intensity?: number;
  do_gabor?: boolean;
  gabor_theta?: number;
  gabor_freq?: number;
  do_dog?: boolean;
  dog_sigma1?: number;
  dog_sigma2?: number;
  do_csf?: boolean;
  csf_peak?: number;
  do_weber?: boolean;
  weber_i0?: number;
  do_michelson?: boolean;
  michelson_window?: number;
  do_chromatic?: boolean;
  chrom_temp?: number;
  do_simultaneous?: boolean;
  sim_radius?: number;
  do_lms?: boolean;
  lms_channel?: number;
}

export interface SpatialPreviewItem {
  label: string;
  class_name: string;
  confidence: number;
  bbox_px: [number, number, number, number];
  bbox_norm: [number, number, number, number];
  center_px: [number, number];
  center_norm: [number, number];
  width_px: number;
  height_px: number;
  width_pct: number;
  height_pct: number;
  area_px: number;
  area_pct: number;
  aspect_ratio: number;
  quadrant_3x3: string;
  eccentricity_pct: number;
}

export interface SpatialPreview {
  filename: string;
  image_w: number;
  image_h: number;
  source: string;
  overlay_data_url: string;
  items: SpatialPreviewItem[];
}

export interface DepthPreview {
  filename: string;
  overlay_data_url: string;
  mean?: number;
  fg_ratio_pct?: number;
  center_surround_diff?: number;
}

export interface SaliencyPreview {
  filename: string;
  overlay_data_url: string;
  peak_region?: string;
  entropy_bits?: number;
  center_mass_pct?: number;
}

export interface SimilarityPair {
  file_a: string;
  file_b: string;
  similarity: number;
}

export interface SimilaritySummary {
  top_pairs: SimilarityPair[];
  cluster_counts: Record<string, number>;
  matrix_csv_path: string;
  cluster_threshold: number;
}

export interface AnalyzerJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  metrics: string[];
  siglip_scene_labels?: string[];
  florence_spatial_mode?: "od" | "dense_region";
  grounding_queries?: string[];
  grounding_threshold?: number;
  save_spatial_overlays?: boolean;
  save_visual_maps?: boolean;
  dinov2_cluster_threshold?: number;
  apply_exif_orientation?: boolean;
  max_edge?: number;
  image_ppd?: number;
  detection_threshold?: number;
  export_format: "csv" | "xlsx" | "both";
}

export interface HashJobRequest {
  input_dir: string;
  single_file?: string;
  use_phash?: boolean;
  phash_threshold?: number;
}

export interface ExcelInspectResponse {
  sheets: string[];
  columns: Record<string, string[]>;
}

export interface ScenarioRunRequest {
  steps: ScenarioStepInput[];
  input_dir: string;
  output_dir: string;
}

export interface FsBrowseResponse {
  path: string;
  parent: string | null;
  drives: string[];
  dirs: { name: string; path: string }[];
  files: { name: string; path: string }[];
  image_count: number;
}

export interface SmartStudioJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  enable_bg_remove: boolean;
  bg_model_key: string;
  alpha_erode_px?: number;
  alpha_feather_px?: number;
  enable_depth_blur?: boolean;
  depth_focus_threshold?: number;
  depth_blur_strength?: number;
  depth_invert_focus?: boolean;
  enable_inpaint?: boolean;
  inpaint_mode?: string;
  inpaint_radius?: number;
  mask_data_url?: string | null;
  enable_canvas_fit: boolean;
  auto_crop?: boolean;
  alpha_threshold?: number;
  canvas_width: number;
  canvas_height: number;
  fill_ratio_pct: number;
  alignment?: string;
  bg_mode: string;
  bg_color_hex: string;
  bg_image_path?: string;
  output_format: string;
  device?: string;
}

export interface IqeJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  model_key: string;
  restormer_task?: "denoise" | "deblur";
  tile_size: number;
  overlap: number;
  preclean_strength: number;
  upscale_factor?: number;
  denoise_strength?: number;
  deblur_strength?: number;
  device?: string;
  operation?: "copy" | "move";
  dry_run?: boolean;
}

export interface IqePreviewResponse {
  source_file: string;
  before_width: number;
  before_height: number;
  after_width: number;
  after_height: number;
  before_data_url: string;
  after_data_url: string;
  runtime: { backend: string; device: string; note: string };
}

export interface AiClassificationJobRequest {
  input_dir: string;
  single_file?: string;
  output_dir: string;
  mode: "rules" | "excel" | "ai" | "rtdetr";
  rules_text?: string;
  excel_path?: string;
  excel_sheet_name?: string;
  excel_key_col?: string;
  excel_label_col?: string;
  ai_labels?: string;
  min_confidence?: number;
  fallback_label?: string;
  operation?: "copy" | "move";
  dry_run: boolean;
}

export interface MorphJobRequest {
  source_a: string;
  source_b: string;
  output_dir: string;
  mode?: "static" | "dynamic";
  output_format?: "png" | "mp4" | "gif";
  steps?: number;
  fps?: number;
  duration_ms?: number;
  ping_pong?: boolean;
  gif_loop?: number;
  engine?: "auto" | "grid" | "contour" | "opencv" | "mediapipe" | "dlib";
  align?: boolean;
  easing?: "linear" | "sigmoid" | "ease-in" | "ease-out";
  fit_mode?: "match_a" | "match_b" | "contain_pad" | "cover_crop";
  target_width?: number;
  target_height?: number;
  use_poisson?: boolean;
  manual_points_a?: number[][];
  manual_points_b?: number[][];
  manual_points_space?: number[];
}

export interface MorphLandmarksResponse {
  width: number;
  height: number;
  engine: string;
  image_a_data_url: string;
  image_b_data_url: string;
  points_a: [number, number][];
  points_b: [number, number][];
}

export interface MorphPreviewResponse {
  frame_data_url: string;
  width: number;
  height: number;
  alpha: number;
  point_count: number;
}

export interface EditorPreviewStats {
  mean_l_star: number;
  rms_contrast: number;
}

export interface EditorPreviewResponse {
  source_file: string;
  width: number;
  height: number;
  before_data_url: string;
  after_data_url: string;
  before_stats: EditorPreviewStats;
  after_stats: EditorPreviewStats;
}

export interface SmartStudioPreviewResponse {
  source_file: string;
  before_width: number;
  before_height: number;
  after_width: number;
  after_height: number;
  before_data_url: string;
  after_data_url: string;
  inpainted_data_url?: string | null;
  bg_cache_hit?: boolean;
}

export interface SavedScenario {
  name: string;
  steps: ScenarioStepInput[];
  in_dir: string;
  out_dir: string;
  updated_at?: string;
  step_count?: number;
  visibility?: "private" | "shared" | "public";
  shared_with?: string[];
  owner?: string;
  scenario_id?: string;
}

export interface ProfileContact {
  email: string;
  phone: string;
}

export interface ProfileDefaults {
  default_input_folder: string;
  default_output_folder: string;
}

export interface ProfileUsageHistoryItem {
  ts: string;
  tool: string;
  processed: number;
  total: number;
  errors: number;
  success: boolean;
  bytes_input: number;
}

export interface ProfileUsageStats {
  total_runs: number;
  total_steps: number;
  total_processed: number;
  total_errors: number;
  total_bytes_processed: number;
  last_run_at: string;
  history: ProfileUsageHistoryItem[];
}

export interface UserProfile {
  key: string;
  display_name: string;
  description: string;
  color: string;
  created_at: string;
  password_enabled: boolean;
  password_updated_at: string;
  contact: ProfileContact;
  profile_defaults: ProfileDefaults;
  usage_stats: ProfileUsageStats;
  favorite_tools: Record<string, number>;
  presets_count: number;
  notes_count: number;
  notebooks_count: number;
}

export interface ProfilesResponse {
  active_user: string;
  profiles: UserProfile[];
}

export interface NoteItem {
  text: string;
  date: string;
  notebook?: string;
}

export interface NotebooksResponse {
  active_user: string;
  notebooks: Record<string, NoteItem[]>;
}

export interface SystemAboutResponse {
  app_name: string;
  version: string;
  developer: string;
  copyright_year: string;
  email: string;
  github: string;
  runtime: {
    python_version: string;
    os: string;
    arch: string;
    torch_version: string;
    cuda_available: boolean;
    cuda_device: string;
    onnx_version: string;
    onnx_providers: string[];
  };
  libraries: { label: string; version: string }[];
  licenses: { name: string; license: string; owner: string }[];
  directories: {
    config_dir: string;
    profiles_dir: string;
    scenarios_dir: string;
    logs_dir: string;
    hf_cache_dir: string;
  };
}

export interface DisplayInfoResponse {
  name: string;
  width_px: number;
  height_px: number;
  width_cm: number | null;
  height_cm: number | null;
  refresh_rate_hz: number;
  gamma: number;
  bit_depth: number;
}

export interface PythonLabStatusResponse {
  enabled: boolean;
  python_version: string;
  packages: Record<string, string>;
}

export interface PythonTemplateItem {
  id: string;
  category: string;
  tags: string[];
  title_tr: string;
  title_en: string;
  desc_tr: string;
  desc_en: string;
  code: string;
}

export interface SavedPythonScript {
  id: string;
  name: string;
  description: string;
  category: string;
  tags: string[];
  code: string;
  owner: string;
  created_at: string;
  updated_at: string;
}

export interface PythonLabImageOutput {
  title: string;
  data_url: string;
  width: number;
  height: number;
}

export interface PythonLabTableOutput {
  title: string;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  total_rows: number;
}

export interface PythonLabRunRequest {
  code: string;
  input_dir?: string;
  single_file?: string;
  output_dir?: string;
  params?: Record<string, unknown>;
  timeout_sec?: number;
  script_name?: string;
}
