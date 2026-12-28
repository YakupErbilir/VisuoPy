import logging
from pathlib import Path

import cv2
import numpy as np

from .affine_warper import morph_triangle
from .delaunay_triangulator import calculate_delaunay_triangles, get_mean_landmarks
from .landmark_detector import LandmarkDetector, boundary_points, ensure_boundary_points

_LOG = logging.getLogger(__name__)
FIT_MODES = ("match_a", "contain_pad", "cover_crop")


def imread_unicode(path: str | Path) -> np.ndarray | None:
    """Read an image from a path that may contain non-ASCII (e.g. Turkish) characters on Windows."""
    p = Path(str(path or "").strip())
    if not p.is_file():
        return None
    try:
        buf = np.fromfile(str(p), dtype=np.uint8)
        if buf.size == 0:
            return None
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return cv2.imread(str(p), cv2.IMREAD_COLOR)


def imwrite_unicode(path: str | Path, img: np.ndarray) -> bool:
    """Write an image to a path that may contain non-ASCII (e.g. Turkish) characters on Windows."""
    p = Path(str(path or "").strip())
    p.parent.mkdir(parents=True, exist_ok=True)
    ext = p.suffix.lower() or ".png"
    try:
        ok, encoded = cv2.imencode(ext, img)
        if not ok:
            return False
        encoded.tofile(str(p))
        return True
    except Exception:
        return bool(cv2.imwrite(str(p), img))


def _ssim_gray(img_a: np.ndarray, img_b: np.ndarray) -> float:
    """Compute local Mean SSIM (Wang et al., 2004) with 11x11 Gaussian window (sigma=1.5)."""
    ga = cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY).astype(np.float64)
    gb = cv2.cvtColor(img_b, cv2.COLOR_BGR2GRAY).astype(np.float64)
    C1, C2 = (0.01 * 255.0) ** 2, (0.03 * 255.0) ** 2
    min_dim = min(ga.shape[0], ga.shape[1])
    k = min(11, min_dim if min_dim % 2 == 1 else max(1, min_dim - 1))
    if k < 3:
        mu_a, mu_b = float(ga.mean()), float(gb.mean())
        sig_a_sq, sig_b_sq = float(ga.var()), float(gb.var())
        sig_ab = float(((ga - mu_a) * (gb - mu_b)).mean())
        num = (2.0 * mu_a * mu_b + C1) * (2.0 * sig_ab + C2)
        den = (mu_a**2 + mu_b**2 + C1) * (sig_a_sq + sig_b_sq + C2)
        return float(num / den) if den > 0 else 1.0
    sigma = 1.5
    mu_a = cv2.GaussianBlur(ga, (k, k), sigma)
    mu_b = cv2.GaussianBlur(gb, (k, k), sigma)
    mu_a_sq = mu_a * mu_a
    mu_b_sq = mu_b * mu_b
    mu_ab = mu_a * mu_b
    sigma_a_sq = np.maximum(0.0, cv2.GaussianBlur(ga * ga, (k, k), sigma) - mu_a_sq)
    sigma_b_sq = np.maximum(0.0, cv2.GaussianBlur(gb * gb, (k, k), sigma) - mu_b_sq)
    sigma_ab = cv2.GaussianBlur(ga * gb, (k, k), sigma) - mu_ab
    num = (2.0 * mu_ab + C1) * (2.0 * sigma_ab + C2)
    den = (mu_a_sq + mu_b_sq + C1) * (sigma_a_sq + sigma_b_sq + C2)
    ssim_map = num / np.maximum(den, 1e-12)
    return float(np.mean(ssim_map))


def _poisson_blend(morph: np.ndarray, img1: np.ndarray, img2: np.ndarray, alpha: float) -> np.ndarray:
    """Apply Poisson seamless cloning to smooth boundary artefacts in the morph frame."""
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
        return np.asarray(result)
    except cv2.error:
        return morph


