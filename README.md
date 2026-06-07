# YERB Suite 3.0 Beta

**Automate and Standardize Visual Stimuli Preparation for Behavioral Research & Computer Vision**

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![PySide6](https://img.shields.io/badge/PySide6-6.6%2B-green)
![Open Science](https://img.shields.io/badge/Open_Science-Ready-8A2BE2)
![License](https://img.shields.io/badge/license-Proprietary-red)

---

## Overview

YERB Suite is a professional-grade desktop application designed for **cognitive neuroscientists, psychologists, and AI researchers** who need to prepare, process, and analyze large visual stimulus datasets with precision and speed. Whether you are standardizing images for an EEG experiment, generating morph continua for emotion research, or auto-tagging thousands of stimuli with semantic labels, YERB Suite automates the entire pipeline.

The suite treats your workflow as a first-class citizen: every operation — from contrast equalization to AI-powered classification — can be batched, queued, and executed in the background while you continue configuring the next experiment. No frozen screens. No manual repetition. Just reproducible, publication-ready datasets.

---

## The Core Engines

### Scenario Runner System

At the heart of YERB Suite lies the **Scenario Runner**, a powerful batch-pipeline engine that lets you chain multiple tools into a single automated workflow. Instead of manually resizing, filtering, analyzing, and exporting images one by one, you define a scenario once and let the suite execute it across your entire dataset.

**Example workflow:**
```
Resize to 1024×1024 → Apply Butterworth low-pass filter → Calculate RMS contrast → Rename with study ID → Export Excel report
```

The runner processes files asynchronously in the background, so the interface remains fully responsive even when handling thousands of images. You can monitor progress, cancel operations, and review logs — all without interrupting your experimental design work.

### Preset System

**Reproducibility is the backbone of credible science.** YERB Suite's Preset System allows you to save every parameter configuration — filter cutoffs, contrast targets, resize dimensions, AI model selections — as a named preset file. Share these presets with collaborators, archive them alongside your publications, or reload them months later to recreate the exact same stimulus conditions.

This eliminates the common source of error where "I think I used a 0.5 cpd cutoff" becomes a guessing game. With presets, your methodology is documented, portable, and perfectly replicable.

---

## Comprehensive Panel Guide

### Analyzer

The **Analyzer** panel extracts quantitative physical and perceptual metrics from your stimulus images to ensure they meet the rigorous standards of psychophysical and neuroimaging studies.

**What it does:**
- Computes **spatial frequency spectra** (FFT-based power analysis)
- Calculates **Michelson contrast**, **RMS contrast**, and **Weber contrast**
- Measures **relative luminance** and **CIELAB color coordinates**
- Extracts **EXIF metadata** and **physical size metrics**
- Exports results to **Excel** for easy inclusion in methodology sections

**Why it matters:** When publishing visual perception research, reviewers expect precise stimulus specifications. The Analyzer gives you the numbers you need — in the units reviewers understand.

---

### Editor

The **Editor** panel applies precise, batch-calibrated image transformations for stimulus standardization. Every filter is implemented with scientific accuracy and configurable physical parameters.

**What it does:**
- **Butterworth filters** (low-pass, high-pass, band-pass) with configurable order and cutoff in Cycles Per Degree (CPD)
- **Gaussian blur** with sigma control in degrees of visual angle
- **Luminance normalization** (mean and RMS contrast matching across your entire stimulus set)
- **Gamma correction** for linearizing monitor output
- **Grayscale conversion** with BT.601 luminance weights
- **Canvas padding** to standardize dimensions for EEG/PsychoPy presentation

**Why it matters:** Low-level visual properties (spatial frequency, contrast, luminance) are confounding variables in almost every vision experiment. The Editor lets you neutralize them systematically, ensuring that behavioral differences reflect cognitive processes — not uncontrolled image artifacts.

---

### Morph

The **Morph** panel creates smooth, controlled transitions between image pairs — an essential technique for generating gradient stimuli in emotion research, identity studies, and the Uncanny Valley.

**What it does:**
- **Landmark-based morphing** with Delaunay triangulation and affine warping
- **Static morphs** for creating discrete stimulus levels (e.g., 0%, 25%, 50%, 75%, 100% blend)
- **Dynamic morph sequences** for video-based stimulus generation
- **Easing curve control** (linear, ease-in, ease-out) for naturalistic transitions

**Why it matters:** Morph continua are the gold standard for studying categorical perception, emotional ambiguity, and prototype effects. YERB Suite handles the geometric warping and color blending automatically, so you can focus on experimental design rather than manual Photoshop labor.

---

### AI Classification

The **AI Classification** panel leverages state-of-the-art computer vision models to automatically tag, categorize, and extract semantic features from large stimulus datasets — turning hours of manual annotation into minutes of automated processing.

**What it does:**
- **Object detection** with YOLOv8 (locates and labels entities in scenes)
- **Image captioning** with BLIP (generates natural-language descriptions)
- **Zero-shot classification** with CLIP/SigLIP (classifies images into researcher-defined categories without training)
- **Emotion recognition** with EMOTIC-style models (extracts valence, arousal, dominance)
- **Batch inference** across entire folders with exportable CSV/Excel reports

**Why it matters:** When your stimulus set contains thousands of images, manual coding is impractical and prone to rater bias. AI Classification provides fast, consistent, and scalable semantic annotation — perfect for norming studies, content analysis, and dataset curation.

---

### Image Quality Enhancer (IQE)

The **Image Quality Enhancer** restores and upscales degraded or low-resolution images, ensuring that every stimulus in your dataset meets minimum quality standards.

**What it does:**
- **Super-resolution** with SwinIR, Restormer, and AuraSR (up to 4× upscaling)
- **Noise reduction** and artifact removal
- **Automatic device selection** (CUDA GPU, Apple Silicon, or CPU)
- **Lossless PNG output** to preserve restoration fidelity

**Why it matters:** Legacy datasets, web-scraped images, and archival materials often suffer from compression artifacts or insufficient resolution. IQE rescues these stimuli so they can be used in modern high-resolution displays without compromising your study's visual integrity.

---

### Renamer & Resizer

The **Renamer** and **Resizer** panels handle the essential but tedious workflow tasks that precede every experiment: standardizing filenames and dimensions.

**Renamer:**
- Batch rename with regex rules, counters, and study prefixes
- **Undo support** (accidentally renamed 5,000 files? One click restores the originals)
- **Excel report export** documenting every original → new filename mapping

**Resizer:**
- Batch resize with aspect-ratio preservation or forced dimensions
- Smart folder traversal (maintains directory hierarchy)
- Multiple output formats (PNG, JPEG, TIFF, BMP)
- **Padding and cropping** to exact target dimensions

**Why it matters:** EEG systems like BrainVision and presentation software like PsychoPy require strict filename conventions and uniform image dimensions. Renamer & Resizer ensure your dataset is experiment-ready before you even open your stimulation software.

---

### Hash & Calculator

**Hash Finder:**
- Detects **duplicate and near-duplicate images** using perceptual hashing (pHash)
- Exports match reports for dataset deduplication
- Ensures stimulus uniqueness in within-subject designs

**Calculator:**
- Converts physical measurements to visual angles (degrees)
- Computes **pixels-per-degree (PPD)** for your specific monitor setup
- Calculates **eccentricity** from fixation point for parafoveal stimulus placement

**Why it matters:** Duplicate stimuli can inflate statistical power artifactually. Perceptual hashing catches duplicates that file-size checks miss. The Calculator ensures your stimuli are positioned at the exact retinal eccentricity your methodology specifies.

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

## Directory Structure

```
psych-image-suite/
├── .gitignore
├── README.md
├── requirements.txt
├── requirements-base.txt
├── requirements-gpu-nvidia.txt
├── yerb_suite.py              # Application entry point
├── nav_rail.py                # Navigation component
│
├── application/               # Application services & orchestration
│   ├── services/
│   └── validators/
│
├── domain/                    # Core business logic & algorithms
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
├── panels/                    # UI panels (Analyzer, Editor, Morph, etc.)
│   ├── home_panel.py
│   ├── analyzer_panel.py
│   ├── renamer_panel.py
│   ├── resizer_panel.py
│   ├── editor_panel.py
│   ├── hash_panel.py
│   ├── settings_panel.py
│   └── about_panel.py
│
├── workers/                   # Background processing workers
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
├── tools/                     # CLI utilities & contrast checker
│   └── check_contrast.py
│
├── scripts/                   # Build & utility scripts
├── assets/                    # Fonts, icons, themes
├── resources/                 # Qt resource files
├── models/                    # ONNX / PyTorch model storage (user-managed)
├── build/                     # PyInstaller build artifacts
└── dist/                      # Distribution outputs
```

---

## License

Copyright (c) 2025–2026 Yakup Erbilir. All rights reserved.
