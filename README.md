<div align="center">

<img src="docs/media/visuopy-banner.png" alt="VisuoPy — Visual stimulus preparation, measurement and batch workbench" width="100%" />

<br />

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TS-61DAFB?logo=react&logoColor=0B0E16)](https://react.dev/)
[![Tailwind CSS v4](https://img.shields.io/badge/Styling-Tailwind%20CSS%20v4-38BDF8?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Tauri v2](https://img.shields.io/badge/Desktop-Tauri%20v2-FFC131?logo=tauri&logoColor=0B0E16)](https://v2.tauri.app/)
[![Models](https://img.shields.io/badge/Model%20Catalog%20v2-17%20Permissive%20Local%20AI-7C83FF)](#model-catalog-v2-17-permissive-local-ai-models)
[![i18n](https://img.shields.io/badge/Languages-EN%20%7C%20TR-9D7BFF)](#localization--theme-system)

**[English](README.md) · [Türkçe](README.tr.md)**

[Presets Guide](#how-to-use-reproducible-presets-system) · [Scenario Runner Guide](#how-to-use-multi-step-scenario-runner) · [Showcase](#visual-showcase) · [Architecture](#architecture) · [Modules](#workbench-modules-16-panels) · [Quick Start](#quick-start)

</div>

---

<p align="center">
  <img src="docs/media/01-hero-scenario-studio.png" alt="VisuoPy Scenario Studio node-flow pipeline workbench" width="100%" />
</p>

VisuoPy replaces fragmented stimulus scripts and ad-hoc image editors with a unified, **Qt-free Python scientific backend** paired with a **React 19 + TypeScript + Tauri v2** frontend. The exact same codebase runs as a local desktop window, a native Tauri v2 shell, a single-origin web server, or a headless REST/WebSocket API.

---

## Core Design Pillars

| Pillar | What It Means in Practice |
|---|---|
| **Reproducible Psychophysics** | Explicit optical and display units (`CIE L*`, `RMS contrast`, `cpd`, `PPD`, `cd/m²`, `ms`), deterministic CPU baselines, seeded transforms, and exportable CSV/XLSX audit logs. |
| **Local-First & Inline Model Gating** | All **17 optional AI models** use permissive licenses (`MIT` / `Apache-2.0`). Core tools work completely offline with zero model downloads; AI features lock cleanly with inline download/status controls and never fall back silently. |
| **Node-Flow + Isolated Python Studio** | Chain tools visually in **Scenario Studio** with pre-flight validation, or author custom reproducible experiments in **Python Studio** using an isolated subprocess runtime, CodeMirror 6, built-in `suite.*` SDK, and persistent script library. |
| **Single Codebase, 4 Run Modes** | Strict layer isolation (`domain/`, `application/`, `backend_api/`, `ui/`) lets researchers run Desktop (`python main.py`), HMR Dev, Tauri v2, Web (`--mode web`), or Headless API (`--mode api`) without duplicating logic. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> How to Use: Reproducible Presets System

Tool **Presets** turn carefully tuned optical and processing parameters into named, reusable configurations stored inside the active **User Profile** — eliminating manual re-entry across sessions, experiments, and batch pipelines.

| Step | Action | What Happens |
|---:|---|---|
| **1** | **Configure & Preview** | Open any supported tool (e.g., **Stimulus Editor**) in *Single* mode, load a reference stimulus, and tune parameters (`CIE L*`, `RMS contrast`, spatial frequency, gamma, etc.) while watching live metrics update. |
| **2** | **Save to Active Profile** | Click **Save Preset**, enter a descriptive name (e.g., `Lab_L50_RMS012`), and confirm. The exact parameter dictionary is persisted locally as clean JSON. |
| **3** | **Reuse & Manage** | Reload the preset anytime from the top dropdown across sessions, delete obsolete presets with one click, or export/share presets between **User Profiles** and lab workstations. |
| **4** | **Attach to Scenario Steps** | In **Scenario Studio**, select any compatible step node and pick a saved preset from **Step Preset** — the node displays its preset badge and writes the exact parameters into the sanitized JSON chain. |

<p align="center">
  <img src="docs/media/demo-presets-workflow.gif" alt="Step-by-step Presets workflow from Stimulus Editor to Scenario Studio" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-presets-demo.mp4"><strong>▶ Watch Presets Demo MP4 (1280×800 · H.264 · ~372 KB)</strong></a>
</p>

| Applying a Saved Preset Inside Scenario Studio | Scope & Portability |
|---|---|
| <img src="docs/media/08-presets-workflow.png" alt="Preset applied to Stimulus Editor node in Scenario Studio" width="100%" /> | **Works with:** `Stimulus Editor`, `Resizer`, `Renamer`, `Visual Analyzer`, `Smart Studio`, `Quality Enhancer (IQE)`, and `AI Classification`.<br/><br/>**Portability:** Stored per profile and included in **Settings → ZIP Backup / JSON Export**, making it straightforward to share standardized stimulus recipes with co-authors or reviewers. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> How to Use: Multi-Step Scenario Runner

The **Scenario Runner** (**Scenario Studio**) chains multiple VisuoPy tools into a single validated batch pipeline with automatic intermediate folder handling, domain rule checks, and inline AI model gating.

| Step | Action | What Happens |
|---:|---|---|
| **1** | **Set Folders & Compose Nodes** | Pick your **Input** and **Output** folders. In **Node-Flow Graph** view, add tools, drag nodes to reorder, or click `+` between links to insert a step. Switch to **List** view anytime for compact editing. |
| **2** | **Attach Tool Presets** | Click any node to open **Selected Step Settings**, adjust parameters, or attach a saved tool preset (e.g., `Lab_L50_RMS012`). |
| **3** | **Inspect Sanitized JSON** | The right inspector continuously renders the exact **Sanitized Step Chain** payload that will be sent to the backend — guaranteeing zero hidden defaults. |
| **4** | **Validate & Pre-Flight Check** | Click **Validate Scenario** to verify ordering, parameter types, and AI model availability. Clicking **Run Scenario** opens the **Pre-Flight Check** modal showing input image count, step count, and readiness before anything executes. |
| **5** | **Execute & Audit** | Confirm to run all steps sequentially in the background with live progress (`100%` completion bar), `stop_on_error` safety, and structured logs/reports saved to your output folder. |

<p align="center">
  <img src="docs/media/demo-scenario-runner.gif" alt="Step-by-step Scenario Runner execution from folders to Pre-Flight Check and completion" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-scenario-runner.mp4"><strong>▶ Watch Scenario Runner MP4 (1280×800 · H.264 · ~445 KB)</strong></a>
</p>

| Pre-Flight Safety Check Before Batch Execution | Composable Tools & Domain Rules |
|---|---|
| <img src="docs/media/09-scenario-preflight.png" alt="Scenario Studio Pre-Flight Check modal before execution" width="100%" /> | **7 composable tools:** `Resizer`, `Renamer`, `Stimulus Editor`, `Visual Analyzer`, `Quality Enhancer (IQE)`, `Smart Studio`, and `AI Classification`.<br/><br/>**Built-in guardrails:**<br/>• `AI Classification` is restricted to the terminal step (folder-sorting safety).<br/>• Missing local AI models lock cleanly before launch instead of failing mid-batch.<br/>• `stop_on_error` halts immediately if any step fails, preserving intermediate artifacts for inspection. |

---

## Interactive Tour & Video

### Workbench Tour (Animated Preview)

<p align="center">
  <img src="docs/media/demo-workbench-tour.gif" alt="Animated walkthrough of VisuoPy modules" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-walkthrough.mp4"><strong>▶ Download / Watch Full MP4 Walkthrough (1280×800 · H.264 · ~1.0 MB)</strong></a>
</p>

### Live Interaction: View Switching & Calibrated Theme Palettes

<p align="center">
  <img src="docs/media/demo-live-editing.gif" alt="Switching between Node-Flow Graph, List Builder, and calibrated accent palettes" width="92%" />
</p>

---

## Visual Showcase

| | |
|---|---|
| <img src="docs/media/02-stimulus-editor.png" alt="Stimulus Editor live split-curtain preview" width="100%" /><br/>**Stimulus Editor** — Live split-curtain preview on a synthetic Gabor orientation grid with real-time `CIE L*`, `RMS contrast`, `Gamma`, spatial frequency (Butterworth / PPD), and 9 vision-science filters. | <img src="docs/media/03-visual-analyzer.png" alt="Visual Analyzer metrics and spatial layout" width="100%" /><br/>**Visual Analyzer** — 24 deterministic optical/statistical metrics paired with optional AI semantic, affective, depth, gaze fixation, similarity, and Florence-2 coordinate-layout pipelines (`CSV` / `XLSX` export). |
| <img src="docs/media/04-python-studio.png" alt="Python Studio Fourier Phase Scrambling" width="100%" /><br/>**Python Studio** — Out-of-process Python runtime executing the built-in *Fourier Phase Scrambling* control-stimulus template with live `matplotlib` radial amplitude verification and structured table output. | <img src="docs/media/05-vision-calculator.png" alt="Vision Calculator contrast and Gamma LUT curve" width="100%" /><br/>**Vision Calculator** — Calibrated Michelson/Weber contrast (`cd/m²`), ambient light suitability (`lux`), spatial PPD / visual angle (`57.3 cm` rule), frame timing / lag test, and interactive Gamma LUT curve. |
| <img src="docs/media/06-model-manager.png" alt="Model Manager with 17 permissive local AI models" width="100%" /><br/>**Model Manager** — Optional on-demand Hugging Face & ONNX catalog (17/17 installed view) displaying exact disk usage, target panels, unlocked feature keys, and license notes. | <img src="docs/media/07-theme-studio.png" alt="Theme Studio calibrated accent palettes" width="100%" /><br/>**Appearance & Theme Studio** — 6 calibrated palettes (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray 18%*), 3 surface finishes, corner geometry, icon coding, and 3-layer subtle motion controls. |

---

## Architecture

VisuoPy enforces a strict **Qt-free scientific core**. Business rules and numerical algorithms never depend on UI frameworks or HTTP libraries.

```mermaid
flowchart LR
    subgraph UI["Frontend · ui/ (React 19 + TS + Tailwind v4)"]
        Shell["Tauri v2 / Desktop Window / Web Browser"]
        Views["16 Workbench Panels + Live Canvases + CodeMirror 6"]
        Client["Typed REST + WebSocket Client"]
    end

    subgraph API["Transport · backend_api/ (FastAPI)"]
        Server["server.py (SPA + API + no-store assets)"]
        Jobs["JobManager & Async Event Stream"]
        Runners["Tool Runners + Out-of-Process Python Worker"]
    end

    subgraph App["Orchestration · application/"]
        Services["Settings · Profiles · Presets · Scenarios · Model Cache"]
        Contracts["Validated Scenario Payload Contracts"]
    end

    subgraph Core["Pure Scientific Core · domain/ & infrastructure/"]
        Domain["Metrics · Spatial Layout · SF/LAB · Morph · Smart Studio · IQE"]
        Catalog["Model Catalog v2 (17 Permissive Models + Gate Rules)"]
        Infra["Hardware / GPU Probes · Display & Lag Estimators"]
    end

    Views --> Client
    Shell --> Views
    Client <--> Server
    Server --> Jobs --> Runners
    Runners --> Services --> Domain
    Services --> Catalog
    Contracts --> Runners
    Infra --> Services
```

### Repository Layout

```text
.
├── main.py                      # Unified entry point (desktop, tauri, web, api)
├── backend_api/                 # FastAPI + WebSocket server, job manager, runners, profiles
├── domain/                      # Pure Qt-free scientific algorithms & model catalog
│   ├── morph/                   # Landmark detection, Delaunay triangulation, warping, blending
│   ├── smart_studio/            # Background removal, depth blur (DoF), canvas fit, OpenCV/LaMa inpainting
│   └── use_cases/               # Metrics, spatial_layout, SF/LAB/neuro pipelines, scenario validation, IQE
├── application/                 # UI-agnostic orchestration services & contracts
│   ├── contracts/               # Scenario payload schemas
│   └── services/                # Calculator, presets, profiles, scenarios, settings, model cache
├── infrastructure/              # Hardware probes, display/lag estimators, event bus
├── utils/                       # Shared Qt-free config manager, JSON safety, HF offline helpers
├── ui/                          # React 19 + TypeScript + Tailwind v4 frontend + Tauri v2 wrapper
│   ├── public/                  # SVG emblem, PWA manifest, multi-res icons
│   ├── src/
│   │   ├── api/                 # Typed REST/WebSocket client (same-origin & sidecar aware)
│   │   ├── components/          # Shell, nav rail, logo, harmonic icons, canvases, presets
│   │   ├── context/             # Global workbench state, jobs, logs, profiles, preferences
│   │   ├── hooks/               # Reusable hooks (cursor glow, default folders, live state)
│   │   ├── i18n/                # Full 2-language localization (tr / en)
│   │   └── views/               # All 16 workbench panels
│   └── src-tauri/               # Tauri v2 native desktop shell, multi-res .ico/.png, sidecar config
├── docs/
│   └── media/                   # Screenshots, animated GIF demos, and MP4 walkthrough
├── scripts/                     # Future PyInstaller sidecar & Windows NSIS packaging scripts
├── tests/                       # Backend, scientific, boundary, and API tests
├── DESIGN.md                    # Optical workbench UI/UX design system specification
├── pyrightconfig.json           # Static type-checking config
├── requirements-base.txt        # Shared Python dependencies
├── requirements.txt             # CPU Python profile
└── requirements-gpu-nvidia.txt  # NVIDIA CUDA Python profile
```

---

## Workbench Modules (16 Panels)

### Workbench
1. **Scenario Studio** — Multi-step pipeline builder with both **Node-Flow Graph** and **List** views, drag-to-reorder nodes, per-step presets, domain rule validation, pre-flight model checks, JSON sharing, and `stop_on_error` safety.
2. **Python Studio** — Isolated subprocess Python runtime with built-in `suite.*` SDK, persistent Script Library, CodeMirror 6 editor, Console / Figures / Table output tabs, and 8 ready templates (including *Fourier Phase Scrambling*, *Visual Clutter / Feature Congestion*, and *Foveal–Peripheral Acuity*).

### Image & Stimuli
3. **Stimulus Editor** — Optical normalization (`CIE L*`, `RMS contrast`, gamma, saturation, RGB offsets, blur/sharpen), padding, Butterworth spatial-frequency filters (Mode 0 & physical PPD/cpd), 9 vision-science filters, sequential pipeline, and live split-curtain auto-preview.
4. **Smart Studio** — High-accuracy background removal (`BiRefNet` 1024px / `BiRefNet HR` 2048px), depth-guided background blur (DoF via `Depth Anything V2`), interactive mask-brush inpainting (`OpenCV Telea/NS`, `LaMa ONNX`) with live preview, and scientific canvas fitting.
5. **Quality Enhancer (IQE)** — Super-resolution, blind denoising, and unified deblurring/denoising (`PFT-SR`, `Restormer`, `SCUNet`, `SwinIR`) with live before/after inspection.
6. **Morph Studio** — Static PNG morph sequences & dynamic MP4/GIF (ping-pong) exports, live α playback preview, interactive paired landmark editor, alignment, and Poisson blending.
7. **Resizer** — Scientific/display size presets, aspect-ratio lock, quick rotation angles, and batch format conversion.
8. **Renamer** — Rule-based & Excel/CSV-driven batch renaming, extension filters, template builder, and undo support.

### Analysis & AI
9. **Visual Analyzer** — 24 deterministic optical/statistical metrics plus optional AI pipelines (affective, semantic, OCR/caption, coordinate-plane & size layout, open-vocabulary localization, depth/figure–ground, human gaze fixation, DINOv2 similarity/clustering, memorability), EXIF orientation handling, and `CSV`/`XLSX` export.
10. **AI Classification** — Rules builder, Excel sheet/column mapping, `SigLIP 2` zero-shot labeling, `RT-DETRv2` object detection, dry-run preview, and CSV export.
11. **Hash & Dedup** — Exact (`MD5`/`SHA-256`) and perceptual (`pHash`) duplicate detection with thumbnails and confirmed bulk move/delete actions.
12. **Vision Calculator** — PPD, visual angle (`57.3 cm` rule), eccentricity, frame timing, input lag, 3 s frame-drop test, Michelson/Weber contrast, ambient light suitability (`lux`), Gamma LUT curve generator, and exportable calculation history.

### System
13. **Model Manager** — Optional on-demand Hugging Face & direct-URL ONNX catalog (17 models) with per-panel purposes, disk sizes, license notes, and cache management.
14. **User Profiles** — Multi-profile switching with optional password protection, research notebooks, usage history, and preset/scenario portability.
15. **Settings** — Searchable 3-tab settings (*General & Processing*, *Appearance & Behavior*, *Keyboard Shortcuts* with conflict checks), ZIP backup/restore, JSON import/export, and temp cache cleanup.
16. **About** — Runtime/GPU/ONNX diagnostics, clickable local data directories, library inventory, and license info.

---

## Model Catalog v2 (17 Permissive Local AI Models)

All AI models are **100% optional** and downloaded only when explicitly requested from **Model Manager** or an inline lock pill. The catalog uses permissive open licenses (`MIT` / `Apache-2.0`).

| Category | Model | Repo / Artifact | License | Approx. Size | Panels |
|---|---|---|---|---:|---|
| Analysis | **SigLIP 2 Base (Patch16-224)** | `google/siglip2-base-patch16-224` | `Apache-2.0` | ~820 MB | Analyzer, AI Classification |
| Analysis | **RT-DETRv2 R50vd (COCO)** | `PekingU/rtdetr_v2_r50vd` | `Apache-2.0` | ~175 MB | Analyzer, AI Classification |
| Analysis | **HSEmotion AffectNet-8 + V/A (ONNX)** | `sb-ai-lab/EmotiEffLib-enet-b0-8-va-mtl` | `Apache-2.0` | ~16 MB | Analyzer |
| Analysis | **PerceptCLIP Emotions** | `PerceptCLIP/PerceptCLIP_Emotions` | `MIT / Check Model Card` | ~610 MB | Analyzer |
| Analysis | **Florence-2 Base (Caption + OCR + Region)** | `florence-community/Florence-2-base` | `MIT` | ~460 MB | Analyzer |
| Analysis | **Grounding DINO Tiny** | `IDEA-Research/grounding-dino-tiny` | `Apache-2.0` | ~690 MB | Analyzer |
| Analysis | **Depth Anything V2 Small** | `depth-anything/Depth-Anything-V2-Small-hf` | `Apache-2.0` | ~99 MB | Analyzer, Smart Studio |
| Analysis | **DINOv2 Small** | `facebook/dinov2-small` | `Apache-2.0` | ~88 MB | Analyzer |
| Analysis | **DeepGaze IIE** | `matthias-k/DeepGaze` | `MIT` | ~380 MB | Analyzer |
| Analysis | **PerceptCLIP Memorability** | `PerceptCLIP/PerceptCLIP_Memorability` | `MIT / Check Model Card` | ~610 MB | Analyzer |
| Smart Studio | **BiRefNet General (1024px)** | `ZhengPeng7/BiRefNet` | `MIT` | ~440 MB | Smart Studio |
| Smart Studio | **BiRefNet HR (2048px)** | `ZhengPeng7/BiRefNet_HR` | `MIT` | ~440 MB | Smart Studio |
| Smart Studio | **LaMa Inpainting (ONNX)** | `Carve/LaMa-ONNX` | `Apache-2.0` | ~205 MB | Smart Studio |
| IQE | **PFT-SR (Super-Resolution)** | `Hoshino-Yumetsuki/PFT-SR-pretrained_models` | `Apache-2.0 / Check Model Card` | ~220 MB | Quality Enhancer (IQE) |
| IQE | **Restormer (Denoise / Deblur)** | `deepinv/Restormer` | `MIT` | ~105 MB | Quality Enhancer (IQE) |
| IQE | **SCUNet (Blind Denoise)** | `deepinv/scunet` | `Apache-2.0` | ~72 MB | Quality Enhancer (IQE) |
| IQE | **SwinIR (Image Restoration)** | `deepinv/swinir` | `Apache-2.0` | ~95 MB | Quality Enhancer (IQE) |

> **Note:** Check individual Hugging Face model cards for dataset-specific or downstream research terms when redistributing weights or publishing derived benchmarks.

---

## Localization & Theme System

- **Languages:** English (`en`), Turkish (`tr`) — live switching from the top bar with zero reload.
- **Theme Engine:** Dark / Light + High-Contrast mode, **6 calibrated accent palettes** (*Cortical V1* default, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray 18%*), **3 surface finishes** (*Flat Matte*, *Frosted Glass*, *Liquid Glass*), corner geometry, chromatic/monochrome icon coding, glow intensity, font scale, density, and 3-layer harmonic background motion (*Off*, *Light Waves*, *Synaptic*, *Both*).

---

## Quick Start

### 1. Install Python dependencies

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -U pip
pip install -r requirements.txt
```

For NVIDIA CUDA acceleration:

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements-gpu-nvidia.txt
```

### 2. Install & build the frontend

```bash
npm --prefix ui install
npm --prefix ui run build
```

### 3. Run the application

| Mode | Command | Description |
|---|---|---|
| **Desktop (default)** | `python main.py` | Launches FastAPI backend + built UI inside a desktop app window |
| **Desktop Dev (HMR)** | `python main.py --dev` | Launches FastAPI + Vite dev server with hot reload |
| **Native Tauri v2** | `python main.py --mode tauri` | Runs the native Rust/Tauri v2 desktop wrapper |
| **Web Server** | `python main.py --mode web --host 0.0.0.0 --port 8000` | Serves SPA + REST/WebSocket API on a single origin |
| **API Only** | `python main.py --mode api --port 8765` | Runs headless FastAPI backend only |

Add `--no-browser` if you do not want a window opened automatically.

---

## Development & Verification

```bash
# Backend & scientific test suite
pytest tests

# Static type checking (backend)
pyright domain/use_cases/model_catalog.py backend_api main.py

# Frontend type check & production build
npm --prefix ui run typecheck
npm --prefix ui run build
```

---

## Packaging & Roadmap

Installer packaging (Windows `.exe` / NSIS) is intentionally kept separate under `scripts/` and `ui/src-tauri/` for release builds. Because the backend is a decoupled FastAPI service and the UI is a standard React SPA, the project remains cleanly deployable across **local desktop**, **Tauri v2**, **self-hosted web**, and **responsive server-backed mobile/PWA** environments.

---

<div align="center">
  <img src="ui/public/visuopy-logo.svg" alt="VisuoPy Harmonic Psi" width="24" height="24" />
  <br />
  <sub>Built with scientific discipline · Harmonic Ψ design system documented in <a href="DESIGN.md">DESIGN.md</a> · Demo stimuli in screenshots are 100% synthetic and original.</sub>
</div>
