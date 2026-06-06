from __future__ import annotations

import cv2
import numpy as np

from domain.use_cases.editor_pipeline_neuro import (
    apply_pipeline_chromatic,
    apply_pipeline_csf,
    apply_pipeline_dog,
    apply_pipeline_gabor,
    apply_pipeline_lms,
    apply_pipeline_michelson,
    apply_pipeline_noise,
    apply_pipeline_simultaneous,
    apply_pipeline_weber,
)

def apply_science_stack(bgr: np.ndarray, params: dict) -> np.ndarray:
    """
    Apply shared neuro-vision science stack (same math as pipeline steps).

    Only runs a sub-step when its key is present in ``params`` (e.g. ``noise``,
    ``gabor``). Legacy preview calls this with ``{}`` so no filters run; using
    ``.get("noise", {})`` would wrongly apply defaults (noise + Gabor grayscale).
    """
    result = bgr
    if "noise" in params:
        result = apply_pipeline_noise(result, params.get("noise") or {})
    if "gabor" in params:
        result = apply_pipeline_gabor(result, params.get("gabor") or {})
    if "dog" in params:
        result = apply_pipeline_dog(result, params.get("dog") or {})
    if "csf" in params:
        result = apply_pipeline_csf(result, params.get("csf") or {})
    if "lms" in params:
        result = apply_pipeline_lms(result, params.get("lms") or {})
    if "weber" in params:
        result = apply_pipeline_weber(result, params.get("weber") or {})
    if "michelson" in params:
        result = apply_pipeline_michelson(result, params.get("michelson") or {})
    return result

def apply_chromatic_if_enabled(bgr: np.ndarray, params: dict) -> np.ndarray:
    if not params.get("enabled", False):
        return bgr
    return apply_pipeline_chromatic(bgr, {"temp": params.get("temp", 6500)})

def apply_simultaneous_if_enabled(bgr: np.ndarray, params: dict) -> np.ndarray:
    if not params.get("enabled", False):
        return bgr
    return apply_pipeline_simultaneous(bgr, {"radius": params.get("radius", 10)})

def apply_lms_opponent_if_enabled(bgr: np.ndarray, params: dict) -> np.ndarray:
    if not params.get("enabled", False):
        return bgr

    lms_channel = params.get("channel", 0)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
    l_val = 0.4002 * rgb[:, :, 0] + 0.7075 * rgb[:, :, 1] - 0.0807 * rgb[:, :, 2]
    m_val = -0.2280 * rgb[:, :, 0] + 1.1500 * rgb[:, :, 1] + 0.0612 * rgb[:, :, 2]
    s_val = 0.0000 * rgb[:, :, 0] + 0.0000 * rgb[:, :, 1] + 1.0000 * rgb[:, :, 2]

    if lms_channel == 0:
        opponent = l_val - m_val
    elif lms_channel == 1:
        opponent = s_val - (l_val + m_val) / 2
    else:
        opponent = np.sqrt((l_val - m_val) ** 2 + (s_val - (l_val + m_val) / 2) ** 2)

    opponent = cv2.normalize(opponent, None, 0, 255, cv2.NORM_MINMAX)
    opponent_color = np.zeros_like(rgb)
    if lms_channel == 0:
        opponent_color[:, :, 0] = np.where(opponent > 127, (opponent - 127) * 2, 0)
        opponent_color[:, :, 1] = np.where(opponent < 127, (127 - opponent) * 2, 0)
    elif lms_channel == 1:
        opponent_color[:, :, 2] = np.where(opponent > 127, (opponent - 127) * 2, 0)
        opponent_color[:, :, 0] = np.where(opponent < 127, (127 - opponent) * 2, 0)
        opponent_color[:, :, 1] = opponent_color[:, :, 0] // 2
    else:
        opponent_color = np.stack([opponent, opponent, opponent], axis=2)

    return cv2.cvtColor(opponent_color.astype(np.uint8), cv2.COLOR_RGB2BGR)

