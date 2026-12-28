"""Single-source AI model catalog, artifact verification, and feature gating.

Pure domain module (zero Qt imports, zero ``application/`` imports).
All 16 optional Hugging Face models are described here with Turkish/English
purpose text, panel/feature mappings, approximate download sizes, and
licensing flags so both Settings -> Model Manager and inline panel gates
read from one authoritative contract.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from domain.use_cases.model_cache_paths import model_cache_dir_for
from utils.config_manager import (
    default_vision_blip_hf_id,
    default_vision_emotic_hf_id,
    default_vision_iqe_aurasr_hf_id,
    default_vision_iqe_fftformer_hf_id,
    default_vision_iqe_pftsr_hf_id,
    default_vision_iqe_restormer_hf_id,
    default_vision_iqe_scunet_hf_id,
    default_vision_iqe_swinir_hf_id,
    default_vision_perceptclip_hf_id,
    default_vision_rtdetr_hf_id,
    default_vision_siglip_hf_id,
    default_vision_studio_birefnet_hf_id,
    default_vision_studio_inspyrenet_hf_id,
    default_vision_studio_lama_hf_id,
    default_vision_studio_rmbg_hf_id,
    default_vision_studio_u2net_hf_id,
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
    purpose_ku: str = ""
    shared_repo_note_ku: str = ""


# Feature-level gating map: feature_id -> required model keys (ALL required unless
# explicitly marked as any-of in _FEATURE_ANY_MODEL_MAP).
_FEATURE_PANEL_MAP: dict[str, str] = {
    "analyzer.emotion_emotic": "analyzer",
    "analyzer.emotion_perceptclip": "analyzer",
    "analyzer.scene_siglip": "analyzer",
    "analyzer.caption_blip": "analyzer",
    "analyzer.object_detection": "analyzer",
    "ai_classification.method_ai": "ai_classification",
    "ai_classification.object_detection": "ai_classification",
    "smart_studio.bg_remove_birefnet": "smart_studio",
    "smart_studio.bg_remove_rmbg": "smart_studio",
    "smart_studio.bg_remove_inspyrenet": "smart_studio",
    "smart_studio.bg_remove_u2net": "smart_studio",
    "smart_studio.bg_remove": "smart_studio",
    "smart_studio.inpaint_lama": "smart_studio",
    "image_quality_enhancer.aura_sr": "image_quality_enhancer",
    "image_quality_enhancer.pft_sr": "image_quality_enhancer",
    "image_quality_enhancer.restormer": "image_quality_enhancer",
    "image_quality_enhancer.scunet": "image_quality_enhancer",
    "image_quality_enhancer.fftformer": "image_quality_enhancer",
    "image_quality_enhancer.swinir": "image_quality_enhancer",
}

_FEATURE_ALL_MODEL_MAP: dict[str, tuple[str, ...]] = {
    "analyzer.emotion_emotic": ("emotic",),
    "analyzer.emotion_perceptclip": ("perceptclip",),
    "analyzer.scene_siglip": ("siglip",),
    "analyzer.caption_blip": ("blip",),
    "analyzer.object_detection": ("rtdetr",),
    "ai_classification.method_ai": ("siglip",),
    "ai_classification.object_detection": ("rtdetr",),
    "smart_studio.bg_remove_birefnet": ("birefnet_general",),
    "smart_studio.bg_remove_rmbg": ("rmbg_1_4",),
    "smart_studio.bg_remove_inspyrenet": ("inspyrenet",),
    "smart_studio.bg_remove_u2net": ("u2net",),
    "smart_studio.inpaint_lama": ("lama_ai",),
    "image_quality_enhancer.aura_sr": ("aura_sr",),
    "image_quality_enhancer.pft_sr": ("pft_sr",),
    "image_quality_enhancer.restormer": ("restormer",),
    "image_quality_enhancer.scunet": ("scunet",),
    "image_quality_enhancer.fftformer": ("fftformer",),
    "image_quality_enhancer.swinir": ("swinir",),
}

# Features satisfied when ANY listed model is installed (e.g. generic BG removal).
_FEATURE_ANY_MODEL_MAP: dict[str, tuple[str, ...]] = {
    "smart_studio.bg_remove": ("birefnet_general", "rmbg_1_4", "inspyrenet", "u2net"),
}


def list_model_catalog() -> list[ModelCatalogEntry]:
    """Return all 16 optional Hugging Face models with resolved repo IDs."""
    return [
        # ── Analysis & Semantic AI (5) ──────────────────────────────────────
        ModelCatalogEntry(
            key="siglip",
            model_id=default_vision_siglip_hf_id(),
            display_name="SigLIP Base (Patch16-224)",
            category="analysis",
            used_in_panels=("analyzer", "ai_classification"),
            used_in_features=("analyzer.scene_siglip", "ai_classification.method_ai"),
            purpose_tr=(
                "Görsel-metin eşleştirmesiyle sıfır-örnekli (zero-shot) sahne etiketi "
                "skorlaması ve yapay zeka tabanlı klasör sınıflandırması yapar."
            ),
            purpose_en=(
                "Performs zero-shot image-text similarity scoring for scene attributes "
                "and AI-driven folder classification."
            ),
            purpose_ku=(
                "Bi hevberkirina wêne û nivîsê re nîşankirina sahneyan (zero-shot) "
                "û dabeşkirina peldankan a bi hişê çêkirî dike."
            ),
            approx_size_mb=820,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="rtdetr",
            model_id=default_vision_rtdetr_hf_id(),
            display_name="RT-DETR R50vd (COCO+O365)",
            category="analysis",
            used_in_panels=("analyzer", "ai_classification"),
            used_in_features=(
                "analyzer.object_detection",
                "ai_classification.object_detection",
            ),
            purpose_tr=(
                "Görsel içindeki nesneleri algılayıp sınıf adı ve güven skoruyla sayar. "
                "Ticari kullanıma uygundur (Apache-2.0)."
            ),
            purpose_en=(
                "Detects and counts objects with class labels and confidence scores. "
                "Permissive Apache-2.0 license for commercial distribution."
            ),
            purpose_ku=(
                "Tiştên di wêneyê de nas dike û bi navê polê û puana baweriyê re dihejmêre. "
                "Lîsansa wê Apache-2.0 ye û ji bo karanîna bazirganî guncaw e."
            ),
            approx_size_mb=175,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="emotic",
            model_id=default_vision_emotic_hf_id(),
            display_name="Facial Emotions (ViT)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.emotion_emotic",),
            purpose_tr=(
                "Yüz ifadelerini analiz ederek temel duygu olasılıklarını "
                "(mutlu, üzgün, kızgın, korku, nötr vb.) çıkarır."
            ),
            purpose_en=(
                "Classifies facial expressions into discrete basic emotion probabilities "
                "(happy, sad, angry, fear, neutral, etc.)."
            ),
            purpose_ku=(
                "Rûxuyên rûyan analîz dike û îhtîmalên hestên bingehîn "
                "(kêfxweş, xemgîn, hêrs, tirs, bêalî hwd.) derdixe."
            ),
            approx_size_mb=345,
            license="Apache-2.0",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="perceptclip",
            model_id=default_vision_perceptclip_hf_id(),
            display_name="PerceptCLIP Emotions",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.emotion_perceptclip",),
            purpose_tr=(
                "Sahne ve uyaranların uyandırdığı algısal duygu tonunu (valence/arousal "
                "benzeri bağlamsal duygu etiketleri) tahmin eder."
            ),
            purpose_en=(
                "Estimates perceived affective tone across entire scenes and stimuli "
                "beyond isolated facial expressions."
            ),
            purpose_ku=(
                "Li derveyî rûxuyên rûyan, tona hestyarî ya giştî ya sahne û "
                "stimulûsan texmîn dike."
            ),
            approx_size_mb=610,
            license="MIT / Check Model Card",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="blip",
            model_id=default_vision_blip_hf_id(),
            display_name="BLIP Image Captioning (Base)",
            category="analysis",
            used_in_panels=("analyzer",),
            used_in_features=("analyzer.caption_blip",),
            purpose_tr=(
                "Her uyaran görseli için otomatik doğal dil açıklaması (caption) üreterek "
                "analiz raporuna ekler."
            ),
            purpose_en=(
                "Generates natural-language captions describing each stimulus image "
                "for inclusion in analysis reports."
            ),
            purpose_ku=(
                "Ji bo her wêneyê stimulûs bi zimanê xwezayî şîroveyeke (caption) "
                "xweser çêdike û li rapora analîzê zêde dike."
            ),
            approx_size_mb=990,
            license="BSD-3-Clause",
            commercial_ok=True,
        ),
        # ── Smart Studio (5) ────────────────────────────────────────────────
        ModelCatalogEntry(
            key="birefnet_general",
            model_id=default_vision_studio_birefnet_hf_id(),
            display_name="BiRefNet General",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_birefnet"),
            purpose_tr=(
                "Yüksek çözünürlüklü ön plan/arka plan ayrımı yapar; saç, ince kenar ve "
                "karmaşık uyaran siluetleri için önerilen açık kaynak modeldir."
            ),
            purpose_en=(
                "High-resolution dichotomous foreground segmentation; recommended "
                "permissive model for fine hair and complex stimulus silhouettes."
            ),
            purpose_ku=(
                "Bi çareseriya bilind pêşplan û paşplanê ji hev vediqetîne; ji bo "
                "por, keviyên nazik û şiklên tevlihev modela çavkaniya vekirî ya pêşniyarkirî ye."
            ),
            approx_size_mb=440,
            license="MIT",
            commercial_ok=True,
            recommended=True,
        ),
        ModelCatalogEntry(
            key="rmbg_1_4",
            model_id=default_vision_studio_rmbg_hf_id(),
            display_name="BRIA RMBG-1.4",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_rmbg"),
            purpose_tr=(
                "Genel amaçlı arka plan kaldırma modelidir. Dikkat: Yalnızca akademik / "
                "ticari olmayan kullanım lisansı taşır."
            ),
            purpose_en=(
                "General-purpose background removal model. Notice: Restricted to "
                "non-commercial / research use under its model license."
            ),
            purpose_ku=(
                "Modeleke giştî ya rakirina paşplanê ye. Hişyarî: Li gorî lîsansa xwe "
                "tenê ji bo karanîna akademîk / ne-bazirganî tê destûrdan."
            ),
            approx_size_mb=176,
            license="BRIA Non-Commercial",
            commercial_ok=False,
        ),
        ModelCatalogEntry(
            key="inspyrenet",
            model_id=default_vision_studio_inspyrenet_hf_id(),
            display_name="InSPyReNet",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_inspyrenet"),
            purpose_tr=(
                "Çok ölçekli dikkat mimarisiyle belirgin nesne maskelemesi ve arka plan "
                "kaldırma sağlar."
            ),
            purpose_en=(
                "Multi-scale salient object segmentation for clean foreground extraction "
                "and background removal."
            ),
            purpose_ku=(
                "Bi mîmariya balê ya pir-pîvanî maskekirina tiştan a zelal û "
                "rakirina paşplanê dike."
            ),
            approx_size_mb=365,
            license="MIT",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="u2net",
            model_id=default_vision_studio_u2net_hf_id(),
            display_name="U2-Net (ONNX)",
            category="smart_studio",
            used_in_panels=("smart_studio",),
            used_in_features=("smart_studio.bg_remove", "smart_studio.bg_remove_u2net"),
            purpose_tr=(
                "Hafif ve hızlı ONNX arka plan kaldırma modelidir; düşük bellekli veya "
                "CPU-only sistemlerde tercih edilebilir."
            ),
            purpose_en=(
                "Lightweight, fast ONNX background removal model suited for CPU-only "
                "or low-memory systems."
            ),
            purpose_ku=(
                "Modeleke ONNX a sivik û bilez a rakirina paşplanê ye; ji bo "
                "pergalên tenê-CPU an bîra kêm guncaw e."
            ),
            approx_size_mb=176,
            license="Apache-2.0",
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
                "doldurarak siler (Magic Eraser / Inpainting)."
            ),
            purpose_en=(
                "Removes masked objects, watermarks, or text regions by synthesizing "
                "contextually consistent surrounding texture."
            ),
            purpose_ku=(
                "Tiştên maskekirî, nîşan an nivîsan bi tije-kirina tevna derdorê "
                "jê dibe (Magic Eraser / Inpainting)."
            ),
            approx_size_mb=205,
            license="Apache-2.0",
            commercial_ok=True,
            recommended=True,
        ),
        # ── Image Quality Enhancer / IQE (6) ────────────────────────────────
        ModelCatalogEntry(
            key="aura_sr",
            model_id=default_vision_iqe_aurasr_hf_id(),
            display_name="AuraSR-v2 (4× Super-Resolution)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.aura_sr",),
            purpose_tr=(
                "Düşük çözünürlüklü uyaranları 4× büyüterek ince dokuları ve keskinliği "
                "yeniden oluşturur."
            ),
            purpose_en=(
                "Upscales low-resolution stimuli by 4× while reconstructing sharp edges "
                "and fine visual texture."
            ),
            purpose_ku=(
                "Stimulûsên çareseriya wan kêm 4× mezin dike û keviyên tûj û "
                "tevna nazik ji nû ve ava dike."
            ),
            approx_size_mb=2550,
            license="Apache-2.0",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="pft_sr",
            model_id=default_vision_iqe_pftsr_hf_id(),
            display_name="PFT-SR (Super-Resolution)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.pft_sr",),
            purpose_tr=(
                "Progressive Feature Transformation tabanlı yüksek doğruluklu çözünürlük "
                "artırma (super-resolution) modelidir."
            ),
            purpose_en=(
                "Progressive Feature Transformation super-resolution model for faithful "
                "image upscaling."
            ),
            purpose_ku=(
                "Modela zêdekirina çareseriyê (super-resolution) ya li ser bingeha "
                "Progressive Feature Transformation e."
            ),
            approx_size_mb=220,
            license="Apache-2.0 / Check Model Card",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="restormer",
            model_id=default_vision_iqe_restormer_hf_id(),
            display_name="Restormer (Denoise / Restore)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.restormer",),
            purpose_tr=(
                "Transformer tabanlı görsel restorasyon ve gürültü azaltma yapar. "
                "Not: FFTformer ile aynı Hugging Face deposunu (deepinv/Restormer) paylaşır."
            ),
            purpose_en=(
                "Transformer-based image restoration and denoising. Note: Shares the "
                "deepinv/Restormer Hugging Face repository with FFTformer."
            ),
            purpose_ku=(
                "Modeleke Transformer e ji bo vegerandina wêneyan û kêmkirina deng/gêjiyê. "
                "Têbinî: Bi FFTformer re heman depoya deepinv/Restormer parve dike."
            ),
            approx_size_mb=105,
            license="MIT",
            commercial_ok=True,
            shared_repo_note_tr="Bu model FFTformer ile 'deepinv/Restormer' önbellek deposunu paylaşır.",
            shared_repo_note_en="Shares the 'deepinv/Restormer' cache repository with FFTformer.",
            shared_repo_note_ku="Ev model bi FFTformer re depoya cache a 'deepinv/Restormer' parve dike.",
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
            purpose_ku=(
                "Bêyî ku hûrguliyên wêneyê winda bike, gêjiya sensor û JPEG'ê ya "
                "nenas paqij dike."
            ),
            approx_size_mb=72,
            license="Apache-2.0",
            commercial_ok=True,
        ),
        ModelCatalogEntry(
            key="fftformer",
            model_id=default_vision_iqe_fftformer_hf_id(),
            display_name="FFTformer (Deblur — Shared Repo)",
            category="iqe",
            used_in_panels=("image_quality_enhancer",),
            used_in_features=("image_quality_enhancer.fftformer",),
            purpose_tr=(
                "Hareket/odak bulanıklığını giderme (deblur) akışında kullanılır. "
                "Not: Şu anda Restormer ile aynı Hugging Face deposunu (deepinv/Restormer) paylaşır."
            ),
            purpose_en=(
                "Used in the deblurring workflow. Note: Currently shares the "
                "deepinv/Restormer Hugging Face repository with Restormer."
            ),
            purpose_ku=(
                "Di pêvajoya zelalkirina wêneyên tarî (deblur) de tê bikaranîn. "
                "Têbinî: Niha bi Restormer re heman depoya deepinv/Restormer parve dike."
            ),
            approx_size_mb=105,
            license="MIT",
            commercial_ok=True,
            shared_repo_note_tr="Bu model Restormer ile 'deepinv/Restormer' önbellek deposunu paylaşır.",
            shared_repo_note_en="Shares the 'deepinv/Restormer' cache repository with Restormer.",
            shared_repo_note_ku="Ev model bi Restormer re depoya cache a 'deepinv/Restormer' parve dike.",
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
            purpose_ku=(
                "Modela Swin Transformer e ji bo paqijkirina şopên JPEG, kêmkirina "
                "gêjiyê û başkirina hûrguliyan."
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


def _has_valid_model_artifacts(model_dir: Path) -> bool:
    """Return True only when ``model_dir`` contains at least one valid weight artifact.

    Rejects empty directories, lock-only partial downloads, and tiny metadata files
    so locked UI gates never falsely report an incomplete download as ready.
    """
    if not model_dir.is_dir():
        return False

    # 1. Explicit model weight files anywhere under the repo cache directory.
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
    fid = (feature_id or "").strip()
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
            "feature_id": fid,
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
            "feature_id": fid,
            "panel_key": panel_key,
            "requires_model": True,
            "match_mode": "all",
            "ready": len(missing_keys) == 0,
            "required_models": req_keys,
            "installed_models": installed_keys,
            "missing_models": missing_keys,
        }

    return {
        "feature_id": fid,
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
    "get_model_catalog_with_status",
    "get_model_entry",
    "get_panel_model_requirements",
    "list_model_catalog",
]
