# YERB Suite — Design System & UI Architecture (`DESIGN.md`)

> Aesthetic Direction: **Precision Optical Instrument (Laboratory Workbench)**
> Stack Target: **Tauri v2 + React + TypeScript + Tailwind CSS v4 + Radix UI + FastAPI Sidecar**
> DFII Score: **13 / 15** — Impact `4` + Fit `5` + Feasibility `5` + Performance `5` − Consistency Risk `2`

This document is the single source of truth for the next-generation YERB Suite desktop interface. It intentionally rejects generic "AI dashboard" templates (card-in-card clutter, purple/cyan neon gradients, fake glassmorphism, decorative KPI sparklines, and Inter/Roboto/Arial defaults) in favor of the visual discipline of optical calibration instruments and darkroom image editors.

---

## 1. Design Thinking Phase

### 1.1 Purpose
Enable vision researchers, psychophysicists, and stimulus-design engineers to prepare, transform, measure, classify, and chain visual stimuli reproducibly — with honest scientific units (`cpd`, `cm`, `px`, `ms`, `L*`, `cd/m²`) and zero silent model fallbacks.

### 1.2 Dominant Tone
**Industrial / Utilitarian Optical Workbench** — crisp `1px` hairlines, restrained darkroom luminance neutrality (so color stimuli are not visually contaminated by simultaneous contrast), and surgical accent usage.

### 1.3 Differentiation Anchor (Logo Removed)
> **The Inline Model Gate Lock Pill**: Any AI-backed panel, tab, or toggle whose local model weights are missing renders cleanly in a locked, non-destructive state with a hairline amber lock pill (`[ 🔒 Model gerekli: <Model Adı> · <MB> · İndir ]`) embedded directly inside its header or inspector control. Clicking **İndir** streams download progress directly inside that pill (and mirrors it in **Settings → Model Manager**), unlocking the control instantaneously without restarting the app.

---

## 2. Visual Language & Design Tokens

Use CSS custom properties exclusively. Do **not** ship 26 neon themes — ship **2 calibrated laboratory themes** plus an accessibility high-contrast mode.

### 2.1 Typography
| Role | Family | Rules |
| --- | --- | --- |
| Display / Headings | `Space Grotesk` | Weights `500–600`, tight tracking `-0.02em`, sentence case |
| UI Body / Labels | `IBM Plex Sans` | Weights `400–500`, `13px` base density, clear Turkish glyph support (`ğ ı ş İ ö ü ç`) |
| Numeric / Units / IDs | `JetBrains Mono` | `font-variant-numeric: tabular-nums` for `cpd`, `cm`, `px`, `ms`, `L*`, file sizes, hashes, Hugging Face IDs |

Forbidden: `Inter`, `Roboto`, `Arial`, generic system fallback stacks.

### 2.2 Color Tokens

#### Darkroom Obsidian (Default — Neutral Surround for Color Stimuli)
```css
:root[data-theme="darkroom"] {
  --bg-canvas: #0D0F12;
  --bg-surface: #14171C;
  --bg-elevated: #1C2028;
  --border-hairline: #262B36;
  --border-strong: #373E4E;

  --text-primary: #ECEFF4;
  --text-secondary: #9AA4B2;
  --text-muted: #6C7686;

  --accent: #2F81F7;
  --accent-hover: #4C94FF;
  --gate-amber: #D99B26;
  --ready-emerald: #2EA043;
  --danger-crimson: #E5534B;

  --focus-ring: 0 0 0 2px #0D0F12, 0 0 0 4px #2F81F7;
}
```

#### Daylight Lab
```css
:root[data-theme="daylight"] {
  --bg-canvas: #F5F6F8;
  --bg-surface: #FFFFFF;
  --bg-elevated: #ECEFF3;
  --border-hairline: #D8DDE6;
  --border-strong: #BCC4D2;

  --text-primary: #11151C;
  --text-secondary: #525D6D;
  --text-muted: #687385;

  --accent: #1B66D1;
  --accent-hover: #1553AC;
  --gate-amber: #B2760E;
  --ready-emerald: #1F7E34;
  --danger-crimson: #C93B35;

  --focus-ring: 0 0 0 2px #FFFFFF, 0 0 0 4px #1B66D1;
}
```

#### High Contrast (`data-contrast="high"`)
Raises `--border-hairline` luminance separation to ≥ 3:1 against surfaces, forces `--text-secondary` to ≥ 7:1 contrast against `--bg-surface`, and renders lock pills with `2px` solid borders rather than subtle tint fills.

