import importlib
import logging
import math
import os
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np


_MAX_DETECT_DIM = 640
_CASCADE_CACHE: dict[str, Any] = {}
SUPPORTED_ENGINES = ("auto", "grid", "contour", "opencv", "mediapipe", "dlib")


def _load_cascade(filepath: str) -> Any:
    """Load and cache an OpenCV Haar cascade classifier once per process."""
    cached = _CASCADE_CACHE.get(filepath)
    if cached is not None:
        return cached
    if not filepath or not os.path.exists(filepath):
        return None
    clf = cv2.CascadeClassifier(filepath)
    if clf.empty():
        return None
    _CASCADE_CACHE[filepath] = clf
    return clf


def _resize_for_detection(image_bgr: np.ndarray, max_dim: int = _MAX_DETECT_DIM) -> tuple[np.ndarray, float, float]:
    """Return a downscaled copy when max(h, w) > max_dim along with (inv_scale_x, inv_scale_y)."""
    h, w = image_bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_dim or longest <= 0:
        return image_bgr, 1.0, 1.0
    scale = float(max_dim) / float(longest)
    small_w = max(16, int(round(w * scale)))
    small_h = max(16, int(round(h * scale)))
    small = cv2.resize(image_bgr, (small_w, small_h), interpolation=cv2.INTER_AREA)
    return small, float(w) / float(small_w), float(h) / float(small_h)


def _resolve_dlib_model_path() -> str | None:
    """Search for the dlib 68-landmark model in common locations."""
    filename = "shape_predictor_68_face_landmarks.dat"
    module_dir = Path(__file__).resolve().parent
    candidates = [
        module_dir / "models" / filename,
        module_dir.parent.parent / "models" / filename,
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "models" / filename)
    candidates.append(Path(os.getcwd()) / "models" / filename)
    for cand in candidates:
        try:
            if cand.exists():
                return str(cand)
        except OSError:
            pass
    return None


def _resolve_mediapipe_task_path() -> str | None:
    """Search for a MediaPipe face_landmarker.task model in common locations."""
    filename = "face_landmarker.task"
    module_dir = Path(__file__).resolve().parent
    candidates = [
        module_dir / "models" / filename,
        module_dir.parent.parent / "models" / filename,
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "models" / filename)
    candidates.append(Path(os.getcwd()) / "models" / filename)
    for cand in candidates:
        try:
            if cand.exists():
                return str(cand)
        except OSError:
            pass
    return None


