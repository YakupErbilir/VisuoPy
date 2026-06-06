# YERB Suite 3.0 Beta

A modular PySide6 desktop application for advanced image processing, analysis, and batch workflows.

> **Note:** The application UI supports both Turkish and English.

## Features

- **Resizer** — Batch image resizing with multiple output formats
- **Renamer** — Bulk file renaming with undo support and Excel report export
- **Analyzer** — Deep image analysis (metrics, EXIF, color science, ONNX-based detection)
- **Editor** — Visual editor with filters and transformations
- **AI Classification** — Deep-learning image classification via Hugging Face models
- **Hash Finder** — Duplicate detection using perceptual hashing
- **Scenario Engine** — Chain multiple tools into automated workflows
- **Image Quality Enhancer** — Super-resolution and restoration (SwinIR, Restormer, AuraSR)

## Architecture

```
src/
├── panels/              # UI layer (Qt widgets)
├── application/         # Application services (CRUD, config, orchestration)
├── domain/              # Business logic and use cases
│   ├── use_cases/       # Analyzer, Resizer, Editor, IQE, etc.
│   └── morph/           # Image morphing algorithms
├── infrastructure/      # Hardware probes, events, runtime helpers
├── workers/             # QThread-based background workers
├── utils/               # Translations, UI components, design tokens
├── tests/               # Pytest suite
└── docs/                # User guides and architecture docs
```

Layered dependency direction:
**Panel → Application Service → Domain → Infrastructure**

## Installation

### Requirements
- Python 3.11+
- Windows / macOS / Linux

### CPU Setup
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -U pip
pip install -r requirements.txt
```

### Run
```bash
python src/yerb_suite.py
```

### Tests
```bash
pytest tests/
```

### GPU Setup (NVIDIA CUDA)
See `requirements-gpu-nvidia.txt` and `docs/GPU_NVIDIA_SETUP.md` for CUDA-specific dependencies.

## License

Copyright (c) 2025-2026 Yakup Erbilir
