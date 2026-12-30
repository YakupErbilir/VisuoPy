<div align="center">

<img src="docs/media/visuopy-banner.png" alt="VisuoPy: Visual stimulus preparation, measurement and batch workbench" width="100%" />

<br />

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TS-61DAFB?logo=react&logoColor=0B0E16)](https://react.dev/)
[![Tailwind CSS v4](https://img.shields.io/badge/Styling-Tailwind%20CSS%20v4-38BDF8?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Tauri v2](https://img.shields.io/badge/Desktop-Tauri%20v2-FFC131?logo=tauri&logoColor=0B0E16)](https://v2.tauri.app/)
[![Models](https://img.shields.io/badge/Model%20Catalog%20v2-17%20Permissive%20Local%20AI-7C83FF)](#model-catalog-v2-17-local-ai-models)
[![i18n](https://img.shields.io/badge/Languages-EN%20%7C%20TR-9D7BFF)](#localization--themes)

**[English](README.md) · [Türkçe](README.tr.md)**

[Presets Guide](#how-to-use-presets) · [Scenario Runner Guide](#how-to-use-scenario-runner) · [Screenshots](#screenshots) · [Architecture](#architecture) · [Modules](#modules-16-panels) · [References](#references) · [Quick Start](#quick-start)

</div>

---

<p align="center">
  <img src="docs/media/01-hero-scenario-studio.png" alt="VisuoPy Scenario Studio node graph" width="100%" />
</p>

VisuoPy is a desktop and web tool for preparing, normalizing, measuring, and batch-processing visual stimuli. It uses a Qt-free Python backend (`domain/`, `application/`, `backend_api/`) and a React 19 + TypeScript + Tailwind CSS v4 + Tauri v2 frontend (`ui/`). The same codebase runs as a desktop app window, a Tauri v2 shell, a single-origin web server, or a headless FastAPI service.

---

## Summary

| Area | Details |
|---|---|
| **Units & metrics** | Optical and display units (`CIE L*`, `RMS contrast`, `cpd`, `PPD`, `cd/m²`, `ms`), deterministic CPU metrics, seeded transforms, and `CSV`/`XLSX` exports. |
| **Optional local AI** | All **17 AI models** use permissive open licenses (`MIT` / `Apache-2.0`). Core tools work offline without downloading models; missing AI models lock only the dependent controls and can be downloaded inline. |
| **Pipelines & scripting** | Build multi-step batch pipelines visually in **Scenario Studio**, or run custom scripts in **Python Studio** using an isolated subprocess, CodeMirror 6, the `suite.*` SDK, and a saved script library. |
| **Run modes** | Run the same code via Desktop (`python main.py`), HMR Dev (`--dev`), Tauri v2 (`--mode tauri`), Web (`--mode web`), or API only (`--mode api`). |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> How to Use Presets

Presets store tool parameters by name inside the active **User Profile**, so you do not have to re-enter settings across sessions or batch runs.

| Step | Action | Result |
|---:|---|---|
| **1** | **Adjust & preview** | Open a supported tool (for example, **Stimulus Editor**) in *Single* mode, load an image, and adjust settings (`CIE L*`, `RMS contrast`, spatial frequency, gamma, etc.) with live preview. |
| **2** | **Save to profile** | Click **Save Preset**, enter a name (for example, `Lab_L50_RMS012`), and click **Save**. Parameters are stored locally as JSON. |
| **3** | **Reuse or delete** | Load the preset from the dropdown in later sessions, delete it with the trash button, or export it between profiles and machines. |
| **4** | **Use in Scenario Studio** | Select a compatible step node in **Scenario Studio** and pick the preset under **Step Preset**. The node displays the preset name and writes those exact parameters into the JSON chain. |

<p align="center">
  <img src="docs/media/demo-presets-workflow.gif" alt="Presets workflow from Stimulus Editor to Scenario Studio" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-presets-demo.mp4"><strong>Watch Presets MP4 (1280×800 · H.264 · ~372 KB)</strong></a>
</p>

| Preset Applied to a Scenario Node | Supported Tools & Export |
|---|---|
| <img src="docs/media/08-presets-workflow.png" alt="Preset applied to Stimulus Editor node in Scenario Studio" width="100%" /> | **Supported tools:** `Stimulus Editor`, `Resizer`, `Renamer`, `Visual Analyzer`, `Smart Studio`, `Quality Enhancer (IQE)`, and `AI Classification`.<br/><br/>**Export:** Saved per profile and included in **Settings → ZIP Backup / JSON Export**. |

---

## <img src="ui/public/visuopy-logo.svg" width="22" height="22" align="absmiddle" alt="" /> How to Use Scenario Runner

**Scenario Studio** runs multiple tools in sequence on a folder of images, passing intermediate outputs automatically from one step to the next.

| Step | Action | Result |
|---:|---|---|
| **1** | **Pick folders & add nodes** | Set **Input** and **Output** folders. In **Flow Graph** view, add tools, drag nodes to reorder, or click `+` on a link to insert a step. Toggle **List** view for a compact list layout. |
| **2** | **Configure or attach presets** | Click a node to open **Selected Step Settings**, edit parameters, or attach a saved preset (such as `Lab_L50_RMS012`). |
| **3** | **Check JSON payload** | The right pane displays the exact **Sanitized Step Chain** JSON sent to the backend. |
| **4** | **Validate & Pre-Flight** | Click **Validate Scenario** to check step ordering, parameter types, and AI model status. Clicking **Run Scenario** opens the **Pre-Flight Check** modal with image count, step count, and readiness status. |
| **5** | **Run & inspect output** | Click **Confirm & Run** to execute all steps sequentially with live progress, `stop_on_error` handling, and saved logs/reports in your output folder. |

<p align="center">
  <img src="docs/media/demo-scenario-runner.gif" alt="Scenario Runner workflow from folders to Pre-Flight Check and completion" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-scenario-runner.mp4"><strong>Watch Scenario Runner MP4 (1280×800 · H.264 · ~445 KB)</strong></a>
</p>

| Pre-Flight Check Modal | Tools & Rules |
|---|---|
| <img src="docs/media/09-scenario-preflight.png" alt="Scenario Studio Pre-Flight Check modal" width="100%" /> | **7 supported tools:** `Resizer`, `Renamer`, `Stimulus Editor`, `Visual Analyzer`, `Quality Enhancer (IQE)`, `Smart Studio`, and `AI Classification`.<br/><br/>**Rules:**<br/>• `AI Classification` can only be the final step (because it sorts images into subfolders).<br/>• Missing AI models block execution during pre-flight instead of failing mid-run.<br/>• `stop_on_error` halts the chain immediately on error and leaves intermediate outputs on disk. |

---

## Walkthrough Video & Animations

<p align="center">
  <img src="docs/media/demo-workbench-tour.gif" alt="Animated tour of VisuoPy modules" width="100%" />
</p>

<p align="center">
  <a href="docs/media/visuopy-walkthrough.mp4"><strong>Watch Full Walkthrough MP4 (1280×800 · H.264 · ~1.0 MB)</strong></a>
</p>

### View & Theme Switching

<p align="center">
  <img src="docs/media/demo-live-editing.gif" alt="Switching between Flow Graph, List view, and accent palettes" width="92%" />
</p>

---

## Screenshots

| | |
|---|---|
| <img src="docs/media/02-stimulus-editor.png" alt="Stimulus Editor live split-curtain preview" width="100%" /><br/>**Stimulus Editor:** Split-curtain preview on a synthetic Gabor grid with `CIE L*`, `RMS contrast`, `Gamma`, Butterworth/PPD spatial frequency filters, and 9 vision filters. | <img src="docs/media/03-visual-analyzer.png" alt="Visual Analyzer metrics and spatial layout" width="100%" /><br/>**Visual Analyzer:** 24 deterministic metrics plus optional AI pipelines for scene labeling, emotion, OCR/caption, coordinate layout, grounding, depth, gaze, similarity, and memorability (`CSV`/`XLSX`). |
| <img src="docs/media/04-python-studio.png" alt="Python Studio Fourier Phase Scrambling" width="100%" /><br/>**Python Studio:** Isolated Python runtime running the built-in *Phase Scrambling* template with `matplotlib` radial amplitude plot and table output. | <img src="docs/media/05-vision-calculator.png" alt="Vision Calculator contrast and Gamma LUT curve" width="100%" /><br/>**Vision Calculator:** Michelson/Weber contrast (`cd/m²`), ambient light check (`lux`), PPD / visual angle (`57.3 cm` rule), frame timing / lag test, and Gamma LUT curve. |
| <img src="docs/media/06-model-manager.png" alt="Model Manager with 17 local AI models" width="100%" /><br/>**Model Manager:** Optional Hugging Face & ONNX catalog (17/17 installed view) showing disk usage, target panels, unlocked feature keys, and licenses. | <img src="docs/media/07-theme-studio.png" alt="Theme Studio accent palettes" width="100%" /><br/>**Appearance & Theme:** 6 accent palettes (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray 18%*), 3 surface finishes, corner rounding, icon coloring, and background motion toggles. |

---

## Architecture

The core algorithms and application services have zero Qt dependencies and do not import HTTP or frontend code.

```mermaid
flowchart LR
    subgraph UI["Frontend · ui/ (React 19 + TS + Tailwind v4)"]
        Shell["Tauri v2 / Desktop Window / Browser"]
        Views["16 Panels + Previews + CodeMirror 6"]
        Client["Typed REST + WebSocket Client"]
    end

    subgraph API["API · backend_api/ (FastAPI)"]
        Server["server.py (SPA + REST/WS)"]
        Jobs["JobManager & Progress Stream"]
        Runners["Tool Runners + Python Subprocess Worker"]
    end

    subgraph App["Services · application/"]
        Services["Settings · Profiles · Presets · Scenarios · Model Cache"]
        Contracts["Scenario Payload Schemas"]
    end

    subgraph Core["Core · domain/ & infrastructure/"]
        Domain["Metrics · Spatial Layout · SF/LAB · Morph · Smart Studio · IQE"]
        Catalog["Model Catalog v2 (17 Models + Gate Rules)"]
        Infra["GPU Probes · Display & Lag Estimators"]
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

### Repository Structure

```text
.
├── main.py                      # Entry point (desktop, tauri, web, api)
├── backend_api/                 # FastAPI + WebSocket server, job manager, runners, profiles
├── domain/                      # Qt-free algorithms and model catalog
│   ├── morph/                   # Landmarks, Delaunay triangulation, warping, blending
│   ├── smart_studio/            # BG removal, depth blur (DoF), canvas fit, OpenCV/LaMa inpainting
│   └── use_cases/               # Metrics, spatial_layout, SF/LAB/neuro pipelines, scenario validation, IQE
├── application/                 # UI-agnostic services & contracts
│   ├── contracts/               # Scenario payload schemas
│   └── services/                # Calculator, presets, profiles, scenarios, settings, model cache
├── infrastructure/              # Hardware probes, display/lag estimators, event bus
├── utils/                       # Config manager, JSON safety, HF offline helpers
├── ui/                          # React 19 + TypeScript + Tailwind v4 frontend + Tauri v2 wrapper
│   ├── public/                  # SVG emblem, PWA manifest, multi-res icons
│   ├── src/
│   │   ├── api/                 # Typed REST/WebSocket client
│   │   ├── components/          # Shell, nav rail, logo, icons, canvases, presets
│   │   ├── context/             # Global state, jobs, logs, profiles, preferences
│   │   ├── hooks/               # Reusable React hooks
│   │   ├── i18n/                # Localization (tr / en)
│   │   └── views/               # 16 workbench panels
│   └── src-tauri/               # Tauri v2 desktop shell, icons, sidecar config
├── assets/                      # Application icons (visuopy.ico, visuopy.png)
├── docs/media/                  # Screenshots, GIFs, MP4 walkthroughs, banner
├── scripts/                     # PyInstaller sidecar spec & NSIS build script
├── tests/                       # Backend, algorithm, boundary, and API tests
├── DESIGN.md                    # UI token and layout specification
├── pyrightconfig.json           # Static type-checking config
├── requirements-base.txt        # Shared Python dependencies
├── requirements.txt             # CPU Python profile
└── requirements-gpu-nvidia.txt  # NVIDIA CUDA Python profile
```

---

## Modules (16 Panels)

### Workbench
1. **Scenario Studio:** Multi-step pipeline builder (**Flow Graph** and **List** views), drag-to-reorder nodes, per-step presets, domain validation, pre-flight checks, JSON sharing, and `stop_on_error`.
2. **Python Studio:** Isolated subprocess Python runtime with the `suite.*` SDK, saved Script Library, CodeMirror 6 editor, Console / Figures / Table tabs, and 8 templates (including *Phase Scrambling*, *Visual Clutter / Feature Congestion*, and *Foveal–Peripheral Acuity*).

### Image & Stimuli
3. **Stimulus Editor:** `CIE L*`, `RMS contrast`, gamma, saturation, RGB offsets, blur/sharpen, padding, Butterworth spatial-frequency filters (Mode 0 & physical PPD/cpd), 9 vision filters, sequential pipeline, and split-curtain live preview.
4. **Smart Studio:** Background removal (`BiRefNet` 1024px / `BiRefNet HR` 2048px), depth-guided background blur (`Depth Anything V2`), brush-mask inpainting (`OpenCV Telea/NS`, `LaMa ONNX`), and canvas fitting.
5. **Quality Enhancer (IQE):** Super-resolution, blind denoising, and deblurring/denoising (`PFT-SR`, `Restormer`, `SCUNet`, `SwinIR`) with before/after preview.
6. **Morph Studio:** Static PNG sequences & dynamic MP4/GIF (ping-pong) exports, live α playback preview, paired landmark editor, alignment, and Poisson blending.
7. **Resizer:** Size presets, aspect-ratio lock, rotation angles, and batch format conversion.
8. **Renamer:** Rule-based and Excel/CSV batch renaming, extension filters, template generator, and undo.

### Analysis & AI
9. **Visual Analyzer:** 24 deterministic metrics plus optional AI pipelines (affective, semantic, OCR/caption, coordinate/size layout, open-vocabulary localization, depth/figure–ground, gaze fixation, DINOv2 similarity/clustering, memorability), EXIF orientation, and `CSV`/`XLSX` export.
10. **AI Classification:** Rules builder, Excel sheet/column mapping, `SigLIP 2` zero-shot labels, `RT-DETRv2` detection, dry-run preview, and CSV export.
11. **Hash & Dedup:** Exact (`MD5`/`SHA-256`) and perceptual (`pHash`) duplicate detection with thumbnails and confirmed move/delete actions.
12. **Vision Calculator:** PPD, visual angle (`57.3 cm` rule), eccentricity, frame timing, input lag, 3 s frame-drop test, Michelson/Weber contrast, ambient light check (`lux`), Gamma LUT curve, and exportable history.

### System
13. **Model Manager:** Optional Hugging Face & ONNX catalog (17 models) with per-panel usage, disk size, license notes, and cache deletion.
14. **User Profiles:** Multi-profile switching with optional password protection, notes, run history, and preset/scenario export.
15. **Settings:** Searchable 3-tab settings (*General & Processing*, *Appearance & Behavior*, conflict-checked *Keyboard Shortcuts*), ZIP backup/restore, JSON import/export, and temp cleanup.
16. **About:** Runtime/GPU/ONNX info, clickable data folders, library list, and license summary.

---

## Model Catalog v2 (17 Local AI Models)

All AI models are optional and downloaded only when requested from **Model Manager** or an inline lock pill.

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

> Check each model's Hugging Face card for dataset or redistribution terms before publishing derived weights or datasets.

---

## Localization & Themes

- **Languages:** English (`en`), Turkish (`tr`), switched live from the top bar.
- **Themes:** Dark / Light + High Contrast, **6 accent palettes** (*Cortical V1*, *Purkinje Blue*, *Retinal Green*, *Amber*, *Deep Crimson*, *Neutral Gray 18%*), **3 surface finishes** (*Flat Matte*, *Frosted Glass*, *Liquid Glass*), corner rounding, icon colorization, glow intensity, font scale, density, and background motion toggles.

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

### 3. Run

| Mode | Command | Description |
|---|---|---|
| **Desktop (default)** | `python main.py` | Starts FastAPI + built UI in a desktop window |
| **Desktop Dev (HMR)** | `python main.py --dev` | Starts FastAPI + Vite dev server |
| **Tauri v2** | `python main.py --mode tauri` | Runs the native Rust/Tauri v2 shell |
| **Web Server** | `python main.py --mode web --host 0.0.0.0 --port 8000` | Serves SPA + REST/WebSocket API on one origin |
| **API Only** | `python main.py --mode api --port 8765` | Runs headless FastAPI backend |

Pass `--no-browser` to skip opening a window automatically.

---

## Development & Checks

```bash
# Backend tests
pytest tests

# Static type checking (backend)
pyright domain/use_cases/model_catalog.py backend_api main.py

# Frontend type check & build
npm --prefix ui run typecheck
npm --prefix ui run build
```

---

## References

When publishing studies prepared or analyzed with VisuoPy, cite the specific upstream model and method papers used in your pipeline.

### Local AI Models & Training Datasets

- **SigLIP 2:** Tschannen, M., Gritsenko, A., Wang, X., Naeem, M. F., Alabdulmohsin, I., Parthasarathy, N., Evans, T., Beyer, L., Xia, Y., Mustafa, B., Hénaff, O., Harmsen, J., Steiner, A., & Zhai, X. (2025). *SigLIP 2: Multilingual Vision-Language Encoders with Improved Semantic Understanding, Localization, and Dense Features*. arXiv:2502.14786.
- **RT-DETRv2:** Lv, W., Zhao, Y., Chang, Q., Huang, K., Wang, G., & Liu, Y. (2024). *RT-DETRv2: Improved Baseline with Bag-of-Freebies for Real-Time Detection Transformer*. arXiv:2407.17140.
- **HSEmotion / EmotiEffLib:** Savchenko, A. V. (2022). *HSEmotion: High-speed emotion recognition library*. *Software Impacts*, 14, 100433. doi:10.1016/j.simpa.2022.100433.
- **AffectNet (dataset):** Mollahosseini, A., Hasani, B., & Mahoor, M. H. (2019). *AffectNet: A Database for Facial Expression, Valence, and Arousal Computing in the Wild*. *IEEE Transactions on Affective Computing*, 10(1), 18–31.
- **PerceptCLIP (Emotions & Memorability):** Zalcher, A., Wasserman, N., Beliy, R., Heinimann, O., & Irani, M. (2025). *Don't Judge Before You CLIP: A Unified Approach for Perceptual Tasks*. *Transactions on Machine Learning Research (TMLR)*.
- **LaMem (memorability dataset):** Khosla, A., Raju, A., Torralba, A., & Oliva, A. (2015). *Understanding and Predicting Image Memorability at a Large Scale*. *ICCV 2015*.
- **Florence-2:** Xiao, B., Wu, H., Xu, W., Dai, X., Hu, H., Lu, Y., Zeng, M., Liu, C., & Yuan, L. (2024). *Florence-2: Advancing a Unified Representation for a Variety of Vision Tasks*. *CVPR 2024* (arXiv:2311.06242).
- **Grounding DINO:** Liu, S., Zeng, Z., Ren, T., Li, F., Zhang, H., Yang, J., Jiang, Q., Li, C., Yang, J., Su, H., Zhu, J., & Zhang, L. (2024). *Grounding DINO: Marrying DINO with Grounded Pre-Training for Open-Set Object Detection*. *ECCV 2024* (arXiv:2303.05499).
- **Depth Anything V2:** Yang, L., Kang, B., Huang, Z., Zhao, Z., Xu, X., Feng, J., & Zhao, H. (2024). *Depth Anything V2*. *NeurIPS 2024* (arXiv:2406.09414).
- **DINOv2:** Oquab, M., Darcet, T., Moutakanni, T., Vo, H., Szafraniec, M., Khalidov, V., Fernandez, P., Haziza, D., Massa, F., El-Nouby, A., et al. (2024). *DINOv2: Learning Robust Visual Features without Supervision*. *Transactions on Machine Learning Research (TMLR)* (arXiv:2304.07193).
- **DeepGaze IIE:** Linardos, A., Kümmerer, M., Press, O., & Bethge, M. (2021). *DeepGaze IIE: Calibrated prediction in and out-of-domain for state-of-the-art saliency modeling*. *ICCV 2021*.
- **BiRefNet (General & HR):** Zheng, P., Gao, D., Fan, D.-P., Liu, L., Laaksonen, J., Ouyang, W., & Sebe, N. (2024). *Bilateral Reference for High-Resolution Dichotomous Image Segmentation*. *CAAI Artificial Intelligence Research* (arXiv:2401.03407).
- **LaMa Inpainting:** Suvorov, R., Logacheva, E., Mashikhin, A., Remizova, A., Ashukha, A., Silvestrov, A., Kong, N., Goka, H., Park, K., & Lempitsky, V. (2022). *Resolution-robust Large Mask Inpainting with Fourier Convolutions*. *WACV 2022* (arXiv:2109.07161).
- **PFT-SR:** Long, W., Zhou, X., Zhang, L., & Gu, S. (2025). *Progressive Focused Transformer for Single Image Super-Resolution*. *CVPR 2025*.
- **Restormer:** Zamir, S. W., Arora, A., Khan, S., Hayat, M., Khan, F. S., & Yang, M.-H. (2022). *Restormer: Efficient Transformer for High-Resolution Image Restoration*. *CVPR 2022*.
- **SCUNet:** Zhang, K., Li, Y., Liang, J., Cao, J., Zhang, Y., Tang, H., Fan, D.-P., Timofte, R., & Van Gool, L. (2023). *Practical Blind Denoising via Swin-Conv-UNet and Data Synthesis*. *Machine Intelligence Research*, 20, 822–836.
- **SwinIR:** Liang, J., Cao, J., Sun, G., Zhang, K., Van Gool, L., & Timofte, R. (2021). *SwinIR: Image Restoration Using Swin Transformer*. *ICCVW 2021*.

### Psychophysics & Image-Processing Methods

- **Spatial frequency & 1/f statistics:** Field, D. J. (1987). *Relations between the statistics of natural images and the response properties of cortical cells*. *Journal of the Optical Society of America A*, 4(12), 2379–2394.
- **Band-limited contrast:** Peli, E. (1990). *Contrast in complex images*. *Journal of the Optical Society of America A*, 7(10), 2032–2040.
- **Bottom-up visual saliency:** Itti, L., Koch, C., & Niebur, E. (1998). *A model of saliency-based visual attention for rapid scene analysis*. *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 20(11), 1254–1259.
- **Image colorfulness:** Hasler, D., & Süsstrunk, S. E. (2003). *Measuring colourfulness in natural images*. *Proceedings of SPIE 5007*, 87–95.
- **Fourier phase scrambling:** Oppenheim, A. V., & Lim, J. S. (1981). *The importance of phase in signals*. *Proceedings of the IEEE*, 69(5), 529–541.
- **Visual clutter (Feature Congestion):** Rosenholtz, R., Li, Y., & Nakano, L. (2007). *Measuring visual clutter*. *Journal of Vision*, 7(2):17.
- **Poisson image blending (Morph Studio):** Pérez, P., Gangnet, M., & Blake, A. (2003). *Poisson image editing*. *ACM Transactions on Graphics (SIGGRAPH 2003)*, 22(3), 313–318.
- **Classical inpainting (OpenCV Telea / Navier–Stokes):** Telea, A. (2004). *An image inpainting technique based on the fast marching method*. *Journal of Graphics Tools*, 9(1), 23–34. Bertalmío, M., Bertozzi, A. L., & Sapiro, G. (2001). *Navier-Stokes, fluid dynamics, and image and video inpainting*. *CVPR 2001*.

---

## Packaging

Windows installer scripts (`.exe` / NSIS) live under `scripts/` and `ui/src-tauri/` for release builds.

---

<div align="center">
  <img src="ui/public/visuopy-logo.svg" alt="VisuoPy" width="22" height="22" />
  <br />
  <sub>UI tokens and layout: <a href="DESIGN.md">DESIGN.md</a> · Screenshots use synthetic demo images.</sub>
</div>
