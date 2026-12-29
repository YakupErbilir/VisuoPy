# VisuoPy

**Desktop and web tool for preparing, editing, measuring, and batch-processing visual stimuli**

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![React](https://img.shields.io/badge/React-19-61DAFB)
![Tauri](https://img.shields.io/badge/Tauri-v2-FFC131)

---

## Overview

A modular scientific workbench built on a **Qt-free Python backend** (`domain/`, `application/`, `backend_api/`) and a **React 19 + TypeScript + Tailwind CSS v4 + Tauri v2** frontend (`ui/`).

The same codebase runs cleanly in all deployment targets without duplicating business logic:

- **GitHub / Local Desktop (`python main.py`)** — single-command launch with a chromeless app window
- **Native Desktop Shell (`python main.py --mode tauri`)** — Tauri v2 (ready for future `.exe` / NSIS installer packaging)
- **Web Deployment (`python main.py --mode web`)** — FastAPI serving both the API/WebSocket endpoints and the built SPA from `ui/dist`
- **Headless API (`python main.py --mode api`)** — standalone backend for Docker, CI, or reverse proxies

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
| **Desktop (default)** | `python main.py` | Launches backend + built UI inside a desktop app window |
| **Desktop Dev (HMR)** | `python main.py --dev` | Launches FastAPI + Vite dev server with hot reload |
| **Native Tauri v2** | `python main.py --mode tauri` | Runs the native Rust/Tauri v2 desktop wrapper |
| **Web Server** | `python main.py --mode web --host 0.0.0.0 --port 8000` | Serves SPA + REST/WebSocket API on a single origin |
| **API Only** | `python main.py --mode api --port 8765` | Runs headless FastAPI backend only |

Add `--no-browser` if you do not want a window opened automatically.

---

## Repository Structure

```text
.
├── main.py                      # Unified entry point (desktop, tauri, web, api)
├── backend_api/                 # FastAPI + WebSocket server, job manager, runners, profiles
├── domain/                      # Pure Qt-free scientific algorithms & model catalog
│   ├── morph/                   # Landmark detection, Delaunay triangulation, warping, blending
│   ├── smart_studio/            # Background removal, canvas fitting, OpenCV/LaMa inpainting
│   └── use_cases/               # Metrics, SF/LAB/neuro pipelines, scenario validation, IQE
├── application/                 # UI-agnostic orchestration services & contracts
│   ├── contracts/               # Scenario payload schemas
│   └── services/                # Calculator, presets, profiles, scenarios, settings, model cache
├── infrastructure/              # Hardware probes, display/lag estimators, event bus
├── utils/                       # Shared Qt-free config manager, JSON safety, HF offline helpers
├── ui/                          # React 19 + TypeScript + Tailwind v4 frontend + Tauri v2 wrapper
│   ├── src/
│   │   ├── api/                 # Typed REST/WebSocket client (same-origin & sidecar aware)
│   │   ├── components/          # Shell, nav rail, status bar, log drawer, canvases, presets
│   │   ├── context/             # Global workbench state, jobs, logs, profiles, preferences
│   │   ├── hooks/               # Reusable hooks (e.g. default input/output folders)
│   │   ├── i18n/                # Full 2-language localization (tr / en)
│   │   └── views/               # All 16 workbench panels
│   └── src-tauri/               # Tauri v2 native desktop shell & sidecar config
├── scripts/                     # Future PyInstaller sidecar & Windows NSIS packaging scripts
├── assets/                      # Application icons
├── models/                      # Local optional ONNX model directory (gitignored)
├── tests/                       # Backend, scientific, boundary, and API tests
├── DESIGN.md                    # UI/UX precision optical workbench design system
├── pyrightconfig.json           # Static type-checking config
├── requirements-base.txt        # Shared Python dependencies
├── requirements.txt             # CPU Python profile
└── requirements-gpu-nvidia.txt  # NVIDIA CUDA Python profile
```

---

## Workbench Modules (16 Panels)

1. **Scenario Studio** — Multi-step pipeline builder (list & visual node-flow graph), per-step presets, validation, sharing, pre-flight check, `stop_on_error`
2. **Python Studio** — Isolated out-of-process Python runtime with built-in `suite.*` SDK, persistent Script Library, CodeMirror 6 editor, Console/Figures/Table outputs, and 8 built-in templates (including Fourier Phase Scrambling, Visual Clutter / Feature Congestion, and Foveal–Peripheral Acuity)
3. **Stimulus Editor** — Optical normalization (CIE L\*, RMS contrast, gamma, RGB, blur/sharpen), padding, Butterworth spatial frequency filters (Mod 0 + physical PPD/cpd), 9 vision-science filters, sequential pipeline, live auto-preview
4. **Smart Studio** — Background removal (BiRefNet, RMBG-1.4, InSPyReNet, U2-Net), interactive mask brush inpainting (OpenCV Telea/NS, LaMa AI) with live preview, canvas fitting with quick sizes
5. **Image Quality Enhancer (IQE)** — Super-resolution, denoising, and deblurring (`aura_sr`, `pft_sr`, `restormer`, `scunet`, `fftformer`, `swinir`) with live before/after preview
6. **Morph Studio** — Static PNG sequences & dynamic MP4/GIF (ping-pong), live α playback preview, interactive paired landmark editor, alignment, Poisson blending
7. **Resizer** — Quick scientific/display size presets, aspect-ratio lock, rotation quick angles, batch format conversion
8. **Renamer** — Rule-based & Excel/CSV renaming, extension filters, template generator, undo support
9. **Visual Analyzer** — 24 deterministic metrics + 5 optional AI metrics (SigLIP, RT-DETR, EMOTIC, PerceptCLIP, BLIP), EXIF orientation, CSV/XLSX export
10. **AI Classification** — Rules builder, Excel sheet/column mapping, SigLIP zero-shot labels, RT-DETR detection, dry-run preview & CSV export
11. **Hash & Duplicate Manager** — MD5/SHA-256 + perceptual hash (pHash), thumbnails, bulk move/delete with confirmation
12. **Vision Calculator** — PPD, visual angle (57.3 cm rule), eccentricity, frame timing, input lag, live 3s frame-drop test, Michelson/Weber contrast, ambient suitability, Gamma LUT curve, exportable history
13. **Model Manager** — Optional on-demand Hugging Face model catalog (16 models) with clear per-panel purposes, commercial license notes, and cache management
14. **User Profiles** — Multi-profile switching with optional password protection, notebooks & research notes, usage stats/history, preset & scenario portability
15. **Settings** — Searchable 3-tab settings (General & Processing, Appearance & Theme, conflict-checked Keyboard Shortcuts), ZIP backup/restore, JSON import/export, temp cache cleanup
16. **About** — Runtime/GPU/ONNX diagnostics, clickable data directories, libraries, and licenses

---

## Localization & Themes

- **Languages:** Turkish (`tr`), English (`en`)
- **Theme Engine:** Dark & Light + High Contrast mode, **6 accent palettes** (*Cortical V1* default, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray 18%*), **3 surface finishes** (Flat, Frosted Glass, Liquid Glass), Harmonic Ψ logo & unified custom icon set, corner rounding, glow intensity, font scale, density, and motion profiles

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

## Future Packaging

Installer packaging (Windows `.exe` / NSIS) is intentionally kept separate under `scripts/` and `ui/src-tauri/` for later release builds. The `main.py` launcher and same-origin static UI serving ensure the project stays cleanly deployable as both a **desktop application** and a **web application**.
