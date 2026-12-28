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
    bgr_to_lms_hpe,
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

    lms_channel = int(params.get("channel", 0) or 0)
    lms = bgr_to_lms_hpe(bgr)
    l_val = lms[:, :, 0]
    m_val = lms[:, :, 1]
    s_val = lms[:, :, 2]

    if lms_channel == 0:
        opponent = l_val - m_val
    elif lms_channel == 1:
        opponent = s_val - (l_val + m_val) / 2.0
    else:
        opponent = np.sqrt((l_val - m_val) ** 2 + (s_val - (l_val + m_val) / 2.0) ** 2)

    opp_f = opponent.astype(np.float32)
    opp_min = float(opp_f.min())
    opp_max = float(opp_f.max())
    if opp_max > opp_min:
        opponent = (opp_f - opp_min) * (255.0 / (opp_max - opp_min))
    else:
        opponent = np.zeros_like(opp_f)
    opponent_color = np.zeros((*bgr.shape[:2], 3), dtype=np.float32)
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

