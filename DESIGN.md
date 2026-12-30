# VisuoPy: UI Design Spec (`DESIGN.md`)

Reference specification for the **VisuoPy** frontend (`ui/`), built with **React 19, TypeScript, Tailwind CSS v4, Radix UI, Motion, CodeMirror 6**, and **Tauri v2**, backed by a Qt-free **FastAPI** API (`backend_api/`).

---

## 1. Purpose

Prepare, edit, measure, classify, and batch-process visual stimuli using explicit physical and statistical units (`cpd`, `cm`, `px`, `ms`, `L*`, `cd/m²`). Optional AI features stay disabled until their local weights are installed.

---

## 2. Typography

| Role | Font | Usage |
| --- | --- | --- |
| Headings | `Space Grotesk` | Weights `500–600`, tight tracking (`-0.02em`) |
| UI Body / Labels | `IBM Plex Sans` | Weights `400–500`, `13px` base, full Turkish glyph coverage (`ğ ı ş İ ö ü ç`) |
| Numeric / Units / IDs | `JetBrains Mono` | `font-variant-numeric: tabular-nums` for metrics, file sizes, hashes, and repo IDs |

---

## 3. Themes & Visual Tokens

All components read CSS custom properties from the active theme.

- **Default base theme:** Darkroom (`data-theme="darkroom"`, neutral `#0D0F12` canvas around stimulus previews).
- **Light theme:** Daylight (`data-theme="daylight"`, `#F5F6F8` canvas).
- **High Contrast mode:** `data-contrast="high"` increases border contrast and forces solid `2px` borders on lock badges.
- **6 accent palettes** (configurable in Settings → Appearance & Behavior):
  1. `Cortical V1` (default, indigo → violet)
  2. `Purkinje Blue` (blue → cyan)
  3. `Retinal Green` (green → teal)
  4. `Amber`
  5. `Deep Crimson`
  6. `Neutral Gray (18%)`
- **Customization options:** Surface finish (`Flat Matte`, `Frosted Glass`, `Liquid Glass`), corner geometry (`Sharp`, `Balanced`, `Fluid`), icon colorization (`Chromatic Groups`, `Monochrome`), glow intensity (`Off`, `Subtle`, `Vivid`), and background motion (`Off`, `Light Waves`, `Synaptic`, `Both`).
- **Reduced motion:** Honors `@media (prefers-reduced-motion: reduce)`.

### Core Neutral Tokens (Darkroom Default)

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

  --gate-amber: #D99B26;
  --ready-emerald: #2EA043;
  --danger-crimson: #E5534B;
}
```

### Brand Mark & Icons

- Emblem: **Harmonic Ψ** (`ui/public/visuopy-logo.svg` and multi-resolution raster assets in `ui/src-tauri/icons/` and `assets/visuopy.{ico,png}`).
- Dark obsidian squircle (`#0B0E16 → #131829`) with indigo → violet gradient strokes reacting to the active theme palette inside the UI.
- Navigation icons: custom SVG set (`ui/src/components/common/NeuroIcons.tsx`) sized at `21px` expanded / `22px` collapsed inside `VerticalNavRail`.

---

## 4. Layout (3-Zone Workbench)

1. **Left Vertical Nav Rail (`244px` expanded / `70px` collapsed):** 4 navigation groups, model count badge (`X/17`), per-panel AI readiness dots, quick profile switcher, and collapse toggle.
2. **Center Workspace (fluid):** Full-bleed stimulus preview canvas (darkroom / 18% gray / checkerboard matte toggles), Scenario Studio node-flow graph or list builder, Python Studio CodeMirror 6 editor, or sortable data tables.
3. **Right Inspector (collapsible):** Parameter sections, inline model gate pills, sanitized JSON view, and pinned bottom run/progress controls.

---

## 5. Information Architecture (16 Panels)

| Group | Panels |
| --- | --- |
| **Workbench** | Scenario Studio · Python Studio |
| **Image & Stimuli** | Stimulus Editor · Smart Studio · Quality Enhancer (IQE) · Morph Studio · Resizer · Renamer |
| **Analysis & AI** | Visual Analyzer · AI Classification · Hash & Dedup · Vision Calculator |
| **System** | Model Manager (`X/17` badge) · User Profiles · Settings · About |

