import os
import traceback

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal

from domain.morph.alpha_blender import get_alpha
from domain.morph.delaunay_triangulator import calculate_delaunay_triangles, get_mean_landmarks
from domain.morph.metadata_writer import write_metadata
from domain.morph.morph_engine import MorphEngine
from utils.translations import tr

class StaticMorphWorker(QObject):
    progress = Signal(int, int)
    finished = Signal(bool, str)
    log = Signal(str, str)

    def __init__(
        self,
        img1_path,
        img2_path,
        output_dir,
        steps=11,
        engine="mediapipe",
        align=False,
        easing="linear",
        manual_points_a=None,
        manual_points_b=None,
    ):
        super().__init__()
        self.img1_path = img1_path
        self.img2_path = img2_path
        self.output_dir = output_dir
        self.steps = steps
        self.engine_name = engine
        self.align = align
        self.easing = easing
        self.manual_points_a = manual_points_a or []
        self.manual_points_b = manual_points_b or []
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            self.log.emit(tr("morph_worker_static_started").format(steps=self.steps), "info")
            engine = MorphEngine(self.engine_name)
            img1 = cv2.imread(self.img1_path)
            img2 = cv2.imread(self.img2_path)
            if img1 is None or img2 is None:
                self.finished.emit(False, tr("morph_worker_images_unreadable"))
                return

            if self.manual_points_a and self.manual_points_b:
                lm1 = np.array(self.manual_points_a, dtype=np.float32)
                lm2 = np.array(self.manual_points_b, dtype=np.float32)
            else:
                lm1 = engine.get_landmarks(img1)
                lm2 = engine.get_landmarks(img2)
                if lm1 is None or lm2 is None:
                    self.finished.emit(False, tr("morph_worker_face_not_detected"))
                    return

            if self.align:
                img1, img2, lm1, lm2 = engine.align_faces(img1, img2, lm1, lm2)

            os.makedirs(self.output_dir, exist_ok=True)
            triangles = calculate_delaunay_triangles(get_mean_landmarks(lm1, lm2))
            alphas, frames_meta = [], []
            for i in range(self.steps):
                if self._is_cancelled:
                    self.finished.emit(False, tr("morph_worker_cancelled"))
                    return
                alpha = get_alpha(i, self.steps, self.easing)
                frame = engine.generate_morph_frame(img1, img2, alpha, lm1, lm2, triangles)
                filename = f"morph_{i:02d}_alpha{alpha:.2f}.png"
                cv2.imwrite(os.path.join(self.output_dir, filename), frame)
                alphas.append(float(alpha))
                frames_meta.append({"index": i, "alpha": float(alpha), "filename": filename})
                self.progress.emit(i + 1, self.steps)

            write_metadata(
                os.path.join(self.output_dir, "morph_metadata.json"),
                {
                    "type": "static",
                    "engine": engine.engine_name,
                    "source_A": os.path.basename(self.img1_path),
                    "source_B": os.path.basename(self.img2_path),
                    "steps": self.steps,
                    "easing": self.easing,
                    "aligned": self.align,
                    "alpha_values": alphas,
                    "frames": frames_meta,
                },
            )
            self.finished.emit(True, self.output_dir)
        except Exception as e:
            self.log.emit(tr("morph_worker_error").format(error=e), "err")
            self.finished.emit(False, str(e))