### 2.3 Anti-AI-Slop Guardrails
- No purple/indigo/cyan gradients anywhere.
- No fake backdrop-blur glassmorphism panels over solid backgrounds.
- No nested card-inside-card boxes; separate regions strictly with `1px` hairlines (`--border-hairline`) and tonal shifts (`--bg-canvas` → `--bg-surface` → `--bg-elevated`).
- No decorative sparklines, fake growth percentages, or empty KPI tiles.
- Every numerical indicator uses real backend output with explicit physical or statistical units.

### 2.4 Motion Contract
- Micro-transitions: `120–160ms cubic-bezier(0.2, 0, 0, 1)` (hover borders, tab underline, drawer toggle).
- Zero decorative looping animations (no pulsing glows, no bouncing dots).
- Honor `@media (prefers-reduced-motion: reduce)` by disabling slide/scale transitions and keeping only instant opacity/state swaps.

---

## 3. Spatial Layout — 3-Zone Laboratory Workbench

```
┌───────┬────────────────────────────────────────────┬────────────────────────┐
│ Rail  │ Top Utility Bar (44px, breadcrumb + job)   │ Inspector Header       │
│ 56px  ├────────────────────────────────────────────┤                        │
│       │                                            │ Parameter Sections     │
│ [W]   │  Primary Canvas / Data Table / Node Graph  │ (1px hairline dividers)│
│ [S]   │  (Neutral Darkroom surround #0D0F12)       │                        │
│ [A]   │                                            │ Inline Model Gate Pill │
│       │                                            │ (when feature locked)  │
│       │                                            ├────────────────────────┤
│ [Sys] │                                            │ Pinned Run / Cancel    │
└───────┴────────────────────────────────────────────┴────────────────────────┘
```

1. **Left Icon Rail (`56px` fixed):** 4 logical groups with crisp labels on hover/focus (`Ctrl+1..4` group jumps). Expandable to `216px` via toggle if desired.
2. **Center Workspace (fluid):** Full-bleed image preview canvas (neutral surround, optional 18% gray matte toggle), sortable metrics table, or scenario node canvas.
3. **Right Inspector (`320px` fixed, collapsible):** Grouped parameters with `1px` dividers, Inline Model Gate lock states, validation warnings, and a pinned bottom action bar (`Run`, `Cancel`, live elapsed time / progress).

---

## 4. Information Architecture (4 Groups)

| Group | Views |
| --- | --- |
| **Workbench** | Scenario Node Studio · Quick Start · Recent Datasets |
| **Stimulus Lab** | Editor (SF/Luminance/RMS/Neuro) · Smart Studio · Image Quality Enhancer (IQE) · Morph Studio · Resizer · Renamer |
| **Analysis & AI** | Analyzer · AI Classification · Hash & Dedup · Vision Calculator |
| **System** | Model Manager (`X/16` badge) · Profiles & Presets · Settings |

---

## 5. Dual-Entry Model Gate & In-Place Download UX

All 16 Hugging Face models are **optional**. Core deterministic image editing, psychophysics math, resizing, renaming, hashing, and non-AI Analyzer metrics work completely offline out of the box.

### 5.1 Strict Gating Rule
- **Non-AI features** (e.g., `analyzer.mean_luminance`, `editor`, `resizer`, `renamer`, `calculator`) are always enabled.
- **Model-dependent features** check `GET /api/models/readiness?feature_id=...` and `GET /api/models/panel/{panel_key}`.
- If required model weights are missing or incomplete (no valid artifact > 1024 bytes):
  - **Entire panel locked** (e.g., `Smart Studio` when all 4 BG-removal models are missing and no non-AI action is selected): show a focused centered workbench gate listing available models, sizes, license flags, and primary **İndir** button.
  - **Single feature locked** (e.g., `Analyzer → Scene (SigLIP)`, `AI Classification → AI Method`, `IQE → AuraSR-v2`, `Smart Studio → Magic Eraser / LaMa`): disable **only** that control/toggle and place an **Inline Model Gate Lock Pill** beside it.
  - Running a scenario step whose required model is missing fails pre-flight validation with a direct link/button to download that exact model.

