import logging
import os
import sys
from pathlib import Path

import cv2
import numpy as np

def _resolve_dlib_model_path() -> str | None:
    """Search for the dlib 68-landmark model in common locations."""
    filename = "shape_predictor_68_face_landmarks.dat"
    module_dir = Path(__file__).resolve().parent
    candidates = [
        module_dir / "models" / filename,
        module_dir.parent.parent.parent / "models" / filename,
    ]
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "models" / filename)
    candidates.append(Path(os.getcwd()) / "models" / filename)
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return None

class LandmarkDetector:
    def __init__(self, engine="mediapipe"):
        self.engine = str(engine or "mediapipe").lower()
        self.face_mesh = None
        self.detector = None
        self.predictor = None
        self._init_engine()

    def _init_engine(self) -> None:
        if self.engine == "dlib":
            try:
                import dlib

                self.detector = dlib.get_frontal_face_detector()
                model_path = _resolve_dlib_model_path()
                if model_path is not None:
                    self.predictor = dlib.shape_predictor(model_path)
                    return
                logging.warning("dlib predictor not found, falling back to mediapipe.")
            except Exception:
                logging.warning("dlib unavailable, falling back to mediapipe.")

        self.engine = "mediapipe"
        try:
            import mediapipe as mp

            self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
            )
        except Exception as mp_exc:
            logging.warning(f"MediaPipe unavailable: {mp_exc}. Falling back to dlib.")
            # Try dlib fallback
            try:
                import dlib

                self.engine = "dlib"
                self.detector = dlib.get_frontal_face_detector()
                model_path = _resolve_dlib_model_path()
                if model_path is not None:
                    self.predictor = dlib.shape_predictor(model_path)
                    logging.info("dlib fallback loaded successfully.")
                    return
                else:
                    logging.error("dlib model not found.")
            except Exception as dlib_exc:
                logging.error(f"dlib fallback also failed: {dlib_exc}")
            # Both failed
            raise RuntimeError(
                "Face detection engines unavailable. "
                "Install MediaPipe: `pip install mediapipe` or "
                "install dlib + download shape_predictor_68_face_landmarks.dat"
            ) from mp_exc

    def detect_landmarks(self, image_bgr):
        if self.engine == "dlib" and self.detector is not None and self.predictor is not None:
            return self._detect_dlib(image_bgr)
        return self._detect_mediapipe(image_bgr)

    def _detect_mediapipe(self, image_bgr):
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(image_rgb)
        if not results.multi_face_landmarks:
            return None
        h, w, _ = image_bgr.shape
        landmarks = [[int(pt.x * w), int(pt.y * h)] for pt in results.multi_face_landmarks[0].landmark]
        landmarks.extend(
            [[0, 0], [w // 2, 0], [w - 1, 0], [0, h // 2], [w - 1, h // 2], [0, h - 1], [w // 2, h - 1], [w - 1, h - 1]]
        )
        return np.array(landmarks, np.float32)

    def _detect_dlib(self, image_bgr):
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        rects = self.detector(gray, 1)
        if len(rects) == 0:
            return None
        shape = self.predictor(gray, rects[0])
        landmarks = [[shape.part(i).x, shape.part(i).y] for i in range(68)]
        h, w, _ = image_bgr.shape
        landmarks.extend(
            [[0, 0], [w // 2, 0], [w - 1, 0], [0, h // 2], [w - 1, h // 2], [0, h - 1], [w // 2, h - 1], [w - 1, h - 1]]
        )
        return np.array(landmarks, np.float32)

