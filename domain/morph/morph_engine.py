import logging

import cv2
import numpy as np

from .affine_warper import morph_triangle
from .delaunay_triangulator import calculate_delaunay_triangles, get_mean_landmarks
from .landmark_detector import LandmarkDetector

_LOG = logging.getLogger(__name__)

def _ssim_gray(img_a: np.ndarray, img_b: np.ndarray) -> float:
    """Compute mean SSIM between two BGR images using OpenCV."""
    ga = cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY).astype(np.float64)
    gb = cv2.cvtColor(img_b, cv2.COLOR_BGR2GRAY).astype(np.float64)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = ga.mean(), gb.mean()
    sig_a = ga.std()
    sig_b = gb.std()
    sig_ab = ((ga - mu_a) * (gb - mu_b)).mean()
    ssim = (2 * mu_a * mu_b + C1) * (2 * sig_ab + C2) / (
        (mu_a ** 2 + mu_b ** 2 + C1) * (sig_a ** 2 + sig_b ** 2 + C2)
    )
    return float(ssim)

def _poisson_blend(morph: np.ndarray, img1: np.ndarray, img2: np.ndarray, alpha: float) -> np.ndarray:
    """Apply Poisson seamless cloning to smooth boundary artefacts in the morph frame.

    Blends the morph result into a weighted linear combination of img1/img2 using
    cv2.seamlessClone (MIXED_CLONE), which harmonises colour gradients at the seam.
    Falls back to returning ``morph`` unchanged if either image is incompatible.
    """
    try:
        h, w = morph.shape[:2]
        h1, w1 = img1.shape[:2]
        h2, w2 = img2.shape[:2]
        ref_a = img1 if h1 == h and w1 == w else cv2.resize(img1, (w, h))
        ref_b = img2 if h2 == h and w2 == w else cv2.resize(img2, (w, h))
        ref = cv2.addWeighted(ref_a, 1.0 - alpha, ref_b, alpha, 0)
        mask = np.full((h, w), 255, dtype=np.uint8)
        center = (w // 2, h // 2)
        result = cv2.seamlessClone(morph, ref, mask, center, cv2.MIXED_CLONE)
        return result
    except cv2.error:
        return morph

class MorphEngine:
    def __init__(self, engine="mediapipe"):
        self.detector = LandmarkDetector(engine)
        self.engine_name = self.detector.engine

    def get_landmarks(self, img):
        return self.detector.detect_landmarks(img)

    def align_faces(self, img1, img2, lm1, lm2):
        if lm1 is None or lm2 is None:
            raise ValueError("Landmarks required for alignment.")
        h, w = img1.shape[:2]
        h2, w2 = img2.shape[:2]
        if h != h2 or w != w2:
            img2 = cv2.resize(img2, (w, h))
            lm2[:, 0] *= w / float(w2)
            lm2[:, 1] *= h / float(h2)

        # Similarity transform (Procrustes) from lm2 → lm1
        M = cv2.estimateAffinePartial2D(
            lm2.astype(np.float32),
            lm1.astype(np.float32),
            method=cv2.LMEDS,
        )[0]

        if M is not None:
            img2 = cv2.warpAffine(img2, M, (w, h))
            lm2_h = np.hstack([lm2, np.ones((lm2.shape[0], 1), dtype=np.float32)])
            lm2 = (lm2_h @ M.T)[:, :2]

        return img1, img2, lm1, lm2.astype(np.float32)

    def generate_morph_frame(self, img1, img2, alpha, lm1=None, lm2=None, triangles=None, *, ssim_threshold: float = 0.0, use_poisson: bool = False):
        if lm1 is None or lm2 is None:
            lm1 = self.get_landmarks(img1)
            lm2 = self.get_landmarks(img2)
        if lm1 is None or lm2 is None:
            raise ValueError("Face detection failed.")

        img1_float = np.float32(img1)
        img2_float = np.float32(img2)
        lm_m = (1.0 - alpha) * lm1 + alpha * lm2
        if triangles is None:
            triangles = calculate_delaunay_triangles(get_mean_landmarks(lm1, lm2))

        img_m = np.zeros(img1_float.shape, dtype=img1_float.dtype)
        for tri in triangles:
            x, y, z = tri[0], tri[1], tri[2]
            morph_triangle(
                img1_float,
                img2_float,
                img_m,
                [lm1[x], lm1[y], lm1[z]],
                [lm2[x], lm2[y], lm2[z]],
                [lm_m[x], lm_m[y], lm_m[z]],
                alpha,
            )
        result = np.uint8(img_m)
        if use_poisson:
            result = _poisson_blend(result, img1, img2, alpha)
        if ssim_threshold > 0.0:
            expected_ref = img1 if alpha < 0.5 else img2
            ssim_val = _ssim_gray(result, expected_ref)
            if ssim_val < ssim_threshold:
                _LOG.warning(
                    "SSIM continuity check FAILED at alpha=%.3f: ssim=%.4f < threshold=%.4f",
                    alpha, ssim_val, ssim_threshold,
                )
        return result