### 5.2 Dual Download Entry Points
1. **Inline from Panel/Feature:** Clicking **İndir** inside the lock pill triggers `POST /api/models/download` with `{"keys": ["<key>"]}`, opens a live `WebSocket /ws/jobs/{job_id}` subscription, renders progress/state right in the pill, and refreshes panel readiness automatically when finished (no app restart).
2. **Settings → Model Manager (Master–Detail):**
   - **Left list:** All 16 models grouped by category (`Analysis & Semantic`, `Smart Studio`, `Image Quality Enhancer`), filterable by *All / Installed / Missing / Non-Commercial*, showing status dot (`emerald` ready / `amber` missing), size estimate (`MB`), and `X/16` header counter.
   - **Right detail drawer (shown on selection):**
     - Human display name & exact Hugging Face repository ID (`JetBrains Mono`)
     - **Amaç (Purpose):** Clear Turkish & English explanation of what the model computes
     - **Kullanıldığı Paneller (Panels):** Clickable tags (`Analyzer`, `AI Classification`, `Smart Studio`, `Image Quality Enhancer`)
     - **Etkinleştirdiği Özellikler (Features):** Exact toggle/mode names unlocked by this model
     - **Paylaşılan Depo Uyarısı:** Explicitly shown when two entries share one HF repo (e.g., `Restormer` & `FFTformer` → `deepinv/Restormer`)
     - **Lisans & Ticari Kullanım:** License identifier + explicit amber badge when `commercial_ok: false` (e.g., `briaai/RMBG-1.4`)
     - **Önbellek Durumu:** Real disk bytes, last updated timestamp, local cache path
     - **Actions:** **İndir / Yeniden İndir** and **Önbellekten Sil** (confirmation required; warns if another feature/panel also depends on the model)

---

## 6. FastAPI Sidecar API Contract

Default bind: `http://127.0.0.1:8765` (loopback only, launched by Tauri v2 as a sidecar process).

### 6.1 CORS Origins
- `http://localhost:1420`, `http://127.0.0.1:1420` (Tauri dev)
- `http://localhost:5173` (Vite standalone)
- `tauri://localhost`, `http://tauri.localhost` (Tauri production WebView)

### 6.2 Endpoints

| Method | Path | Purpose | Status / Payload Notes |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Sidecar liveness & version | `{"status": "ok", "service": "yerb-suite-api", "models_total": 16, "models_installed": int}` |
| `GET` | `/api/models` | Full 16-model catalog with real cache readiness | `{"models": [...], "total": 16, "installed": int}` |
| `GET` | `/api/models/panel/{panel_key}` | Panel-level model requirements & gate state | Returns `panel_key`, `models`, `features`, `any_installed`, `all_installed` |
| `GET` | `/api/models/readiness?feature_id=...` | Feature-level gate check | Returns `requires_model`, `ready`, `required_models`, `missing_models`, `installed_models` |
| `POST` | `/api/models/download` | Start background HF download job | Body: `{"keys": ["siglip"]}` → `200 {"job_id": "...", "keys": [...]}`; `400` on unknown/empty key |
| `DELETE` | `/api/models/{key}/cache` | Delete local writable cache for a model | `200 {"key": ..., "deleted_files": int, "deleted_dirs": int}`; `404` on unknown key |
| `GET` | `/api/jobs` | List active and recent background jobs | Ordered newest first |
| `GET` | `/api/jobs/{job_id}` | Single job status & progress snapshot | `404` if unknown |
| `POST` | `/api/jobs/{job_id}/cancel` | Cooperatively cancel running job | `404` if unknown |
| `WS` | `/ws/jobs/{job_id}` | Stream live job progress JSON events | Emits snapshots until terminal state (`completed` / `failed` / `cancelled`) |
| `POST` | `/api/scenario/validate` | Pre-flight validate & sanitize scenario steps | Wraps `domain.use_cases.scenario_validation.validate_scenario_steps` |
| `POST` | `/api/calculator/ppd` | Pixels-per-degree calculation | Wraps `CalculatorService.calculate_ppd` |
| `POST` | `/api/calculator/frame-info` | Frame duration & frame-aligned rounding | Wraps `CalculatorService.calculate_frame_info` |
| `POST` | `/api/calculator/lag` | System input lag heuristic estimate | Wraps `CalculatorService.estimate_system_lag` (optional exact `refresh_rate_hz`) |
| `GET` | `/api/settings` | Read persistent app settings | Subset/full `ConfigManager` settings payload |
| `PUT` | `/api/settings` | Update persistent app settings | Merges & saves keys via `ConfigManager` |
| `GET` | `/api/presets/{tool_key}` | Read saved presets for a tool | Returns `{"tool_key": ..., "presets": {...}}` |
| `POST` | `/api/presets/{tool_key}` | Save a named preset for a tool | Body: `{"name": "...", "params": {...}}` |
