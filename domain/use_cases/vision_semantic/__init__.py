"""Torch/HF/ONNX vision helpers for analyzer (HSEmotion, PerceptCLIP, SigLIP 2, Florence-2, Grounding DINO)."""

from domain.use_cases.vision_semantic.blip_captioner import BlipCaptioner
from domain.use_cases.vision_semantic.emotic_predictor import (
    HSEMOTION_AFFECTNET8_LABELS,
    EmoticPredictor,
    parse_hsemotion_mtl_output,
)
from domain.use_cases.vision_semantic.florence2_analyzer import (
    Florence2Analyzer,
    parse_florence2_ocr_result,
    parse_florence2_spatial_result,
)
from domain.use_cases.vision_semantic.grounding_dino_detector import (
    DEFAULT_GROUNDING_QUERIES,
    GroundingDinoDetector,
    format_grounding_prompt,
)
from domain.use_cases.vision_semantic.deepgaze_saliency import (
    DeepGazeSaliencyPredictor,
    compute_fixation_metrics,
    ensure_boltons_compat_shim,
    render_saliency_overlay_png,
)
from domain.use_cases.vision_semantic.depth_anything_estimator import (
    DepthAnythingEstimator,
    apply_depth_guided_blur,
    compute_depth_metrics,
    render_depth_colormap_png,
)
from domain.use_cases.vision_semantic.dinov2_embedder import (
    Dinov2Embedder,
    analyze_embedding_batch,
    write_similarity_matrix_csv,
)
from domain.use_cases.vision_semantic.loader import (
    VISION_SEMANTIC_METRICS,
    load_grounding_dino_detector,
    load_phase2_predictors,
    load_vision_semantic_predictors,
)
from domain.use_cases.vision_semantic.perceptclip_memorability_predictor import (
    PerceptclipMemorabilityPredictor,
    normalize_memorability_score,
)
from domain.use_cases.vision_semantic.perceptclip_emotions_predictor import (
    PerceptclipEmotionsPredictor,
)
from domain.use_cases.vision_semantic.siglip_scorer import (
    DEFAULT_SCENE_SIGLIP_LABELS,
    SiglipScorer,
    compute_affective_dimensions_from_probs,
)

__all__ = [
    "BlipCaptioner",
    "DEFAULT_GROUNDING_QUERIES",
    "DEFAULT_SCENE_SIGLIP_LABELS",
    "DeepGazeSaliencyPredictor",
    "DepthAnythingEstimator",
    "Dinov2Embedder",
    "EmoticPredictor",
    "Florence2Analyzer",
    "GroundingDinoDetector",
    "HSEMOTION_AFFECTNET8_LABELS",
    "PerceptclipEmotionsPredictor",
    "PerceptclipMemorabilityPredictor",
    "SiglipScorer",
    "VISION_SEMANTIC_METRICS",
    "analyze_embedding_batch",
    "apply_depth_guided_blur",
    "compute_affective_dimensions_from_probs",
    "compute_depth_metrics",
    "compute_fixation_metrics",
    "ensure_boltons_compat_shim",
    "format_grounding_prompt",
    "load_grounding_dino_detector",
    "load_phase2_predictors",
    "load_vision_semantic_predictors",
    "normalize_memorability_score",
    "parse_florence2_ocr_result",
    "parse_florence2_spatial_result",
    "parse_hsemotion_mtl_output",
    "render_depth_colormap_png",
    "render_saliency_overlay_png",
    "write_similarity_matrix_csv",
]