class MorphEngine:
    def __init__(self, engine="mediapipe"):
        self.detector = LandmarkDetector(engine)
        self.engine_name = self.detector.engine

    def get_landmarks(self, img: np.ndarray, *, include_boundary: bool = True) -> np.ndarray | None:
        return self.detector.detect_landmarks(img, include_boundary=include_boundary)

    @staticmethod
    def _strip_tail_boundary(pts: np.ndarray, w: int, h: int) -> np.ndarray:
        arr = np.asarray(pts, dtype=np.float32)
        if len(arr) > 8:
            bpts = np.asarray(boundary_points(w, h), dtype=np.float32)
            if np.allclose(arr[-8:], bpts, atol=3.0):
                return arr[:-8].copy()
        return arr.copy()

    @staticmethod
    def fit_image_to_size(
        img: np.ndarray,
        target_wh: tuple[int, int],
        fit_mode: str = "match_a",
        pts: np.ndarray | None = None,
    ) -> tuple[np.ndarray, np.ndarray | None]:
        """Resize/pad/crop `img` (and optionally transform `pts`) into `(target_w, target_h)`."""
        tw, th = max(16, int(target_wh[0])), max(16, int(target_wh[1]))
        h, w = img.shape[:2]
        mode = str(fit_mode or "match_a").lower().strip()
        if mode not in FIT_MODES:
            mode = "match_a"

        pts_out = None if pts is None else np.asarray(pts, dtype=np.float32).copy()
        if w == tw and h == th:
            return img, pts_out

        interp = cv2.INTER_AREA if (tw < w or th < h) else cv2.INTER_CUBIC
        if mode == "match_a":
            resized = cv2.resize(img, (tw, th), interpolation=interp)
            if pts_out is not None and len(pts_out) > 0:
                pts_out[:, 0] *= tw / float(max(1, w))
                pts_out[:, 1] *= th / float(max(1, h))
            return resized, pts_out

        if mode == "contain_pad":
            scale = min(tw / float(max(1, w)), th / float(max(1, h)))
            nw = max(1, int(round(w * scale)))
            nh = max(1, int(round(h * scale)))
            resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC)
            pad_left = (tw - nw) // 2
            pad_top = (th - nh) // 2
            pad_right = tw - nw - pad_left
            pad_bottom = th - nh - pad_top
            canvas = cv2.copyMakeBorder(
                resized,
                pad_top,
                pad_bottom,
                pad_left,
                pad_right,
                borderType=cv2.BORDER_REPLICATE,
            )
            if pts_out is not None and len(pts_out) > 0:
                pts_out[:, 0] = pts_out[:, 0] * scale + pad_left
                pts_out[:, 1] = pts_out[:, 1] * scale + pad_top
            return canvas, pts_out

        # mode == "cover_crop"
        scale = max(tw / float(max(1, w)), th / float(max(1, h)))
        nw = max(tw, int(round(w * scale)))
        nh = max(th, int(round(h * scale)))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC)
        crop_x = max(0, (nw - tw) // 2)
        crop_y = max(0, (nh - th) // 2)
        cropped = resized[crop_y : crop_y + th, crop_x : crop_x + tw].copy()
        if pts_out is not None and len(pts_out) > 0:
            pts_out[:, 0] = np.clip(pts_out[:, 0] * scale - crop_x, 0.0, float(max(1, tw - 1)))
            pts_out[:, 1] = np.clip(pts_out[:, 1] * scale - crop_y, 0.0, float(max(1, th - 1)))
        return cropped, pts_out

    def normalize_pair(
        self,
        img1: np.ndarray,
        img2: np.ndarray,
        lm1: np.ndarray | None = None,
        lm2: np.ndarray | None = None,
        target_size: tuple[int, int] | None = None,
        fit_mode: str = "match_a",
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Normalize img1 & img2 to a common target dimension and align boundary anchors."""
        h1, w1 = img1.shape[:2]
        h2, w2 = img2.shape[:2]
        if target_size is not None and len(target_size) == 2:
            tw, th = max(16, int(target_size[0])), max(16, int(target_size[1]))
        else:
            tw, th = w1, h1

        if lm1 is not None:
            pts1_in = self._strip_tail_boundary(lm1, w1, h1)
            img1_n, pts1 = self.fit_image_to_size(img1, (tw, th), fit_mode=fit_mode, pts=pts1_in)
        else:
            img1_n, _ = self.fit_image_to_size(img1, (tw, th), fit_mode=fit_mode, pts=None)
            pts1 = self.get_landmarks(img1_n, include_boundary=False)

        if lm2 is not None:
            pts2_in = self._strip_tail_boundary(lm2, w2, h2)
            img2_n, pts2 = self.fit_image_to_size(img2, (tw, th), fit_mode=fit_mode, pts=pts2_in)
        else:
            img2_n, _ = self.fit_image_to_size(img2, (tw, th), fit_mode=fit_mode, pts=None)
            pts2 = self.get_landmarks(img2_n, include_boundary=False)

        if pts1 is None or pts2 is None:
            raise ValueError("Feature/landmark detection failed.")

        # Ensure interior point counts match before attaching the 8 canonical target boundary points
        n_int = min(len(pts1), len(pts2))
        pts1 = np.asarray(pts1[:n_int], dtype=np.float32)
        pts2 = np.asarray(pts2[:n_int], dtype=np.float32)

        pts1[:, 0] = np.clip(pts1[:, 0], 1.0, float(max(1, tw - 2)))
        pts1[:, 1] = np.clip(pts1[:, 1], 1.0, float(max(1, th - 2)))
        pts2[:, 0] = np.clip(pts2[:, 0], 1.0, float(max(1, tw - 2)))
        pts2[:, 1] = np.clip(pts2[:, 1], 1.0, float(max(1, th - 2)))

        pts1 = ensure_boundary_points(pts1, tw, th)
        pts2 = ensure_boundary_points(pts2, tw, th)

        pts1[:, 0] = np.clip(pts1[:, 0], 0.0, float(max(1, tw - 1)))
        pts1[:, 1] = np.clip(pts1[:, 1], 0.0, float(max(1, th - 1)))
        pts2[:, 0] = np.clip(pts2[:, 0], 0.0, float(max(1, tw - 1)))
        pts2[:, 1] = np.clip(pts2[:, 1], 0.0, float(max(1, th - 1)))
        return img1_n, img2_n, pts1, pts2

    def align_faces(self, img1, img2, lm1, lm2):
        if lm1 is None or lm2 is None:
            raise ValueError("Landmarks required for alignment.")
        img1, img2, lm1, lm2 = self.normalize_pair(img1, img2, lm1, lm2)
        h, w = img1.shape[:2]

        # Align using interior landmarks (excluding the 8 border anchors) when possible
        core1 = lm1[:-8] if len(lm1) > 10 else lm1
        core2 = lm2[:-8] if len(lm2) > 10 else lm2

        if len(core1) >= 2 and len(core2) >= 2:
            M = cv2.estimateAffinePartial2D(
                core2.astype(np.float32),
                core1.astype(np.float32),
                method=cv2.LMEDS,
            )[0]
        else:
            M = None

        if M is not None:
            img2 = cv2.warpAffine(
                img2,
                M,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT_101,
            )
            core2_h = np.hstack([core2, np.ones((core2.shape[0], 1), dtype=np.float32)])
            warped_core2 = (core2_h @ M.T)[:, :2]
            warped_core2[:, 0] = np.clip(warped_core2[:, 0], 0.0, float(max(1, w - 1)))
            warped_core2[:, 1] = np.clip(warped_core2[:, 1], 0.0, float(max(1, h - 1)))
            if len(lm2) > 10:
                lm2 = ensure_boundary_points(warped_core2, w, h)
            else:
                lm2 = warped_core2.astype(np.float32)

        return img1, img2, lm1.astype(np.float32), lm2.astype(np.float32)

    align_images = align_faces

    def generate_morph_frame(
        self,
        img1,
        img2,
        alpha,
        lm1=None,
        lm2=None,
        triangles=None,
        *,
        ssim_threshold: float = 0.0,
        use_poisson: bool = False,
        target_size: tuple[int, int] | None = None,
        fit_mode: str = "match_a",
    ) -> np.ndarray:
        if lm1 is None or lm2 is None or img1.shape[:2] != img2.shape[:2] or (
            target_size is not None and (img1.shape[1], img1.shape[0]) != tuple(target_size)
        ):
            img1, img2, lm1, lm2 = self.normalize_pair(
                img1, img2, lm1, lm2, target_size=target_size, fit_mode=fit_mode
            )
        else:
            h1, w1 = img1.shape[:2]
            lm1 = ensure_boundary_points(np.asarray(lm1, dtype=np.float32), w1, h1)
            lm2 = ensure_boundary_points(np.asarray(lm2, dtype=np.float32), w1, h1)
            n = min(len(lm1), len(lm2))
            lm1 = lm1[:n]
            lm2 = lm2[:n]
        alpha = float(np.clip(alpha, 0.0, 1.0))

        img1 = np.asarray(img1)
        img2 = np.asarray(img2)
        img1_float = img1.astype(np.float32)
        img2_float = img2.astype(np.float32)
        lm_m = (1.0 - alpha) * lm1 + alpha * lm2
        if triangles is None:
            triangles = calculate_delaunay_triangles(get_mean_landmarks(lm1, lm2))

        # Initialize with direct linear cross-fade so any sub-pixel seam between triangles has valid color
        img_m = (1.0 - alpha) * img1_float + alpha * img2_float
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
        result: np.ndarray = np.clip(img_m, 0, 255).astype(np.uint8)
        if use_poisson:
            result = _poisson_blend(result, img1, img2, alpha)
        if ssim_threshold > 0.0:
            expected_ref = img1 if alpha < 0.5 else img2
            ssim_val = _ssim_gray(result, expected_ref)
            if ssim_val < ssim_threshold:
                _LOG.warning(
                    "SSIM continuity check FAILED at alpha=%.3f: ssim=%.4f < threshold=%.4f",
                    alpha,
                    ssim_val,
                    ssim_threshold,
                )
        return result
