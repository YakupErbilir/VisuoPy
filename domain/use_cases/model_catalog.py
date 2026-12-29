"""Single-source AI model catalog, artifact verification, and feature gating.

Pure domain module (zero Qt imports, zero ``application/`` imports).
Model Catalog v2 (Phase 1): 13 permissive (MIT / Apache-2.0 / BSD) local models
with Turkish/English descriptions, panel/feature mappings, approximate download
sizes, and optional direct-URL artifact support.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from domain.use_cases.model_cache_paths import model_cache_dir_for
from utils.config_manager import (
    default_vision_deepgaze_hf_id,
    default_vision_depth_anything_hf_id,
    default_vision_dinov2_hf_id,
    default_vision_emotic_hf_id,
    default_vision_florence2_hf_id,
    default_vision_grounding_dino_hf_id,
    default_vision_iqe_pftsr_hf_id,
    default_vision_iqe_restormer_hf_id,
    default_vision_iqe_scunet_hf_id,
    default_vision_iqe_swinir_hf_id,
    default_vision_memorability_hf_id,
    default_vision_perceptclip_hf_id,
    default_vision_rtdetr_hf_id,
    default_vision_siglip_hf_id,
    default_vision_studio_birefnet_hf_id,
    default_vision_studio_birefnet_hr_hf_id,
    default_vision_studio_lama_hf_id,
)

_WEIGHT_SUFFIXES: tuple[str, ...] = (
    ".onnx",
    ".safetensors",
    ".bin",
    ".pth",
    ".pt",
    ".ckpt",
)
_METADATA_SUFFIXES: frozenset[str] = frozenset(
    {".json", ".txt", ".md", ".lock", ".yaml", ".yml", ".gitignore", ".gitattributes"}
)
_MIN_ARTIFACT_BYTES = 1024

_HSEMOTION_ONNX_URL = (
    "https://raw.githubusercontent.com/sb-ai-lab/EmotiEffLib/main/"
    "models/affectnet_emotions/onnx/enet_b0_8_va_mtl.onnx"
)
_HSEMOTION_ONNX_FILENAME = "enet_b0_8_va_mtl.onnx"


@dataclass(frozen=True)
class ModelCatalogEntry:
    key: str
    model_id: str
    display_name: str
    category: str  # "analysis" | "smart_studio" | "iqe"
    used_in_panels: tuple[str, ...]
    used_in_features: tuple[str, ...]
    purpose_tr: str
    purpose_en: str
    approx_size_mb: int
    license: str
    commercial_ok: bool
    recommended: bool = False
    shared_repo_note_tr: str = ""
    shared_repo_note_en: str = ""
    direct_url: str = ""
    direct_filename: str = ""
    download_kind: str = "hf"  # "hf" | "direct_url" | "deepgaze_iie"


# Feature-level gating map: feature_id -> required model keys (ALL required unless
# explicitly marked as any-of in _FEATURE_ANY_MODEL_MAP).
_FEATURE_PANEL_MAP: dict[str, str] = {
    "analyzer.emotion_emotic": "analyzer",
    "analyzer.emotion_perceptclip": "analyzer",
    "analyzer.scene_siglip": "analyzer",
    "analyzer.caption_florence2": "analyzer",
    "analyzer.ocr_florence2": "analyzer",
    "analyzer.spatial_florence2": "analyzer",
    "analyzer.spatial_grounding_dino": "analyzer",
    "analyzer.depth_anything_v2": "analyzer",
    "analyzer.similarity_dinov2": "analyzer",
    "analyzer.saliency_deepgaze": "analyzer",
    "analyzer.memorability_perceptclip": "analyzer",
    "analyzer.object_detection": "analyzer",
    "ai_classification.method_ai": "ai_classification",
    "ai_classification.object_detection": "ai_classification",
    "smart_studio.bg_remove_birefnet": "smart_studio",
    "smart_studio.bg_remove_birefnet_hr": "smart_studio",
    "smart_studio.bg_remove": "smart_studio",
    "smart_studio.depth_blur": "smart_studio",
    "smart_studio.inpaint_lama": "smart_studio",
    "image_quality_enhancer.pft_sr": "image_quality_enhancer",
    "image_quality_enhancer.restormer": "image_quality_enhancer",
    "image_quality_enhancer.scunet": "image_quality_enhancer",
    "image_quality_enhancer.swinir": "image_quality_enhancer",
}

_FEATURE_ALL_MODEL_MAP: dict[str, tuple[str, ...]] = {
    "analyzer.emotion_emotic": ("emotic",),
    "analyzer.emotion_perceptclip": ("perceptclip",),
    "analyzer.scene_siglip": ("siglip",),
    "analyzer.caption_florence2": ("florence2",),
    "analyzer.ocr_florence2": ("florence2",),
    "analyzer.spatial_florence2": ("florence2",),
    "analyzer.spatial_grounding_dino": ("grounding_dino",),
    "analyzer.depth_anything_v2": ("depth_anything_v2",),
    "analyzer.similarity_dinov2": ("dinov2",),
    "analyzer.saliency_deepgaze": ("deepgaze_iie",),
    "analyzer.memorability_perceptclip": ("perceptclip_memorability",),
    "analyzer.object_detection": ("rtdetr",),
    "ai_classification.method_ai": ("siglip",),
    "ai_classification.object_detection": ("rtdetr",),
    "smart_studio.bg_remove_birefnet": ("birefnet_general",),
    "smart_studio.bg_remove_birefnet_hr": ("birefnet_hr",),
    "smart_studio.depth_blur": ("depth_anything_v2",),
    "smart_studio.inpaint_lama": ("lama_ai",),
    "image_quality_enhancer.pft_sr": ("pft_sr",),
    "image_quality_enhancer.restormer": ("restormer",),
    "image_quality_enhancer.scunet": ("scunet",),
    "image_quality_enhancer.swinir": ("swinir",),
}

# Features satisfied when ANY listed model is installed (e.g. generic BG removal).
_FEATURE_ANY_MODEL_MAP: dict[str, tuple[str, ...]] = {
    "smart_studio.bg_remove": ("birefnet_general", "birefnet_hr"),
}

# Backward-compatibility aliases so older saved scenarios still gate cleanly.
_LEGACY_FEATURE_ALIASES: dict[str, str] = {
    "analyzer.caption_blip": "analyzer.caption_florence2",
    "image_quality_enhancer.fftformer": "image_quality_enhancer.restormer",
}


def list_model_catalog() -> list[ModelCatalogEntry]:
    """Return all 17 permissive local AI models with resolved repo IDs."""
    return [
        # ── Analysis, Affective, Spatial & Perception AI (10) ───────────────
        ModelCatalogEntry(
            key="siglip",
            model_id=default_vision_siglip_hf_id(),
            display_name="SigLIP 2 Base (Patch16-224)",
            category="analysis",
            used_in_panels=("analyzer", "ai_classification"),
            used_in_features=("analyzer.scene_siglip", "ai_classification.method_ai"),
            purpose_tr=(
                "SigLIP 2 ile sıfır-örnekli sahne etiketi skorlaması, YZ klasör "
                "sınıflandırması ve sürekli Valence / Arousal / Dominance tahmini yapar."
            ),
            purpose_en=(
                "Zero-shot scene labeling, AI folder classification, and continuous "
                "Valence / Arousal / Dominance estimation using SigLIP 2."
            ),
            approx_size_mb=820,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="rtdetr",
            model_id=default_vision_rtdetr_hf_id(),
            display_name="RT-DETRv2 R50vd (COCO)",
            category="analysis",
            used_in_panels=("analyzer", "ai_classification"),
            used_in_features=(
                "analyzer.object_detection",
                "ai_classification.object_detection",
            ),
            purpose_tr=(
                "Hızlı 80-sınıf COCO nesne tespiti yapar; her nesne için koordinat "
                "kutusu, 3×3 bölge ve görsel alan (%) metriklerini çıkarır."
            ),
            purpose_en=(
                "Fast 80-class COCO object detection reporting bounding-box coordinates, "
                "3×3 screen region, and area coverage (%) metrics."
            ),
            approx_size_mb=175,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="emotic",
            model_id=default_vision_emotic_hf_id(),
            display_name="HSEmotion AffectNet-8 + V/A (ONNX)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.emotion_emotic",),
            purpose_tr=(
                "AffectNet üzerinde eğitilmiş hafif ONNX modeli: 8 temel yüz ifadesi "
                "ve doğrudan sinirsel sürekli Valence / Arousal regresyonu üretir."
            ),
            purpose_en=(
                "Lightweight AffectNet-trained ONNX model producing 8 discrete facial "
                "emotions plus direct continuous neural Valence / Arousal regression."
            ),
            approx_size_mb=16,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
            direct_url=_HSEMOTION_ONNX_URL,
            direct_filename=_HSEMOTION_ONNX_FILENAME,
            download_kind="direct_url",
        ),
        ModelCatalogEntry(
            key="perceptclip",
            model_id=default_vision_perceptclip_hf_id(),
            display_name="PerceptCLIP Emotions",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.emotion_perceptclip",),
            purpose_tr=(
                "İzole yüz ifadelerinin ötesinde, tüm sahne ve uyaranın uyandırdığı "
                "algısal duygu tonunu (valence/arousal bağlamında) tahmin eder."
            ),
            purpose_en=(
                "Estimates perceived affective tone across entire scenes and stimuli "
                "beyond isolated facial expressions."
            ),
            approx_size_mb=610,
            license="MIT / Check Model Card",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="florence2",
            model_id=default_vision_florence2_hf_id(),
            display_name="Florence-2 Base (Caption + OCR + Bölge)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=(
                "analyzer.caption_florence2",
                "analyzer.ocr_florence2",
                "analyzer.spatial_florence2",
            ),
            purpose_tr=(
                "Tek modelle ayrıntılı görsel açıklaması (caption), metin/filigran tespiti "
                "(OCR) ve koordinat düzleminde nesne/bölge konum ve boyut analizi yapar."
            ),
            purpose_en=(
                "Unified lightweight vision model for detailed scene captioning, OCR "
                "text/watermark detection, and coordinate-plane object/region sizing."
            ),
            approx_size_mb=460,
            license="MIT",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="grounding_dino",
            model_id=default_vision_grounding_dino_hf_id(),
            display_name="Grounding DINO Tiny (Serbest Sorgulu Konum)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.spatial_grounding_dino",),
            purpose_tr=(
                "Araştırmacının yazdığı serbest metin hedeflerini görselde bularak "
                "kalibreli güven skoru, koordinat, bölge ve boyut (%) bilgisi çıkarır."
            ),
            purpose_en=(
                "Open-vocabulary object localization from custom text prompts with "
                "calibrated confidence, bounding-box coordinates, region, and area (%)."
            ),
            approx_size_mb=690,
            license="Apache-2.0",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="depth_anything_v2",
            model_id=default_vision_depth_anything_hf_id(),
            display_name="Depth Anything V2 Small (Derinlik & Şekil-Zemin)",
            category="analysis",
            used_in_panels=("analyzer", "smart_studio"),
            used_in_features=("analyzer.depth_anything_v2", "smart_studio.depth_blur"),
            purpose_tr=(
                "Tek görselden monoküler derinlik haritası çıkarır; şekil-zemin "
                "ayrışma metrikleri üretir ve Akıllı Stüdyo'da derinliğe göre arka "
                "plan bulanıklaştırmayı (alan derinliği) açar."
            ),
            purpose_en=(
                "Monocular relative depth estimation for figure-ground separation "
                "metrics and depth-guided background blur (DoF) in Smart Studio."
            ),
            approx_size_mb=99,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="dinov2",
            model_id=default_vision_dinov2_hf_id(),
            display_name="DINOv2 Small (Benzerlik & Kümeleme)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.similarity_dinov2",),
            purpose_tr=(
                "384 boyutlu görsel gömme vektörleri üreterek uyaran seti içi benzerlik "
                "matrisi, en yakın komşu, tipiklik ve otomatik kümeleme çıkarır."
            ),
            purpose_en=(
                "Extracts 384-D self-supervised visual embeddings for stimulus "
                "similarity matrices, nearest-neighbor checks, and clustering."
            ),
            approx_size_mb=88,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="deepgaze_iie",
            model_id=default_vision_deepgaze_hf_id(),
            display_name="DeepGaze IIE (İnsan Bakış / Fiksasyon)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.saliency_deepgaze",),
            purpose_tr=(
                "Klasik Itti–Koch haritasının yanında sinirsel insan bakış yoğunluğu "
                "(fiksasyon) tahmini, entropi ve merkez kütle metrikleri üretir."
            ),
            purpose_en=(
                "Predicts neural human gaze fixation density maps, entropy, and "
                "center-mass statistics alongside classic Itti–Koch saliency."
            ),
            approx_size_mb=380,
            license="MIT",
            commercial_ok=True,
            download_kind="deepgaze_iie",
        ),
        ModelCatalogEntry(
            key="perceptclip_memorability",
            model_id=default_vision_memorability_hf_id(),
            display_name="PerceptCLIP Memorability (Hatırlanabilirlik)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.memorability_perceptclip",),
            purpose_tr=(
                "LaMem üzerinde eğitilmiş CLIP-LoRA modeliyle her uyaranın insan "
                "belleğinde kalma olasılığını (0–1) ve düzeyini tahmin eder."
            ),
            purpose_en=(
                "LaMem-trained CLIP-LoRA predictor estimating image visual "
                "memorability scores (0–1) for stimulus norming."
            ),
            approx_size_mb=610,
            license="MIT / Check Model Card",
            commercial_ok=True,
        ),
        # ── Smart Studio (3) ────────────────────────────────────────────────
        ModelCatalogEntry(
            key="birefnet_general",
            model_id=default_vision_studio_birefnet_hf_id(),
            display_name="BiRefNet General (1024px)",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_birefnet"),
            purpose_tr=(
                "Yüksek doğruluklu ön plan/arka plan ayrımı yapar; ince kenar ve "
                "karmaşık uyaran siluetleri için önerilen açık kaynak (MIT) modeldir."
            ),
            purpose_en=(
                "High-accuracy dichotomous foreground segmentation; recommended MIT "
                "model for clean edges and complex stimulus silhouettes."
            ),
            approx_size_mb=440,
            license="MIT",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="birefnet_hr",
            model_id=default_vision_studio_birefnet_hr_hf_id(),
            display_name="BiRefNet HR (2048px)",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_birefnet_hr"),
            purpose_tr=(
                "2048px yüksek çözünürlüklü arka plan ayırma; çok ince saç, tüy ve "
                "detaylı uyaran kenarları için uygundur."
            ),
            purpose_en=(
                "2048px high-resolution background removal suited for fine hair, fur, "
                "and intricate stimulus edges."
            ),
            approx_size_mb=440,
            license="MIT",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="lama_ai",
            model_id=default_vision_studio_lama_hf_id(),
            display_name="LaMa Inpainting (ONNX)",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.inpaint_lama",),
            purpose_tr=(
                "Maskelenen nesne, filigran veya metin bölgelerini çevresel dokuyla "
                "doldurarak siler (Sihirli Silgi / Inpainting)."
            ),
            purpose_en=(
                "Removes masked objects, watermarks, or text regions by synthesizing "
                "contextually consistent surrounding texture."
            ),
            approx_size_mb=205,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        # ── Image Quality Enhancer / IQE (4) ────────────────────────────────
        ModelCatalogEntry(
            key="pft_sr",
            model_id=default_vision_iqe_pftsr_hf_id(),
            display_name="PFT-SR (Super-Resolution)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.pft_sr",),
            purpose_tr=(
                "Progressive Feature Transformation tabanlı yüksek sadakatli çözünürlük "
                "artırma (halüsinasyonsuz super-resolution) modelidir."
            ),
            purpose_en=(
                "Progressive Feature Transformation super-resolution model for faithful, "
                "non-hallucinating stimulus upscaling."
            ),
            approx_size_mb=220,
            license="Apache-2.0 / Check Model Card",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="restormer",
            model_id=default_vision_iqe_restormer_hf_id(),
            display_name="Restormer (Denoise / Deblur)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.restormer",),
            purpose_tr=(
                "Transformer tabanlı birleşik görsel restorasyon modeli; görev seçiciyle "
                "hem gürültü giderme (denoise) hem bulanıklık giderme (deblur) yapar."
            ),
            purpose_en=(
                "Unified Transformer image restoration supporting both denoising and "
                "defocus/motion deblurring via task selector."
            ),
            approx_size_mb=105,
            license="MIT",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="scunet",
            model_id=default_vision_iqe_scunet_hf_id(),
            display_name="SCUNet (Blind Denoise)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.scunet",),
            purpose_tr=(
                "Bilinmeyen gürültü profillerini (sensör/JPEG gürültüsü) detayları "
                "koruyarak temizler."
            ),
            purpose_en=(
                "Blind denoising for sensor and compression noise while preserving "
                "structural image detail."
            ),
            approx_size_mb=72,
            license="Apache-2.0",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="swinir",
            model_id=default_vision_iqe_swinir_hf_id(),
            display_name="SwinIR (Image Restoration)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.swinir",),
            purpose_tr=(
                "Swin Transformer mimarisiyle JPEG bloklama temizliği, gürültü giderme "
                "ve çözünürlük iyileştirme sağlar."
            ),
            purpose_en=(
                "Swin Transformer restoration model for artifact removal, denoising, "
                "and detail enhancement."
            ),
            approx_size_mb=95,
            license="Apache-2.0",
            commercial_ok=True,
        ),
    ]


def get_model_entry(key: str) -> ModelCatalogEntry | None:
    """Look up a catalog entry by its canonical key."""
    norm = (key or "").strip().lower()
    for entry in list_model_catalog():
        if entry.key.lower() == norm:
            return entry
    return None


def get_direct_url_for_model_id(model_id: str) -> tuple[str, str] | None:
    """Return ``(direct_url, filename)`` when ``model_id`` downloads from a direct HTTPS URL."""
    target = (model_id or "").strip()
    if not target:
        return None
    for entry in list_model_catalog():
        if entry.model_id == target and entry.direct_url and entry.direct_filename:
            return (entry.direct_url, entry.direct_filename)
    return None


def get_download_spec_for_model_id(model_id: str) -> dict[str, str] | None:
    """Return download strategy metadata for ``model_id``."""
    target = (model_id or "").strip()
    if not target:
        return None
    for entry in list_model_catalog():
        if entry.model_id == target:
            return {
                "download_kind": entry.download_kind or "hf",
                "direct_url": entry.direct_url,
                "direct_filename": entry.direct_filename,
            }
    return None


def _has_valid_model_artifacts(model_dir: Path) -> bool:
    """Return True only when ``model_dir`` contains at least one valid weight artifact.

    Rejects empty directories, lock-only partial downloads, and tiny metadata files
    so locked UI gates never falsely report an incomplete download as ready.
    """
    if not model_dir.is_dir():
        return False

    try:
        for p in model_dir.rglob("*"):
            if not p.is_file():
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size <= _MIN_ARTIFACT_BYTES:
                continue
            suffix = p.suffix.lower()
            if suffix in _WEIGHT_SUFFIXES:
                return True
            if "snapshots" in p.parts and suffix not in _METADATA_SUFFIXES:
                return True
    except OSError:
        return False
    return False


def _dir_size_and_updated(model_dir: Path) -> tuple[int, str]:
    if not model_dir.is_dir():
        return 0, "-"
    total = 0
    latest_ts = 0.0
    try:
        for p in model_dir.rglob("*"):
            if p.is_file():
                try:
                    st = p.stat()
                    total += st.st_size
                    if st.st_mtime > latest_ts:
                        latest_ts = st.st_mtime
                except OSError:
                    continue
        if latest_ts <= 0:
            latest_ts = model_dir.stat().st_mtime
    except OSError:
        pass
    updated = (
        datetime.fromtimestamp(latest_ts).strftime("%Y-%m-%d %H:%M:%S")
        if latest_ts > 0
        else "-"
    )
    return total, updated


def _format_bytes(n: int) -> str:
    value = float(max(0, n))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{int(value)} B"


def _entry_status_dict(
    entry: ModelCatalogEntry,
    *,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    model_dir = model_cache_dir_for(entry.model_id, cache_dir=cache_dir)
    installed = _has_valid_model_artifacts(model_dir)
    size_bytes, updated_at = _dir_size_and_updated(model_dir)
    data = asdict(entry)
    data["used_in_panels"] = list(entry.used_in_panels)
    data["used_in_features"] = list(entry.used_in_features)
    data.update(
        {
            "installed": installed,
            "cache_dir": str(model_dir),
            "size_bytes": size_bytes,
            "size_human": _format_bytes(size_bytes),
            "updated_at": updated_at,
        }
    )
    return data


def get_model_catalog_with_status(
    *,
    cache_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return every catalog model enriched with real local cache status."""
    return [
        _entry_status_dict(entry, cache_dir=cache_dir)
        for entry in list_model_catalog()
    ]


