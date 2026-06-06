import os

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal

from domain.morph.alpha_blender import get_alpha
from domain.morph.delaunay_triangulator import calculate_delaunay_triangles, get_mean_landmarks
from domain.morph.metadata_writer import write_metadata
from domain.morph.morph_engine import MorphEngine
from utils.translations import tr

class DynamicMorphWorker(QObject):
    progress = Signal(int, int)
    finished = Signal(bool, str)
    log = Signal(str, str)

    FORMAT_MP4 = "mp4"
    FORMAT_GIF = "gif"

    def __init__(
        self,
        img1_path,
        img2_path,
        output_dir,
        fps=25,
        duration_ms=1000,
        engine="mediapipe",
        align=False,
        easing="linear",
        ping_pong=False,
        manual_points_a=None,
        manual_points_b=None,
        output_format: str = "mp4",
        gif_loop: int = 0,
    ):
        super().__init__()
        self.img1_path = img1_path
        self.img2_path = img2_path
        self.output_dir = output_dir
        self.fps = fps
        self.duration_ms = duration_ms
        self.engine_name = engine
        self.align = align
        self.easing = easing
        self.ping_pong = ping_pong
        self.manual_points_a = manual_points_a or []
        self.manual_points_b = manual_points_b or []
        self.output_format = output_format.lower().strip()
        self.gif_loop = max(0, int(gif_loop))
        self.use_poisson: bool = False
        self.target_size: tuple[int, int] | None = None
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            one_way = max(1, int((self.duration_ms / 1000.0) * self.fps))
            total_frames = one_way * 2 if self.ping_pong else one_way
            self.log.emit(tr("morph_worker_dynamic_started").format(fps=self.fps, duration=self.duration_ms), "info")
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
            h, w = img1.shape[:2]

            # Collect frames
            frames_bgr: list[np.ndarray] = []
            frame_timing = []
            for i in range(total_frames):
                if self._is_cancelled:
                    self.finished.emit(False, tr("morph_worker_cancelled"))
                    return
                if self.ping_pong:
                    alpha = get_alpha(i, one_way, self.easing) if i < one_way else 1.0 - get_alpha(i - one_way, one_way, self.easing)
                else:
                    alpha = get_alpha(i, total_frames, self.easing)
                frame = engine.generate_morph_frame(img1, img2, alpha, lm1, lm2, triangles, use_poisson=self.use_poisson)
                if self.target_size is not None:
                    frame = cv2.resize(frame, self.target_size, interpolation=cv2.INTER_LANCZOS4)
                frames_bgr.append(frame)
                frame_timing.append({"frame": i, "time_ms": round((i / float(self.fps)) * 1000.0, 2), "alpha": float(alpha)})
                self.progress.emit(i + 1, total_frames)

            if frames_bgr:
                fh, fw = frames_bgr[0].shape[:2]
            else:
                fh, fw = h, w
            if self.output_format == self.FORMAT_GIF:
                output_path = self._write_gif(frames_bgr)
            else:
                output_path = self._write_mp4(frames_bgr, fw, fh)

            write_metadata(
                os.path.join(self.output_dir, "morph_metadata.json"),
                {
                    "type": "dynamic",
                    "format": self.output_format,
                    "engine": engine.engine_name,
                    "source_A": os.path.basename(self.img1_path),
                    "source_B": os.path.basename(self.img2_path),
                    "fps": self.fps,
                    "duration_ms": self.duration_ms,
                    "total_frames": total_frames,
                    "ping_pong": self.ping_pong,
                    "easing": self.easing,
                    "aligned": self.align,
                    "frame_timing": frame_timing,
                },
            )
            self.finished.emit(True, output_path)
        except Exception as e:
            self.log.emit(tr("morph_worker_error").format(error=e), "err")
            self.finished.emit(False, str(e))

    def _write_mp4(self, frames_bgr: list, w: int, h: int) -> str:
        mp4_path = os.path.join(self.output_dir, "dynamic_morph.mp4")
        writer = cv2.VideoWriter(
            mp4_path,
            cv2.VideoWriter_fourcc(*"mp4v"),
            float(self.fps),
            (w, h),
        )
        for frame in frames_bgr:
            writer.write(frame)
        writer.release()
        return mp4_path

    def _write_gif(self, frames_bgr: list) -> str:
        try:
            import imageio  # noqa: PLC0415
        except ImportError:
            raise RuntimeError(tr("morph_worker_gif_no_imageio"))

        gif_path = os.path.join(self.output_dir, "dynamic_morph.gif")
        duration_per_frame = 1.0 / max(1, self.fps)
        self.log.emit(
            tr("morph_worker_gif_started").format(frames=len(frames_bgr), fps=self.fps),
            "info",
        )
        frames_rgb = [cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in frames_bgr]
        imageio.v3.imwrite(
            gif_path,
            frames_rgb,
            loop=self.gif_loop,
            duration=duration_per_frame,
            plugin="pillow",
        )
        self.log.emit(tr("morph_worker_gif_saved").format(path=gif_path), "info")
        return gif_path

