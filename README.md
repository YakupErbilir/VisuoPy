# YERB Suite 3.0 Beta

**A Modular Desktop Powerhouse for Behavioral Research, Cognitive Neuroscience, and Automated Image Processing**

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![PySide6](https://img.shields.io/badge/PySide6-6.6%2B-green)
![Architecture](https://img.shields.io/badge/Clean_Architecture-Enforced-8A2BE2)
![License](https://img.shields.io/badge/license-Proprietary-red)

---

## Overview

YERB Suite is a professional-grade, modular desktop application engineered for researchers and practitioners who demand **heavy-duty batch image processing** without sacrificing UI responsiveness. Built on **PySide6** and architected with strict **Clean Architecture** principles, it seamlessly orchestrates AI-driven classification, automated renaming, Excel report generation, perceptual hashing, image morphing, and super-resolution — all while keeping the interface fluid and non-blocking.

Originally conceived for behavioral research and cognitive neuroscience pipelines, YERB Suite has evolved into a general-purpose image workflow engine that treats the GUI as a thin orchestration layer and delegates all heavy lifting to thread-safe worker pools and domain services.

---

## Key Features

- **Image Quality Enhancer (IQE)** — State-of-the-art super-resolution and restoration via SwinIR, Restormer, and AuraSR. ONNX and TorchScript backends with automatic device selection (CUDA / MPS / CPU).
- **AI Classification** — Deep-learning image classification powered by Hugging Face transformers (SigLIP, BLIP, EMOTIC-style models). Models download on first use; no manual weight management required.
- **Resizer** — Batch image resizing with multi-format output, aspect-ratio preservation, and smart folder traversal.
- **Renamer** — Bulk file renaming with regex rules, undo support, and automatic Excel report generation — offloaded to `QThreadPool` so the UI never freezes.
- **Hash Finder** — Duplicate detection using perceptual hashing (pHash) with exportable match reports.
- **Scenario Engine** — Chain multiple tools into reusable, automated workflows (e.g., "Resize → Analyze → Rename → Export Report") with cancellable, signal-driven execution.
- **Image Morphing** — Static and dynamic morphing between image pairs with configurable easing curves.
- **Visual Editor** — Interactive editor with filters, EXIF orientation correction, and lossless save paths.
- **Bilingual UI** — Full Turkish and English localization with runtime language switching.

---

## Architecture

YERB Suite enforces a strict **Clean Architecture** with unidirectional dependencies:

```
Panel (UI) → Application Service → Domain (Use Cases) → Infrastructure
```

### Why this matters
- **Thread Safety** — Every background operation runs through `QThread` or `QThreadPool`. Workers communicate with the GUI exclusively via `Signal/Slot` — zero direct widget mutation from non-UI threads.
- **Zero Silent Failures** — All exception paths are logged with `logging.getLogger(__name__)`. There are no `except: pass` anti-patterns hiding runtime errors.
- **Domain-Driven Design** — Business logic lives in `domain/use_cases/` and knows nothing about Qt. UI panels are thin controllers that invoke application services and react to signals.
- **Extensibility** — Adding a new tool means creating a domain service, an application wrapper, a worker, and a panel — each with a single, well-defined responsibility.

---

## Directory Structure

```
psych-image-suite/
├── .gitignore
├── README.md
├── requirements.txt
├── requirements-base.txt
├── requirements-gpu-nvidia.txt
├── yerb_suite.py              # Application entry point (MainWindow)
├── nav_rail.py                # Left navigation rail component
│
├── application/               # Application services (CRUD, config, orchestration)
│   ├── services/
│   └── validators/
│
├── domain/                    # Business logic and use cases
│   ├── use_cases/
│   │   ├── analyzer_metrics.py
│   │   ├── analysis_model_loader.py
│   │   ├── editor_io.py
│   │   ├── image_quality_enhancer/
│   │   ├── renamer_report_export.py
│   │   └── vision_semantic/
│   └── morph/                 # Image morphing algorithms
│
├── infrastructure/            # Hardware probes, events, runtime helpers
│   ├── data/
│   ├── events/
│   ├── hardware/
│   ├── processing/
│   └── runtime/
│
├── panels/                    # UI layer (Qt widgets)
│   ├── home_panel.py
│   ├── analyzer_panel.py
│   ├── renamer_panel.py
│   ├── resizer_panel.py
│   ├── editor_panel.py
│   ├── hash_panel.py
│   ├── settings_panel.py
│   └── about_panel.py
│
├── workers/                   # QThread-based background workers
│   ├── rename_worker.py
│   ├── analysis_worker.py
│   ├── scenario_runner.py
│   ├── batch_morph_worker.py
│   └── ...
│
├── utils/                     # Translations, UI components, design tokens
│   ├── translations.py
│   ├── ui_components.py
│   ├── design_tokens.py
│   └── motion_profile.py
│
├── tools/                     # CLI utilities and contrast checker
│   └── check_contrast.py
│
├── scripts/                   # Build and utility scripts
├── assets/                    # Fonts, icons, themes
├── resources/                 # Qt resource files
├── models/                    # ONNX / PyTorch model storage (user-managed)
├── build/                     # PyInstaller build artifacts
└── dist/                      # Distribution outputs
```

---

## Installation & Setup

### Requirements
- Python 3.11+
- Windows 10+ / macOS 12+ / Linux (Ubuntu 22.04+)

### 1. Clone the repository
```bash
git clone https://github.com/YakupErbilir/psych-image-suite.git
cd psych-image-suite
```

### 2. Create a virtual environment
```bash
python -m venv .venv
```

**Windows:**
```bash
.venv\Scripts\activate
```

**macOS / Linux:**
```bash
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -U pip
pip install -r requirements.txt
```

> **GPU Users:** For NVIDIA CUDA acceleration, install the GPU-specific dependencies listed in `requirements-gpu-nvidia.txt`.

### 4. Launch the application
```bash
python yerb_suite.py
```

---

## License

Copyright (c) 2025–2026 Yakup Erbilir. All rights reserved.