def check_feature_model_readiness(
    feature_id: str,
    *,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Check whether a specific panel feature has its required model(s) ready.

    Non-AI features (not present in the gating maps) always return
    ``requires_model=False, ready=True``.
    """
    raw_fid = (feature_id or "").strip()
    fid = _LEGACY_FEATURE_ALIASES.get(raw_fid, raw_fid)
    panel_key = _FEATURE_PANEL_MAP.get(fid, fid.split(".")[0] if "." in fid else "")

    status_by_key = {
        item["key"]: item
        for item in get_model_catalog_with_status(cache_dir=cache_dir)
    }

    if fid in _FEATURE_ANY_MODEL_MAP:
        req_keys = list(_FEATURE_ANY_MODEL_MAP[fid])
        installed_keys = [k for k in req_keys if status_by_key.get(k, {}).get("installed")]
        missing_keys = [k for k in req_keys if k not in installed_keys]
        return {
            "feature_id": raw_fid,
            "panel_key": panel_key,
            "requires_model": True,
            "match_mode": "any",
            "ready": len(installed_keys) > 0,
            "required_models": req_keys,
            "installed_models": installed_keys,
            "missing_models": missing_keys,
        }

    if fid in _FEATURE_ALL_MODEL_MAP:
        req_keys = list(_FEATURE_ALL_MODEL_MAP[fid])
        installed_keys = [k for k in req_keys if status_by_key.get(k, {}).get("installed")]
        missing_keys = [k for k in req_keys if k not in installed_keys]
        return {
            "feature_id": raw_fid,
            "panel_key": panel_key,
            "requires_model": True,
            "match_mode": "all",
            "ready": len(missing_keys) == 0,
            "required_models": req_keys,
            "installed_models": installed_keys,
            "missing_models": missing_keys,
        }

    return {
        "feature_id": raw_fid,
        "panel_key": panel_key,
        "requires_model": False,
        "match_mode": "none",
        "ready": True,
        "required_models": [],
        "installed_models": [],
        "missing_models": [],
    }


def get_panel_model_requirements(
    panel_key: str,
    *,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Return all models and feature readiness states associated with a panel."""
    pkey = (panel_key or "").strip().lower()
    all_models = get_model_catalog_with_status(cache_dir=cache_dir)
    panel_models = [m for m in all_models if pkey in m["used_in_panels"]]

    feature_ids = sorted(
        fid for fid, owner_panel in _FEATURE_PANEL_MAP.items() if owner_panel == pkey
    )
    features = [
        check_feature_model_readiness(fid, cache_dir=cache_dir) for fid in feature_ids
    ]

    installed_count = sum(1 for m in panel_models if m["installed"])
    return {
        "panel_key": pkey,
        "requires_any_model": len(panel_models) > 0,
        "models_total": len(panel_models),
        "models_installed": installed_count,
        "any_installed": installed_count > 0,
        "all_installed": len(panel_models) > 0 and installed_count == len(panel_models),
        "models": panel_models,
        "features": features,
    }


__all__ = [
    "ModelCatalogEntry",
    "check_feature_model_readiness",
    "get_direct_url_for_model_id",
    "get_download_spec_for_model_id",
    "get_model_catalog_with_status",
    "get_model_entry",
    "get_panel_model_requirements",
    "list_model_catalog",
]