---

## 6. Optional Model Gating & Download UX

All **17 AI models** in `domain/use_cases/model_catalog.py` are optional and use permissive licenses (`MIT` / `Apache-2.0`). Deterministic editing, math, resizing, renaming, hashing, and core Visual Analyzer metrics run offline with no model downloads.

### Gating Rules
- Non-AI features are always enabled.
- Model-backed controls check `GET /api/models/readiness?feature_id=...` and `GET /api/models/panel/{panel_key}`.
- If required weights are missing or incomplete (no artifact > 1024 bytes):
  - **Single control locked:** disable only that toggle/option and display an inline lock pill with model name, approximate size, and **Download** action.
  - **Scenario pre-flight:** validation reports missing models before a batch run starts.

### Download Entry Points
1. **Inline from Panel/Feature:** Triggers `POST /api/models/download` (`{"keys": [...]}`), tracks progress over `WS /ws/jobs/{job_id}`, and unlocks the control without restarting.
2. **Model Manager (Master–Detail):** Lists all 17 models grouped by category (`Analysis & Semantic AI`, `Smart Studio`, `Image Quality Enhancer`), filterable by *All / Installed / Missing / Non-Commercial*, with purpose text, panel links, feature keys, license info, local disk size, cache path, and delete/re-download actions.

---

## 7. Backend API Contract

Default local bind: `http://127.0.0.1:8765`. In web mode (`python main.py --mode web`), FastAPI serves both the REST/WebSocket API and the built SPA from `ui/dist` on a single origin.

### CORS Origins
- `http://localhost:1420`, `http://127.0.0.1:1420` (Vite / Tauri dev)
- `http://localhost:5173` (Vite standalone)
- `tauri://localhost`, `http://tauri.localhost` (Tauri production WebView)

### Core Endpoints

| Method | Path | Purpose | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Liveness & catalog count | `{"status": "ok", "service": "visuopy-api", "models_total": 17, "models_installed": int}` |
| `GET` | `/api/models` | Full 17-model catalog & cache status | `{"models": [...], "total": 17, "installed": int}` |
| `GET` | `/api/models/panel/{panel_key}` | Panel readiness & gate state | Returns `panel_key`, `models`, `features`, `any_installed`, `all_installed` |
| `GET` | `/api/models/readiness?feature_id=...` | Feature-level gate check | Returns `requires_model`, `ready`, `required_models`, `missing_models`, `installed_models` |
| `POST` | `/api/models/download` | Start model download job | Body: `{"keys": ["siglip"]}` → `{"job_id": "...", "keys": [...]}` |
| `DELETE` | `/api/models/{key}/cache` | Delete local model cache | `404` on unknown key |
| `GET` | `/api/jobs` | List active and recent jobs | Ordered newest first |
| `GET` | `/api/jobs/{job_id}` | Single job snapshot | `404` if unknown |
| `POST` | `/api/jobs/{job_id}/cancel` | Cancel running job cooperatively | `404` if unknown |
| `WS` | `/ws/jobs/{job_id}` | Live job progress events | Streams JSON snapshots until completion/failure/cancel |
| `POST` | `/api/scenario/validate` | Validate & sanitize scenario steps | Wraps `domain.use_cases.scenario_validation.validate_scenario_steps` |
| `POST` | `/api/calculator/ppd` | Pixels-per-degree calculation | Wraps `CalculatorService.calculate_ppd` |
| `POST` | `/api/calculator/frame-info` | Frame duration & aligned rounding | Wraps `CalculatorService.calculate_frame_info` |
| `POST` | `/api/calculator/lag` | System input lag estimate | Wraps `CalculatorService.estimate_system_lag` |
| `GET` / `PUT` | `/api/settings` | Read / update persistent settings | Uses `ConfigManager` |
| `GET` / `POST` | `/api/presets/{tool_key}` | Read / save named tool presets | Body for `POST`: `{"name": "...", "params": {...}}` |