def boundary_points(w: int, h: int) -> list[list[float]]:
    """Return 8 canonical image border points (corners + edge midpoints)."""
    return [
        [0.0, 0.0],
        [float(w // 2), 0.0],
        [float(max(1, w - 1)), 0.0],
        [0.0, float(h // 2)],
        [float(max(1, w - 1)), float(h // 2)],
        [0.0, float(max(1, h - 1))],
        [float(w // 2), float(max(1, h - 1))],
        [float(max(1, w - 1)), float(max(1, h - 1))],
    ]


def ensure_boundary_points(landmarks: np.ndarray, w: int, h: int) -> np.ndarray:
    """Append the 8 image border points if they are not already present at the tail."""
    pts = np.asarray(landmarks, dtype=np.float32)
    if pts.ndim != 2 or pts.shape[1] != 2:
        raise ValueError("Landmarks must have shape (N, 2).")
    bpts = np.asarray(boundary_points(w, h), dtype=np.float32)
    if len(pts) >= 8 and np.allclose(pts[-8:], bpts, atol=2.0):
        return pts
    return np.vstack([pts, bpts]).astype(np.float32)


class LandmarkDetector:
    def __init__(self, engine="mediapipe"):
        req = str(engine or "mediapipe").lower().strip()
        if "grid" in req or "izgara" in req:
            self.requested_engine = "grid"
        elif "contour" in req or "kontur" in req or "feature" in req:
            self.requested_engine = "contour"
        elif "dlib" in req:
            self.requested_engine = "dlib"
        elif "opencv" in req or "haar" in req:
            self.requested_engine = "opencv"
        elif "auto" in req or "otomatik" in req:
            self.requested_engine = "auto"
        else:
            self.requested_engine = "mediapipe"

        self.engine = self.requested_engine
        self.face_mesh: Any = None
        self.mp_landmarker: Any = None
        self.detector: Any = None
        self.predictor: Any = None
        self._face_cascade: Any = None
        self._face_alt_cascade: Any = None
        self._eye_cascade: Any = None
        self._smile_cascade: Any = None
        self._init_engine()

    def close(self) -> None:
        """Release underlying MediaPipe resources if initialized."""
        for attr in ("face_mesh", "mp_landmarker"):
            obj = getattr(self, attr, None)
            if obj is not None:
                setattr(self, attr, None)
                close_fn = getattr(obj, "close", None)
                if callable(close_fn):
                    try:
                        close_fn()
                    except Exception:
                        pass

    def __del__(self) -> None:
        self.close()

    def _init_engine(self) -> None:
        if self.requested_engine in ("grid", "contour"):
            self.engine = self.requested_engine
            return

        if self.requested_engine == "auto":
            self._init_opencv()
            self.engine = "auto"
            return

        if self.requested_engine == "dlib":
            if self._try_init_dlib():
                return
            logging.info("dlib unavailable or model missing; trying MediaPipe / OpenCV fallback.")

        if self.requested_engine in ("mediapipe", "dlib"):
            if self._try_init_mediapipe():
                return
            if self.requested_engine == "mediapipe" and self._try_init_dlib():
                return

        # Built-in OpenCV anatomical face + feature detector (always available offline)
        self._init_opencv()

    def _try_init_dlib(self) -> bool:
        try:
            dlib = importlib.import_module("dlib")

            model_path = _resolve_dlib_model_path()
            if model_path is not None:
                self.detector = dlib.get_frontal_face_detector()
                self.predictor = dlib.shape_predictor(model_path)
                self.engine = "dlib"
                return True
        except Exception:
            pass
        return False

    def _try_init_mediapipe(self) -> bool:
        try:
            mp = importlib.import_module("mediapipe")

            if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
                self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=True,
                    max_num_faces=1,
                    refine_landmarks=True,
                    min_detection_confidence=0.5,
                )
                self.engine = "mediapipe"
                return True

            task_path = _resolve_mediapipe_task_path()
            if task_path is not None and hasattr(mp, "tasks"):
                mp_python = importlib.import_module("mediapipe.tasks.python")
                mp_vision = importlib.import_module("mediapipe.tasks.python.vision")

                base_options = mp_python.BaseOptions(model_asset_path=task_path)
                options = mp_vision.FaceLandmarkerOptions(
                    base_options=base_options,
                    num_faces=1,
                )
                self.mp_landmarker = mp_vision.FaceLandmarker.create_from_options(options)
                self.engine = "mediapipe"
                return True
        except Exception as exc:
            logging.debug(f"MediaPipe init skipped: {exc}")
        return False

    def _init_opencv(self) -> None:
        self.engine = "opencv"
        cv2_data = getattr(cv2, "data", None)
        haar_dir = getattr(cv2_data, "haarcascades", "") if cv2_data is not None else ""
        if haar_dir:
            self._face_cascade = _load_cascade(os.path.join(haar_dir, "haarcascade_frontalface_default.xml"))
            self._face_alt_cascade = _load_cascade(os.path.join(haar_dir, "haarcascade_frontalface_alt2.xml"))
            self._eye_cascade = _load_cascade(os.path.join(haar_dir, "haarcascade_eye.xml"))
            self._smile_cascade = _load_cascade(os.path.join(haar_dir, "haarcascade_smile.xml"))

    def detect_landmarks(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray | None:
        if image_bgr is None or image_bgr.size == 0:
            return None
        if self.engine == "grid":
            h, w = image_bgr.shape[:2]
            return self._generate_grid_landmarks(w, h, include_boundary=include_boundary)
        if self.engine == "contour":
            return self._detect_contour_landmarks(image_bgr, include_boundary=include_boundary)
        if self.engine == "auto":
            return self._detect_auto(image_bgr, include_boundary=include_boundary)
        if self.engine == "dlib" and self.detector is not None and self.predictor is not None:
            pts = self._detect_dlib(image_bgr, include_boundary=include_boundary)
            if pts is not None:
                return pts
        if self.engine == "mediapipe":
            pts = self._detect_mediapipe(image_bgr, include_boundary=include_boundary)
            if pts is not None:
                return pts
        return self._detect_opencv(image_bgr, include_boundary=include_boundary)

    def _detect_mediapipe(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray | None:
        h, w = image_bgr.shape[:2]
        work_bgr, _, _ = _resize_for_detection(image_bgr)
        image_rgb = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2RGB)
        if self.face_mesh is not None:
            results = self.face_mesh.process(image_rgb)
            if not results.multi_face_landmarks:
                return None
            landmarks = [[float(pt.x * w), float(pt.y * h)] for pt in results.multi_face_landmarks[0].landmark]
        elif self.mp_landmarker is not None:
            mp = importlib.import_module("mediapipe")

            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
            res = self.mp_landmarker.detect(mp_img)
            if not res.face_landmarks:
                return None
            landmarks = [[float(pt.x * w), float(pt.y * h)] for pt in res.face_landmarks[0]]
        else:
            return None

        if include_boundary:
            landmarks.extend(boundary_points(w, h))
        return np.array(landmarks, dtype=np.float32)

    def _detect_dlib(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray | None:
        if not callable(self.detector) or not callable(self.predictor):
            return None
        h, w = image_bgr.shape[:2]
        work_bgr, sx, sy = _resize_for_detection(image_bgr)
        gray = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY)
        rects = self.detector(gray, 1)
        if len(rects) == 0:
            return None
        shape = self.predictor(gray, rects[0])
        landmarks = [[float(shape.part(i).x) * sx, float(shape.part(i).y) * sy] for i in range(68)]
        if include_boundary:
            landmarks.extend(boundary_points(w, h))
        return np.array(landmarks, dtype=np.float32)

    def _generate_grid_landmarks(self, w: int, h: int, *, include_boundary: bool = True) -> np.ndarray:
        """Generate a uniform 68-point Delaunay control mesh (+8 border anchors) for any image."""
        pts: list[list[float]] = []
        # 8x8 regular interior grid = 64 points
        for gy in range(8):
            ny = 0.08 + (gy / 7.0) * 0.84
            for gx in range(8):
                nx = 0.08 + (gx / 7.0) * 0.84
                pts.append([nx * w, ny * h])
        # 4 inner focal quad points = 68 total interior points
        for ny in (0.35, 0.65):
            for nx in (0.35, 0.65):
                pts.append([nx * w, ny * h])
        for p in pts:
            p[0] = float(np.clip(p[0], 1.0, max(1.0, w - 2.0)))
            p[1] = float(np.clip(p[1], 1.0, max(1.0, h - 2.0)))
        if include_boundary:
            pts.extend(boundary_points(w, h))
        return np.array(pts, dtype=np.float32)

    def _detect_contour_landmarks(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray:
        """Place 68 angularly ordered contour + radial + context control points on any object/scene."""
        h, w = image_bgr.shape[:2]
        work_bgr, _, _ = _resize_for_detection(image_bgr, max_dim=360)
        sh, sw = work_bgr.shape[:2]
        gray = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Combine border-contrast saliency and edge energy to locate dominant subject
        border_samples = np.concatenate([
            work_bgr[0, :, :],
            work_bgr[-1, :, :],
            work_bgr[:, 0, :],
            work_bgr[:, -1, :],
        ], axis=0)
        bg_med = np.median(border_samples, axis=0)
        diff = np.linalg.norm(work_bgr.astype(np.float32) - bg_med.astype(np.float32), axis=2)
        diff_u8 = np.clip(diff, 0, 255).astype(np.uint8)
        edges = cv2.Canny(blurred, 40, 130)
        edges_dil = cv2.dilate(edges, np.ones((5, 5), np.uint8), iterations=1)
        sal = np.maximum(diff_u8, edges_dil)

        _, mask = cv2.threshold(sal, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        cx_n, cy_n = 0.5, 0.5
        rx_n, ry_n = 0.36, 0.36
        # Precompute default elliptical radial profile per angle
        outer_radii = [1.0] * 24

        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = float(cv2.contourArea(largest))
            if area > (sw * sh) * 0.03:
                x, y, bw, bh = cv2.boundingRect(largest)
                m = cv2.moments(largest)
                if m["m00"] > 1e-3:
                    cx_n = float(np.clip((m["m10"] / m["m00"]) / max(1, sw), 0.18, 0.82))
                    cy_n = float(np.clip((m["m01"] / m["m00"]) / max(1, sh), 0.18, 0.82))
                else:
                    cx_n = float((x + bw * 0.5) / max(1, sw))
                    cy_n = float((y + bh * 0.5) / max(1, sh))
                rx_n = float(np.clip((bw * 0.52) / max(1, sw), 0.14, 0.45))
                ry_n = float(np.clip((bh * 0.52) / max(1, sh), 0.14, 0.45))

                # Measure normalized ray distances to contour points in 24 angular bins
                cpts = largest.reshape(-1, 2).astype(np.float32)
                dx_c = (cpts[:, 0] / max(1, sw) - cx_n) / max(0.05, rx_n)
                dy_c = (cpts[:, 1] / max(1, sh) - cy_n) / max(0.05, ry_n)
                angles = np.mod(np.arctan2(dy_c, dx_c), 2.0 * math.pi)
                radii = np.hypot(dx_c, dy_c)
                bins = np.floor((angles / (2.0 * math.pi)) * 24.0).astype(int) % 24
                for bi in range(24):
                    in_bin = radii[bins == bi]
                    if in_bin.size > 0:
                        outer_radii[bi] = float(np.clip(np.percentile(in_bin, 85), 0.45, 1.35))

        pts: list[list[float]] = []
        # 24 outer salient contour ring points (ordered 0..2pi)
        for i in range(24):
            ang = (i / 24.0) * (2.0 * math.pi)
            r = outer_radii[i]
            pts.append([
                (cx_n + rx_n * r * math.cos(ang)) * w,
                (cy_n + ry_n * r * math.sin(ang)) * h,
            ])
        # 16 mid radial ring points (0.62 radius)
        for i in range(16):
            ang = (i / 16.0) * (2.0 * math.pi)
            pts.append([
                (cx_n + rx_n * 0.62 * math.cos(ang)) * w,
                (cy_n + ry_n * 0.62 * math.sin(ang)) * h,
            ])
        # 12 inner core points (0.28 radius)
        for i in range(12):
            ang = (i / 12.0) * (2.0 * math.pi)
            pts.append([
                (cx_n + rx_n * 0.28 * math.cos(ang)) * w,
                (cy_n + ry_n * 0.28 * math.sin(ang)) * h,
            ])
        # 16 background/frame context grid points (4x4 = 16 -> total 68 interior points)
        for gy in range(4):
            ny = 0.08 + (gy / 3.0) * 0.84
            for gx in range(4):
                nx = 0.08 + (gx / 3.0) * 0.84
                pts.append([nx * w, ny * h])

        for p in pts:
            p[0] = float(np.clip(p[0], 1.0, max(1.0, w - 2.0)))
            p[1] = float(np.clip(p[1], 1.0, max(1.0, h - 2.0)))

        if include_boundary:
            pts.extend(boundary_points(w, h))
        return np.array(pts, dtype=np.float32)

    def _detect_auto(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray:
        """Auto topology: uses anatomical template if a face is detected, otherwise salient contour mesh."""
        work_bgr, sx, sy = _resize_for_detection(image_bgr)
        gray_small = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY)
        face_small = self._detect_face_box_opencv(gray_small)
        if face_small is not None:
            return self._detect_opencv(image_bgr, include_boundary=include_boundary)
        return self._detect_contour_landmarks(image_bgr, include_boundary=include_boundary)

    def _detect_face_box_opencv(self, gray: np.ndarray) -> tuple[int, int, int, int] | None:
        h, w = gray.shape[:2]
        eq = cv2.equalizeHist(gray)
        min_side = max(24, int(min(w, h) * 0.15))
        for cascade in (self._face_cascade, self._face_alt_cascade):
            if cascade is None or cascade.empty():
                continue
            for scale, neigh in ((1.08, 5), (1.05, 3)):
                faces = cascade.detectMultiScale(eq, scaleFactor=scale, minNeighbors=neigh, minSize=(min_side, min_side))
                if len(faces) > 0:
                    # Pick largest face
                    fx, fy, fw, fh = max(faces, key=lambda r: int(r[2]) * int(r[3]))
                    return int(fx), int(fy), int(fw), int(fh)
        return None

    def _detect_opencv(self, image_bgr: np.ndarray, *, include_boundary: bool = True) -> np.ndarray:
        """Generate a 68-point canonical anatomical/feature landmark set using OpenCV cascades + refinement.

        Runs cascades on a fast downscaled buffer (<=640 px) and maps coordinates back cleanly
        to full resolution so high-res images never stall the UI or workers.
        """
        h, w = image_bgr.shape[:2]
        work_bgr, sx, sy = _resize_for_detection(image_bgr)
        gray = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY)
        face_small = self._detect_face_box_opencv(gray)

        if face_small is not None:
            sfx, sfy, sfw, sfh = face_small
            fx = int(round(sfx * sx))
            fy = int(round(sfy * sy))
            fw = max(8, int(round(sfw * sx)))
            fh = max(8, int(round(sfh * sy)))
        else:
            sfx, sfy, sfw, sfh = 0, 0, 0, 0
            # Salient region / centered fallback box for non-face stimuli or stylized images
            fx = int(w * 0.18)
            fy = int(h * 0.14)
            fw = int(w * 0.64)
            fh = int(h * 0.72)

        # Default centers relative to (fx, fy, fw, fh)
        lex = fx + 0.31 * fw
        ley = fy + 0.38 * fh
        rex = fx + 0.69 * fw
        rey = fy + 0.38 * fh
        mx = fx + 0.50 * fw
        my = fy + 0.76 * fh
        mw = 0.36 * fw
        mh = 0.12 * fh

        # Refine eye centers inside upper face ROI if cascade is available (using fast downscaled gray)
        if face_small is not None and self._eye_cascade is not None and not self._eye_cascade.empty():
            upper_h = max(10, int(sfh * 0.60))
            roi_upper = gray[sfy : sfy + upper_h, sfx : sfx + sfw]
            if roi_upper.size > 0:
                eyes = self._eye_cascade.detectMultiScale(
                    roi_upper,
                    scaleFactor=1.08,
                    minNeighbors=4,
                    minSize=(max(8, int(sfw * 0.12)), max(6, int(sfh * 0.08))),
                )
                left_cands = []
                right_cands = []
                for ex, ey, ew, eh in eyes:
                    cx_e = (sfx + ex + ew * 0.5) * sx
                    cy_e = (sfy + ey + eh * 0.5) * sy
                    if cx_e < fx + fw * 0.5:
                        left_cands.append((cx_e, cy_e, ew * eh))
                    else:
                        right_cands.append((cx_e, cy_e, ew * eh))
                if left_cands:
                    best_l = max(left_cands, key=lambda c: c[2])
                    lex, ley = best_l[0], best_l[1]
                if right_cands:
                    best_r = max(right_cands, key=lambda c: c[2])
                    rex, rey = best_r[0], best_r[1]

        # Refine mouth center inside lower face ROI if cascade is available (using fast downscaled gray)
        if face_small is not None and self._smile_cascade is not None and not self._smile_cascade.empty():
            y0 = sfy + int(sfh * 0.55)
            roi_lower = gray[y0 : sfy + sfh, sfx : sfx + sfw]
            if roi_lower.size > 0:
                smiles = self._smile_cascade.detectMultiScale(
                    roi_lower,
                    scaleFactor=1.15,
                    minNeighbors=12,
                    minSize=(max(12, int(sfw * 0.22)), max(8, int(sfh * 0.08))),
                )
                if len(smiles) > 0:
                    sx_s, sy_s, sw_s, sh_s = max(smiles, key=lambda r: int(r[2]) * int(r[3]))
                    mx = (sfx + sx_s + sw_s * 0.5) * sx
                    my = (y0 + sy_s + sh_s * 0.5) * sy
                    mw = np.clip(sw_s * sx, 0.25 * fw, 0.50 * fw)
                    mh = np.clip(sh_s * sy * 0.65, 0.08 * fh, 0.20 * fh)

        pts: list[list[float]] = []
        cx = (lex + rex) * 0.5
        eye_y = (ley + rey) * 0.5
        eye_dist = max(12.0, float(rex - lex))

        # 0..16: Jawline contour (17 points from left temple around chin to right temple)
        for i in range(17):
            t = (i / 16.0) * math.pi  # 0 to pi
            jx = cx - (fw * 0.48) * math.cos(t)
            jy = eye_y + (fh * 0.58) * math.sin(t) ** 0.85
            pts.append([jx, jy])

        # 17..21: Left eyebrow (5 points)
        ew_r = eye_dist * 0.34
        for i in range(5):
            u = (i / 4.0) - 0.5
            bx = lex + u * ew_r * 1.4
            by = ley - fh * 0.10 - math.cos(u * math.pi) * (fh * 0.025)
            pts.append([bx, by])

        # 22..26: Right eyebrow (5 points)
        for i in range(5):
            u = (i / 4.0) - 0.5
            bx = rex + u * ew_r * 1.4
            by = rey - fh * 0.10 - math.cos(u * math.pi) * (fh * 0.025)
            pts.append([bx, by])

        # 27..30: Nose bridge (4 vertical points)
        nose_top_y = eye_y + fh * 0.02
        nose_tip_y = eye_y + (my - eye_y) * 0.60
        for i in range(4):
            v = i / 3.0
            pts.append([cx, nose_top_y + v * (nose_tip_y - nose_top_y)])

        # 31..35: Lower nose / nostrils (5 points)
        nw = eye_dist * 0.42
        for i in range(5):
            u = (i / 4.0) - 0.5
            pts.append([cx + u * nw, nose_tip_y + fh * 0.03 * (1.0 - abs(u))])

        # 36..41: Left eye (6 points clockwise)
        erx = eye_dist * 0.22
        ery = fh * 0.035
        for ang_deg in (180, 125, 55, 0, -55, -125):
            rad = math.radians(ang_deg)
            pts.append([lex + erx * math.cos(rad), ley - ery * math.sin(rad)])

        # 42..47: Right eye (6 points clockwise)
        for ang_deg in (180, 125, 55, 0, -55, -125):
            rad = math.radians(ang_deg)
            pts.append([rex + erx * math.cos(rad), rey - ery * math.sin(rad)])

        # 48..59: Outer mouth contour (12 points)
        for i in range(12):
            ang = math.pi - (i / 12.0) * (2.0 * math.pi)
            pts.append([mx + (mw * 0.5) * math.cos(ang), my - (mh * 0.5) * math.sin(ang)])

        # 60..67: Inner mouth contour (8 points)
        for i in range(8):
            ang = math.pi - (i / 8.0) * (2.0 * math.pi)
            pts.append([mx + (mw * 0.32) * math.cos(ang), my - (mh * 0.25) * math.sin(ang)])

        # Clamp all points inside image bounds
        for p in pts:
            p[0] = float(np.clip(p[0], 1.0, max(1.0, w - 2.0)))
            p[1] = float(np.clip(p[1], 1.0, max(1.0, h - 2.0)))

        if include_boundary:
            pts.extend(boundary_points(w, h))
        return np.array(pts, dtype=np.float32)
