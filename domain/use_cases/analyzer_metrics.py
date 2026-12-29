"""
Image analysis metrics (OpenCV / NumPy / SciPy) extracted from AnalysisWorker.

ONNX session wiring is in `analysis_model_loader`; per-image ONNX/YOLO/seg branches are
`merge_onnx_branch_columns_into_row`. OpenCV saliency vs numpy fallback is `saliency_map_from_opencv_or_numpy`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Set

_logger = logging.getLogger(__name__)

import cv2
import numpy as np
from PIL import Image as PILImage
from PIL.ExifTags import TAGS
from scipy import stats
from skimage.measure import shannon_entropy

PILImage.MAX_IMAGE_PIXELS = 2 * 89478485

_IMAGENET_1K_CACHE: list[str] | None = None

def _imagenet_1k_class_names() -> list[str]:
    """
    ImageNet-1k readable labels in **torchvision / PyTorch hub** class index order
    (same order as typical MobileNet / ResNet ONNX heads). Empty list if the
    bundled ``domain/data/imagenet1k_classes.txt`` is missing.
    """
    global _IMAGENET_1K_CACHE
    if _IMAGENET_1K_CACHE is not None:
        return _IMAGENET_1K_CACHE
    path = Path(__file__).resolve().parent.parent / "data" / "imagenet1k_classes.txt"
    if not path.is_file():
        _IMAGENET_1K_CACHE = []
        return _IMAGENET_1K_CACHE
    text = path.read_text(encoding="utf-8")
    names = [ln.strip() for ln in text.splitlines() if ln.strip()]
    _IMAGENET_1K_CACHE = names
    return _IMAGENET_1K_CACHE

def get_naps_categories(num_classes: int) -> list[str]:
    """
    Display names for classifier outputs. Small NAPS-style heads use Turkish
    buckets; **1000-way ImageNet** heads use bundled English ImageNet-1k names
    (so Excel shows ``tench``, ``goldfish``, … instead of ``sınıf_971``).
    """
    imagenet = _imagenet_1k_class_names()
    if len(imagenet) == 1000:
        if num_classes == 1000:
            return list(imagenet)
        if num_classes == 1001:
            return ["arkaplan"] + list(imagenet)

    base_4 = ["doğa", "yapı", "nesne", "insan"]
    extended_9 = ["doğa", "şehir", "iç mekan", "insanlar", "hayvanlar",
                  "yiyecek", "sanat", "araç", "diğer"]
    detailed_21 = [
        "doğa_manzara", "doğa_bitki", "şehir_sokak", "şehir_mimari",
        "iç_mekan_ev", "iç_mekan_ofis", "iç_mekan_ticari",
        "insan_portre", "insan_grup", "insan_aksiyon",
        "hayvan_vahşi", "hayvan_evcil", "hayvan_kuş",
        "yiyecek_yemek", "yiyecek_içecek", "yiyecek_tatlı",
        "sanat_resim", "sanat_heykel", "sanat_gösteri",
        "araç_kara", "araç_hava_deniz",
    ]
    if num_classes <= 4:
        return base_4[:num_classes]
    if num_classes <= 9:
        return extended_9[:num_classes]
    if num_classes <= 21:
        return detailed_21[:num_classes]
    return extended_9 + [f"Sınıf_{i}" for i in range(9, num_classes)]

def compute_sf_slope(
    gray: np.ndarray,
    min_pixels_per_bin: int = 100,
    fit_range_nyquist: tuple[float, float] = (0.01, 0.8),
) -> float:
    """
    Radial log–log regression on FFT amplitude with uniform frequency sampling.

    Implements log-spaced frequency bins following Field (1987) for reliable
    1/f slope estimation in natural image statistics. Uses heteroscedasticity-
    aware weighted regression to account for varying pixel counts per annulus.

    Parameters
    ----------
    gray : np.ndarray
        Grayscale image [0–1] for FFT analysis.
    min_pixels_per_bin : int
        Minimum pixel count required per frequency bin for reliable mean estimation.
        Default 100 ensures statistical stability (Field, 1987).
    fit_range_nyquist : tuple[float, float]
        Normalized frequency range (as fraction of Nyquist) for regression fitting.
        Default (0.05, 0.5) excludes low-frequency artifacts and high-frequency noise.

    Returns
    -------
    float
        1/f slope estimate (typically negative, around -1.0 for natural images).
        Returns NaN if insufficient valid bins for regression.

    References
    ----------
    Field, D. J. (1987). Relations between the statistics of natural images
        and the response properties of cortical cells. JOSA A, 4(12), 2379-2394.
    Ruderman, D. L. (1994). The statistics of natural images. Network, 5(4), 517-548.
    """
    gray_f = np.asarray(gray, dtype=np.float64)
    H, W = gray_f.shape
    if min(H, W) < 4:
        return float("nan")

    # Remove DC mean and apply separable 2D Hann window to suppress spectral leakage
    gray_zm = gray_f - float(np.mean(gray_f))
    if float(np.std(gray_zm)) < 1e-12:
        return float("nan")
    win = np.outer(np.hanning(H), np.hanning(W))
    gray_w = gray_zm * win

    f2d = np.fft.fftshift(np.fft.fft2(gray_w))
    amp = np.abs(f2d)

    # Isotropic normalized Nyquist frequency grid [0..1 per axis]
    fx = np.fft.fftshift(np.fft.fftfreq(W)) * 2.0
    fy = np.fft.fftshift(np.fft.fftfreq(H)) * 2.0
    FX, FY = np.meshgrid(fx, fy)
    f_nyq = np.sqrt(FX ** 2 + FY ** 2)

    max_nyq = 1.0
    min_r_px = max(1, min(H, W) // 2)
    f_min = max(1.0 / float(min_r_px), 1e-3)

    # Log-spaced bins across normalized Nyquist range (~4 bins per octave)
    n_bins = max(10, int(np.log2(max(min_r_px, 2))) * 4)
    log_bins = np.logspace(np.log10(f_min), np.log10(max_nyq), n_bins)

    mean_amps = []
    bin_centers = []
    bin_weights = []

    for i in range(len(log_bins) - 1):
        r_low, r_high = log_bins[i], log_bins[i + 1]
        mask = (f_nyq >= r_low) & (f_nyq < r_high)
        pixel_count = int(mask.sum())

        if pixel_count >= min_pixels_per_bin:
            bin_mean = float(amp[mask].mean())
            if bin_mean > 1e-12:
                mean_amps.append(bin_mean)
                # Geometric mean of bin edges for center frequency
                bin_centers.append(np.sqrt(r_low * r_high))
                bin_weights.append(pixel_count)

    if len(mean_amps) < 5:
        return float("nan")

    mean_amps_arr = np.asarray(mean_amps, dtype=np.float64)
    bin_centers_arr = np.asarray(bin_centers, dtype=np.float64)
    bin_weights_arr = np.asarray(bin_weights, dtype=np.float64)

    # Filter to specified normalized frequency range
    f_low, f_high = fit_range_nyquist
    valid_mask = (bin_centers_arr >= f_low) & (bin_centers_arr <= f_high)

    if int(valid_mask.sum()) < 5:
        return float("nan")

    mean_amps_arr = mean_amps_arr[valid_mask]
    bin_centers_arr = bin_centers_arr[valid_mask]
    bin_weights_arr = bin_weights_arr[valid_mask]

    # Weighted regression accounting for heteroscedasticity
    log_freqs = np.log10(bin_centers_arr)
    log_amps = np.log10(mean_amps_arr)

    weights = bin_weights_arr / bin_weights_arr.sum()
    w_mean_x = float(np.average(log_freqs, weights=weights))
    w_mean_y = float(np.average(log_amps, weights=weights))

    numerator = float(np.sum(weights * (log_freqs - w_mean_x) * (log_amps - w_mean_y)))
    denominator = float(np.sum(weights * (log_freqs - w_mean_x) ** 2))

    if denominator < 1e-12:
        return float("nan")

    return float(numerator / denominator)

def _compute_blur_metric_normalized(
    gray: np.ndarray,
    image_ppd: float = 30.0,
) -> dict[str, float]:
    """
    Normalized-Laplacian heuristic sharpness index with local contrast-gain control.

    Returns a resolution-scaled sharpness score, a heuristic quality category,
    and an uncalibrated heuristic distance indicator (``Blur_JND_Estimate``,
    retained for column compatibility — not a psychophysically measured JND).
    """
    # Scale float [0, 1] inputs only; preserve dark uint8 images (e.g. max == 1)
    if np.issubdtype(gray.dtype, np.floating) and float(np.max(gray)) <= 1.0:
        gray_u8 = np.clip(gray * 255.0, 0.0, 255.0).astype(np.uint8)
    else:
        gray_u8 = np.clip(gray, 0, 255).astype(np.uint8)

    # Normalize to standard resolution (30 ppd is common in vision science)
    standard_ppd = 30.0
    scale_factor = image_ppd / standard_ppd

    # Resize if resolution differs significantly (>20%)
    if abs(scale_factor - 1.0) > 0.2:
        new_h = max(1, int(gray_u8.shape[0] / scale_factor))
        new_w = max(1, int(gray_u8.shape[1] / scale_factor))
        gray_norm = cv2.resize(gray_u8, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        gray_norm = gray_u8.copy()

    gray_f = gray_norm.astype(np.float64)
    # Laplacian response
    lap = cv2.Laplacian(gray_f, cv2.CV_64F)

    # Local normalization by local contrast (gain control, 15x15 window)
    local_mean = cv2.blur(gray_f, (15, 15))
    local_var = np.maximum(0.0, cv2.blur((gray_f - local_mean) ** 2, (15, 15)))
    local_std = np.sqrt(local_var) + 1e-6

    # Normalized blur response (resolution invariant)
    normalized_response = np.abs(lap) / local_std

    # Mean normalized response as blur score
    blur_score = float(np.mean(normalized_response))

    # JND-calibrated categorical thresholds
    # Conservative estimates from blur discrimination literature
    # < 1.5: Severe blur (multiple JNDs above threshold)
    # 1.5-2.5: Slight blur (1-2 JNDs)
    # 2.5-4.0: Acceptable (near threshold)
    # > 4.0: Sharp (below detection threshold)
    if blur_score < 1.5:
        quality = "severely_blurred"
        jnd_estimate = (4.0 - blur_score) / 0.5
    elif blur_score < 2.5:
        quality = "slightly_blurred"
        jnd_estimate = (4.0 - blur_score) / 0.5
    elif blur_score < 4.0:
        quality = "acceptable"
        jnd_estimate = (4.0 - blur_score) / 0.5
    else:
        quality = "sharp"
        jnd_estimate = 0.0

    return {
        "Blur_Score_Normalized": round(blur_score, 4),
        "Blur_Quality_Category": quality,
        "Blur_JND_Estimate": round(max(0.0, jnd_estimate), 2),
    }

def itti_koch_saliency_numpy(
    bgr: np.ndarray,
    image_ppd: float = 30.0,
) -> np.ndarray:
    """
    Physiologically-calibrated Itti-Koch saliency model.

    Implements center-surround mechanisms with PPD-calibrated scales
    and physiologically-correct opponent color channels per Itti et al. (1998).
    Orientation features use Gabor kernels tuned to 4 cpd (optimal for V1 simple cells).

    Parameters
    ----------
    bgr : np.ndarray
        Input BGR image (uint8 or float).
    image_ppd : float
        Image resolution in pixels per degree for scale calibration.
        Default 30 ppd is typical for vision science experiments.

    Returns
    -------
    np.ndarray
        Saliency map [0-1] as float32.

    References
    ----------
    Itti, L., Koch, C., & Niebur, E. (1998). A model of saliency-based visual
        attention for rapid scene analysis. IEEE TPAMI, 20(11), 1254-1259.
    Itti, L., & Koch, C. (2001). Computational modelling of visual attention.
        Nature Reviews Neuroscience, 2(3), 194-203.
    """
    bgr_f = bgr.astype(np.float32) / 255.0
    b, g, r = bgr_f[:, :, 0], bgr_f[:, :, 1], bgr_f[:, :, 2]

    # Intensity channel (I)
    intensity = (r + g + b) / 3.0

    # Itti, Koch & Niebur (1998) opponent color channels:
    # decoupled from low-luminance regions (< 10% max intensity) and normalized by I.
    max_i = float(np.max(intensity))
    lum_mask = intensity > (0.1 * max_i) if max_i > 1e-9 else np.zeros_like(intensity, dtype=bool)
    i_safe = np.where(lum_mask, intensity, 1.0)

    R = np.where(lum_mask, np.maximum(0.0, (r - (g + b) / 2.0) / i_safe), 0.0)
    G = np.where(lum_mask, np.maximum(0.0, (g - (r + b) / 2.0) / i_safe), 0.0)
    B = np.where(lum_mask, np.maximum(0.0, (b - (r + g) / 2.0) / i_safe), 0.0)
    Y = np.where(
        lum_mask,
        np.maximum(0.0, ((r + g) / 2.0 - np.abs(r - g) / 2.0 - b) / i_safe),
        0.0,
    )

    # Red-green and blue-yellow double-opponency channels
    rg = R - G
    by = B - Y

    def center_surround_ppd(ch: np.ndarray, ppd: float) -> np.ndarray:
        """
        PPD-calibrated center-surround with dyadic scales.

        Classic scales: center sigmas at 2°, 4°, 8° with c/s ratios 2:1 and 3:1
        per Itti et al. (1998).
        """
        out = np.zeros_like(ch, dtype=np.float32)

        # Convert degrees to pixels
        base_sigmas_deg = [2.0, 4.0, 8.0]
        center_surround_pairs = []
        for c_deg in base_sigmas_deg:
            c_px = c_deg * ppd
            if c_px >= 1.0:
                # 2:1 and 3:1 center-surround ratios
                center_surround_pairs.append((c_px, c_px * 2.0))
                center_surround_pairs.append((c_px, c_px * 3.0))

        if not center_surround_pairs:
            # Fallback to pixel-based scales if PPD is very low
            center_surround_pairs = [(2.0, 4.0), (3.0, 9.0), (4.0, 12.0)]

        for c_sigma, s_sigma in center_surround_pairs:
            # Ensure minimum practical kernel size
            c_sigma = max(c_sigma, 1.0)
            s_sigma = max(s_sigma, c_sigma + 1.0)

            c = cv2.GaussianBlur(ch, (0, 0), c_sigma)
            s = cv2.GaussianBlur(ch, (0, 0), s_sigma)

            # Across-scale difference (interpolate surround to center scale)
            if s.shape != ch.shape:
                s = cv2.resize(s, ch.shape[::-1])
            d = np.abs(c - s)

            # Local normalization per map
            mn, mx = d.min(), d.max()
            if mx > mn:
                d = (d - mn) / (mx - mn)
            out += d

        return out / len(center_surround_pairs) if center_surround_pairs else out

    def orientation_map_ppd(ch: np.ndarray, ppd: float) -> np.ndarray:
        """
        Gabor orientation features tuned to 4 cpd (optimal for V1 simple cells).
        """
        omap = np.zeros_like(ch, dtype=np.float32)

        # 4 cycles per degree is optimal for V1 spatial frequency tuning
        target_cpd = 4.0
        lambda_px = ppd / target_cpd  # Wavelength in pixels

        # Ensure reasonable Gabor size (at least 6 wavelengths wide)
        kernel_size = max(21, int(6 * lambda_px))
        if kernel_size % 2 == 0:
            kernel_size += 1

        # Sigma = 0.8 * lambda (standard Gabor relationship)
        sigma = lambda_px * 0.8

        for angle in [0, 45, 90, 135]:
            kern = cv2.getGaborKernel(
                (kernel_size, kernel_size),
                sigma,
                np.radians(angle),
                lambda_px,
                0.5,  # aspect ratio
                0,    # phase (0 = even symmetric)
                ktype=cv2.CV_32F
            )
            filtered = np.abs(cv2.filter2D(ch, cv2.CV_32F, kern))
            omap += filtered

        # Normalize orientation map
        mn, mx = omap.min(), omap.max()
        return (omap - mn) / (mx - mn + 1e-9) if mx > mn else omap

    # Compute feature conspicuity maps
    cs_intensity = center_surround_ppd(intensity, image_ppd)
    cs_rg = center_surround_ppd(rg, image_ppd)
    cs_by = center_surround_ppd(by, image_ppd)
    orientation = orientation_map_ppd(intensity, image_ppd)

    # Linear combination with equal weights (standard Itti-Koch)
    sal = (cs_intensity + cs_rg + cs_by + orientation) / 4.0

    # Final Gaussian smoothing with scale appropriate for viewing
    blur_sigma = max(1.0, image_ppd / 15.0)  # ~2 degrees equivalent
    ksize = int(6 * blur_sigma)
    if ksize % 2 == 0:
        ksize += 1
    ksize = max(3, ksize)
    sal = cv2.GaussianBlur(sal, (ksize, ksize), blur_sigma)

    # Global normalization to [0, 1]
    mn, mx = sal.min(), sal.max()
    return ((sal - mn) / (mx - mn + 1e-9)).astype(np.float32)

def saliency_row_from_map(smap: np.ndarray, H: int, W: int) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    row["Saliency_Peak"] = round(float(np.max(smap)), 4)
    row["Saliency_Mean"] = round(float(np.mean(smap)), 4)
    row["Saliency_StdDev"] = round(float(np.std(smap)), 4)
    ch, cw = H // 4, W // 4
    center_region = smap[ch:H - ch, cw:W - cw]
    row["Saliency_Center_Bias"] = round(
        float(np.mean(center_region)) / (float(np.mean(smap)) + 1e-9), 4)
    return row

def exif_row_from_path(img_path: Path) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    try:
        with PILImage.open(img_path) as pil_img:
            exif_raw = pil_img.getexif()
            if exif_raw:
                for tag_id, value in exif_raw.items():
                    tag = TAGS.get(tag_id, tag_id)
                    if tag in ("Make", "Model", "DateTime",
                               "ExposureTime", "ISOSpeedRatings"):
                        row[f"EXIF_{tag}"] = str(value)
    except Exception as e:
        _logger.warning("EXIF extraction failed for %s: %s", img_path, e)
    return row

def classification_scores_to_probabilities(scores: np.ndarray) -> np.ndarray:
    """
    Map raw ONNX classifier head output to per-class probabilities for Excel/UI.

    Many exports return **logits** (any real scale); if values clearly exceed a
    probability simplex, apply a numerically stable softmax. Already-normalized
    vectors in ``[0, 1]`` are left as-is (within tolerance).
    """
    v = np.asarray(scores, dtype=np.float32).reshape(-1)
    if v.size == 0:
        return v
    vmax = float(np.max(v))
    vmin = float(np.min(v))
    if vmax > 1.001 or vmin < -1e-3:
        m = vmax
        exp = np.exp(np.clip(v - m, -50.0, 50.0)).astype(np.float32, copy=False)
        s = float(np.sum(exp))
        if s <= 0.0:
            return np.full(v.shape, 1.0 / float(v.size), dtype=np.float32)
        return (exp / s).astype(np.float32, copy=False)
    return v.astype(np.float32, copy=False)

def imagenet_hq_classification_row(probs: np.ndarray, cats: list[str]) -> Dict[str, Any]:
    """Kalite ONNX (ConvNeXt/EfficientNet vb.) — ImageNet-1000 uyumlu etiket sütunları."""
    top_i = int(np.argmax(probs))
    row: Dict[str, Any] = {}
    row["ImageNetHQ_Category"] = cats[min(top_i, len(cats) - 1)]
    row["ImageNetHQ_Confidence"] = round(float(probs[top_i]), 4)
    top3 = np.argsort(probs)[-3:][::-1]
    row["ImageNetHQ_Top3"] = ", ".join(
        f"{cats[min(i, len(cats) - 1)]}: {probs[i]:.2%}" for i in top3 if i < len(cats)
    )
    return row

def mobilenet_classification_row(probs: np.ndarray, cats: list[str]) -> Dict[str, Any]:
    top_i = int(np.argmax(probs))
    row: Dict[str, Any] = {}
    row["MobileNet_Category"] = cats[min(top_i, len(cats) - 1)]
    row["MobileNet_Confidence"] = round(float(probs[top_i]), 4)
    top3 = np.argsort(probs)[-3:][::-1]
    row["MobileNet_Top3"] = ", ".join(
        f"{cats[min(i, len(cats) - 1)]}: {probs[i]:.2%}" for i in top3
        if i < len(cats))
    return row

def mobilevit_classification_row(probs: np.ndarray, cats: list[str]) -> Dict[str, Any]:
    top_i = int(np.argmax(probs))
    row: Dict[str, Any] = {}
    row["MobileViT_Class"] = (
        cats[min(top_i, len(cats) - 1)] if cats else f"Class_{top_i}")
    row["MobileViT_Confidence"] = round(float(probs[top_i]), 4)
    return row

def yolo_detections_row(preds: np.ndarray, H: int, W: int, sz: int = 640) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    detections = []
    for i in range(preds.shape[-1]):
        pred = preds[:, i]
        if len(pred) < 5:
            continue
        conf = float(pred[4])
        if conf <= 0.5:
            continue
        x_c, y_c, bw, bh = pred[0], pred[1], pred[2], pred[3]
        if len(pred) > 5:
            cls_sc = pred[5:]
            class_id = int(np.argmax(cls_sc))
            conf *= float(cls_sc[class_id])
        else:
            class_id = 0
        detections.append({
            "bbox": [
                int((x_c - bw / 2) / sz * W),
                int((y_c - bh / 2) / sz * H),
                int((x_c + bw / 2) / sz * W),
                int((y_c + bh / 2) / sz * H),
            ],
            "confidence": round(conf, 4),
            "class_id": class_id,
        })
    row["Object_Detection_Count"] = len(detections)
    row["Object_Detections"] = detections[:10]
    return row

def segmentation_stats_row(seg_out: np.ndarray) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    arr = np.asarray(seg_out)
    if arr.ndim == 4:
        # Typical ONNX: ``[N, C, H, W]`` with ``N == 1``
        arr = arr[0]
    if arr.ndim == 3:
        seg_cls = np.argmax(arr, axis=0)
    else:
        seg_cls = arr
    unique, counts = np.unique(seg_cls, return_counts=True)
    total_px = seg_cls.size
    row["Segmentation_Classes"] = len(unique)
    row["Segmentation_Class_Percentages"] = {
        f"Class_{c}": round(100.0 * n / total_px, 2)
        for c, n in zip(unique, counts)}
    return row

def rtdetr_detections_row(
    detections: list[dict[str, Any]],
    *,
    image_w: int | None = None,
    image_h: int | None = None,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    row["Object_Detection_Count"] = len(detections)
    row["Object_Detections"] = detections[:10]
    names: list[str] = []
    seen: set[str] = set()
    for d in detections[:10]:
        n = d.get("class_name")
        if n is None:
            continue
        s = str(n)
        if s and s not in seen:
            seen.add(s)
            names.append(s)
    row["Object_Detections_Class_Summary"] = ", ".join(names)

    if image_w is not None and image_h is not None and image_w > 0 and image_h > 0:
        from domain.use_cases.spatial_layout import (
            enrich_detections_with_spatial_metrics,
            summarize_spatial_detections,
        )

        enriched = enrich_detections_with_spatial_metrics(detections, image_w, image_h)
        spatial = summarize_spatial_detections(
            enriched, prefix="Object", image_w=image_w, image_h=image_h
        )
        for k in (
            "Object_Total_Coverage_Pct",
            "Object_Largest_Label",
            "Object_Largest_Area_Pct",
            "Object_Largest_Region",
            "Object_Mean_Eccentricity_Pct",
        ):
            row[k] = spatial[k]
    return row

def classifier_square_size_from_onnx_session(
    onnx_session: Any, default: int = 224
) -> int:
    """
    Spatial side length for square resize when the ONNX model exposes a fixed
    NCHW ``[N, 3, H, W]`` or NHWC ``[N, H, W, 3]`` input shape. Dynamic axes
    fall back to ``default``.
    """
    try:
        shape = onnx_session.get_inputs()[0].shape
    except Exception:
        return default
    if not isinstance(shape, (tuple, list)) or len(shape) != 4:
        return default

    def _pos_int(x: Any) -> int | None:
        if isinstance(x, int) and x > 0:
            return x
        return None

    if shape[1] == 3:
        h = _pos_int(shape[2])
        w = _pos_int(shape[3])
        if h is not None and w is not None and h == w:
            return h
    if shape[3] == 3:
        h = _pos_int(shape[1])
        w = _pos_int(shape[2])
        if h is not None and w is not None and h == w:
            return h
    return default

def onnx_image_layout_from_session(
    onnx_session: Any, *, input_index: int = 0
) -> str:
    """
    ``"nchw"`` when channel axis is 1, ``"nhwc"`` when channel axis is 3.
    Defaults to ``"nchw"`` if ambiguous.
    """
    try:
        shape = onnx_session.get_inputs()[input_index].shape
    except Exception:
        return "nchw"
    if not isinstance(shape, (tuple, list)) or len(shape) != 4:
        return "nchw"
    if shape[1] == 3:
        return "nchw"
    if shape[3] == 3:
        return "nhwc"
    return "nchw"

def preprocess_imagenet_nchw_bgr(bgr: np.ndarray, size: int = 224) -> np.ndarray:
    """BGR in → NCHW float32 ImageNet-normalized tensor (matches AnalysisWorker)."""
    img_r = cv2.resize(bgr, (size, size))
    img_rgb = cv2.cvtColor(img_r, cv2.COLOR_BGR2RGB)
    img_n = img_rgb.astype(np.float32) / np.float32(255.0)
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    img_n = (img_n - mean) / std
    chw = np.transpose(img_n, (2, 0, 1)).astype(np.float32, copy=False)
    return np.expand_dims(chw, 0)

def preprocess_yolo_nchw_bgr(bgr: np.ndarray, sz: int = 640) -> np.ndarray:
    img_r = cv2.resize(bgr, (sz, sz))
    rgb = cv2.cvtColor(img_r, cv2.COLOR_BGR2RGB).astype(np.float32) / np.float32(255.0)
    chw = np.transpose(rgb, (2, 0, 1)).astype(np.float32, copy=False)
    return np.expand_dims(chw, 0)

def preprocess_seg_input_bgr(
    bgr: np.ndarray, sz: int, layout: str = "nchw"
) -> np.ndarray:
    """ImageNet-normalized RGB tensor for semantic segmentation ONNX (NCHW or NHWC)."""
    img_r = cv2.resize(bgr, (sz, sz))
    img_n = cv2.cvtColor(img_r, cv2.COLOR_BGR2RGB).astype(np.float32) / np.float32(255.0)
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    img_n = ((img_n - mean) / std).astype(np.float32, copy=False)
    if layout == "nhwc":
        return np.expand_dims(img_n, 0)
    chw = np.transpose(img_n, (2, 0, 1)).astype(np.float32, copy=False)
    return np.expand_dims(chw, 0)

def preprocess_seg_nchw_bgr(bgr: np.ndarray, sz: int = 512) -> np.ndarray:
    return preprocess_seg_input_bgr(bgr, sz, layout="nchw")

def compute_numpy_metrics(
    metrics: Set[str],
    img_path: Path,
    bgr: np.ndarray,
    face_cascade: Optional[Any] = None,
    saliency_map: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """
    All OpenCV/NumPy metrics that do not require ONNX (face cascade optional).
    """
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb_uint8 = (rgb * 255).astype(np.uint8)
    gray = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    H, W = bgr.shape[:2]
    row: Dict[str, Any] = {}

    if "mean_luminance" in metrics:
        lab = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2LAB).astype(np.float32)
        l_star = lab[:, :, 0] * (100.0 / 255.0)
        row["Mean_Luminance"] = round(float(np.mean(l_star)), 4)

    if "rms_contrast" in metrics:
        row["RMS_Contrast"] = round(float(np.std(gray)), 4)

    if "color_means" in metrics:
        row["Mean_R"] = round(float(np.mean(rgb[:, :, 0])), 4)
        row["Mean_G"] = round(float(np.mean(rgb[:, :, 1])), 4)
        row["Mean_B"] = round(float(np.mean(rgb[:, :, 2])), 4)

    if "entropy" in metrics:
        row["Visual_Complexity_Entropy"] = round(
            float(shannon_entropy(rgb_uint8)), 4)

    if "sf_slope" in metrics:
        row["Spatial_Frequency_Slope"] = round(compute_sf_slope(gray), 6)

    if "hue_sat" in metrics:
        hsv = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2HSV).astype(np.float64)
        chroma_mask = (hsv[:, :, 1] >= 20.0) & (hsv[:, :, 2] >= 20.0)
        hue_vals = hsv[:, :, 0][chroma_mask] if np.any(chroma_mask) else hsv[:, :, 0].ravel()
        # Circular statistics (Mardia & Jupp) on OpenCV Hue domain [0, 180)
        theta = hue_vals * (2.0 * np.pi / 180.0)
        sin_m = float(np.mean(np.sin(theta)))
        cos_m = float(np.mean(np.cos(theta)))
        r_len = float(np.hypot(sin_m, cos_m))
        mean_angle = float(np.arctan2(sin_m, cos_m) % (2.0 * np.pi))
        mean_h = mean_angle * (180.0 / (2.0 * np.pi))
        std_h = float(np.sqrt(max(0.0, -2.0 * np.log(max(r_len, 1e-12))))) * (
            180.0 / (2.0 * np.pi)
        )
        row["Hue_Mean"] = round(mean_h, 4)
        row["Hue_Std"] = round(std_h, 4)
        row["Saturation_Mean"] = round(float(np.mean(hsv[:, :, 1])) / 255.0, 4)

    if "color_variance" in metrics:
        row["Color_Variance"] = round(
            float(np.var(rgb[:, :, 0]) +
                  np.var(rgb[:, :, 1]) +
                  np.var(rgb[:, :, 2])), 6)

    if "edge_density" in metrics:
        gray_u8 = (gray * 255).astype(np.uint8)
        edges = cv2.Canny(gray_u8, 100, 200)
        row["Edge_Density"] = round(float(np.mean(edges > 0)), 4)

    if "symmetry" in metrics:
        # Normalize to [0, 1] for consistent correlation scaling
        gray_min, gray_max = gray.min(), gray.max()
        gray_norm = (gray - gray_min) / (gray_max - gray_min + 1e-9)

        # Horizontal symmetry using Pearson correlation (contrast-invariant)
        flipped_h = cv2.flip(gray_norm, 1)
        g_flat = gray_norm.flatten()
        f_flat_h = flipped_h.flatten()

        # Pearson correlation coefficient
        g_mean, f_mean_h = g_flat.mean(), f_flat_h.mean()
        g_std, f_std_h = g_flat.std(), f_flat_h.std()

        if g_std < 1e-9 or f_std_h < 1e-9:
            symmetry_h = 1.0 if np.allclose(g_flat, f_flat_h) else 0.0
        else:
            covariance_h = np.mean((g_flat - g_mean) * (f_flat_h - f_mean_h))
            symmetry_h = covariance_h / (g_std * f_std_h)
            # Map from [-1, 1] to [0, 1] range
            symmetry_h = (symmetry_h + 1.0) / 2.0

        # Vertical symmetry using Pearson correlation
        flipped_v = cv2.flip(gray_norm, 0)
        f_flat_v = flipped_v.flatten()
        f_mean_v, f_std_v = f_flat_v.mean(), f_flat_v.std()

        if g_std < 1e-9 or f_std_v < 1e-9:
            symmetry_v = 1.0 if np.allclose(g_flat, f_flat_v) else 0.0
        else:
            covariance_v = np.mean((g_flat - g_mean) * (f_flat_v - f_mean_v))
            symmetry_v = covariance_v / (g_std * f_std_v)
            symmetry_v = (symmetry_v + 1.0) / 2.0

        row["Symmetry_Horizontal_Corr"] = round(float(symmetry_h), 4)
        row["Symmetry_Vertical_Corr"] = round(float(symmetry_v), 4)
        row["Symmetry_Balanced"] = round((symmetry_h + symmetry_v) / 2.0, 4)

        # Legacy metrics preserved for backward compatibility
        row["Symmetry_Horizontal"] = round(1.0 - float(np.mean(np.abs(gray - flipped_h))), 4)
        row["Symmetry_Vertical"] = round(1.0 - float(np.mean(np.abs(gray - flipped_v))), 4)

    if "face_count" in metrics and face_cascade is not None:
        if hasattr(face_cascade, "empty") and face_cascade.empty():
            pass
        else:
            gray_u8 = (gray * 255).astype(np.uint8)
            faces = face_cascade.detectMultiScale(
                gray_u8, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
            row["Face_Count"] = len(faces) if len(faces) > 0 else 0

    if "aspect_ratio" in metrics:
        row["Aspect_Ratio"] = round(W / H if H > 0 else 0.0, 4)

    if "saliency" in metrics and saliency_map is not None:
        row.update(saliency_row_from_map(saliency_map, H, W))

    if "exif" in metrics:
        row.update(exif_row_from_path(img_path))

    if "quality_score" in metrics:
        gray_u8 = (gray * 255).astype(np.uint8)
        lap = cv2.Laplacian(gray_u8, cv2.CV_64F)
        row["Sharpness_Score"] = round(float(lap.var()), 2)
        sobel_x = cv2.Sobel(gray_u8, cv2.CV_64F, 1, 0, ksize=3)
        sobel_y = cv2.Sobel(gray_u8, cv2.CV_64F, 0, 1, ksize=3)
        row["Blur_Tenengrad"] = round(
            float(np.mean(sobel_x ** 2 + sobel_y ** 2)), 2)
        row["Quality_Noise_Estimate"] = round(float(np.std(lap)), 4)

    if "laplacian_var" in metrics:
        # Legacy absolute Laplacian variance (preserved for backward compatibility)
        gray_u8 = (gray * 255).astype(np.uint8)
        lap_var = float(cv2.Laplacian(gray_u8, cv2.CV_64F).var())
        row["Laplacian_Variance"] = round(lap_var, 4)

        # Normalized resolution-independent blur metric (Watson & Ahumada, 2011)
        blur_metrics = _compute_blur_metric_normalized(gray_u8, image_ppd=30.0)
        row["Blur_Score_Normalized"] = blur_metrics["Blur_Score_Normalized"]
        row["Blur_Quality_Category"] = blur_metrics["Blur_Quality_Category"]
        row["Blur_JND_Estimate"] = blur_metrics["Blur_JND_Estimate"]

        # Backward-compatible blur status (mapped from normalized metric)
        category = blur_metrics["Blur_Quality_Category"]
        status_map = {
            "severely_blurred": "Bulanık",
            "slightly_blurred": "Hafif_Bulanık",
            "acceptable": "Normal",
            "sharp": "Keskin",
        }
        row["Blur_Status"] = status_map.get(category, "Normal")

    if "brightness_uniformity" in metrics:
        gray_u8 = (gray * 255).astype(np.uint8)
        h, w = gray_u8.shape
        center = gray_u8[h // 4:3 * h // 4, w // 4:3 * w // 4]
        corners = [gray_u8[0:h // 4, 0:w // 4], gray_u8[0:h // 4, 3 * w // 4:w],
                   gray_u8[3 * h // 4:h, 0:w // 4], gray_u8[3 * h // 4:h, 3 * w // 4:w]]
        center_mean = float(np.mean(center))
        avg_corner = float(np.mean([np.mean(c) for c in corners]))
        uniformity = avg_corner / (center_mean + 1e-6)
        row["Brightness_Uniformity_Ratio"] = round(uniformity, 4)
        row["Vignetting_Score"] = round(1.0 - uniformity, 4)

    if "noise_estimate" in metrics:
        gray_u8 = (gray * 255).astype(np.uint8)
        lap_abs = np.abs(cv2.Laplacian(gray_u8, cv2.CV_64F))
        flat_thr = np.percentile(lap_abs, 20)
        flat_mask = lap_abs < flat_thr
        if np.sum(flat_mask) > 100:
            noise_std = float(np.std(gray_u8[flat_mask]))
            signal_mean = float(np.mean(gray_u8))
            snr = signal_mean / (noise_std + 1e-6)
            row["Estimated_Noise_Std"] = round(noise_std, 4)
            row["Estimated_SNR_dB"] = round(20 * np.log10(snr), 2)
        else:
            row["Estimated_Noise_Std"] = 0.0
            row["Estimated_SNR_dB"] = 0.0

    if "dominant_colors" in metrics:
        try:
            lab_img = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2LAB)
            lab_pixels = lab_img.reshape(-1, 3).astype(np.float32)
            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER,
                        100, 0.2)
            _, labels, centers = cv2.kmeans(
                lab_pixels, 5, None, criteria, 10,
                cv2.KMEANS_RANDOM_CENTERS)
            centers_lab = centers.astype(np.uint8).reshape(1, 5, 3)
            centers_rgb = cv2.cvtColor(centers_lab, cv2.COLOR_LAB2RGB)[0]
            for i, (r, g, b) in enumerate(centers_rgb):
                row[f"Dominant_Color_{i + 1}"] = f"#{r:02X}{g:02X}{b:02X}"
            _, counts = np.unique(labels, return_counts=True)
            pct = counts / len(labels) * 100
            row["Color_Palette_Entropy"] = round(
                float(-np.sum(pct / 100 * np.log2(pct / 100 + 1e-9))), 3)
        except Exception as e:
            _logger.warning("Color palette metric failed: %s", e)

    if "color_harmony" in metrics:
        try:
            hsv = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2HSV)
            hue_all = hsv[:, :, 0].astype(np.float32)
            chroma_mask = (hsv[:, :, 1] >= 20) & (hsv[:, :, 2] >= 20)
            hue_vals = hue_all[chroma_mask] if np.any(chroma_mask) else hue_all.ravel()
            main_hue = float(stats.mode(hue_vals, keepdims=True)[0][0])
            comp_hue = (main_hue + 90.0) % 180.0

            def _circ_hue_dist(a: np.ndarray, b: float) -> np.ndarray:
                d = np.abs(a - b)
                return np.minimum(d, 180.0 - d)

            row["Harmony_Complementary_Score"] = round(
                float(np.mean(_circ_hue_dist(hue_vals, comp_hue) < 15.0)), 4
            )
            row["Harmony_Analogous_Score"] = round(
                float(np.mean(_circ_hue_dist(hue_vals, main_hue) < 15.0)), 4
            )
            row["Dominant_Hue_Angle"] = round(main_hue * 2.0, 1)
        except Exception as e:
            _logger.warning("Color harmony metric failed: %s", e)

    if "chroma_dist" in metrics:
        try:
            hsv = cv2.cvtColor(rgb_uint8, cv2.COLOR_RGB2HSV).astype(np.float32)
            chroma = (hsv[:, :, 1] / 255.0) * (hsv[:, :, 2] / 255.0)
            row["Chroma_Mean"] = round(float(np.mean(chroma)), 4)
            row["Chroma_Std"] = round(float(np.std(chroma)), 4)
            row["Chroma_Skewness"] = round(float(stats.skew(chroma.flatten())), 4)
            hue_hist = cv2.calcHist([hsv], [0], None, [8], [0, 180]).astype(np.float64)
            probs = hue_hist / (float(hue_hist.sum()) + 1e-12)
            probs = probs[probs > 0.0]
            row["Hue_Distribution_Entropy"] = round(
                float(-np.sum(probs * np.log2(probs))), 4
            )
        except Exception as e:
            _logger.warning("Chroma distribution metric failed: %s", e)

    if "psnr" in metrics:
        try:
            gray_u8 = (gray * 255).astype(np.uint8)
            blurred = cv2.GaussianBlur(gray_u8, (5, 5), 1.0)
            mse = float(np.mean(
                (gray_u8.astype(np.float32) - blurred.astype(np.float32)) ** 2))
            row["PSNR_vs_Blur"] = (round(20 * np.log10(255.0 / np.sqrt(mse)), 2)
                                    if mse > 0 else 100.0)
        except Exception as e:
            _logger.warning("PSNR metric failed: %s", e)

    if "fft_spectrum" in metrics:
        try:
            gray_zm = gray.astype(np.float64) - float(np.mean(gray))
            f_shift = np.fft.fftshift(np.fft.fft2(gray_zm))
            magnitude = np.abs(f_shift)
            cy, cx = H // 2, W // 2
            y_idx, x_idx = np.indices((H, W))
            r_cut = max(1.0, 0.1 * float(min(H, W)))
            low_mask = ((x_idx - cx) ** 2 + (y_idx - cy) ** 2) <= (r_cut ** 2)
            low_sum = float(magnitude[low_mask].sum())
            total_sum = float(magnitude.sum())
            high_sum = max(0.0, total_sum - low_sum)
            low_count = max(int(low_mask.sum()), 1)
            high_count = max(int(magnitude.size - low_mask.sum()), 1)
            row["FFT_Low_Freq_Energy"] = round(low_sum / low_count, 4)
            row["FFT_High_Freq_Energy"] = round(high_sum / high_count, 4)
            row["FFT_Low_Freq_Ratio"] = round(low_sum / (total_sum + 1e-12), 4)
        except Exception as e:
            _logger.warning("FFT spectrum metric failed: %s", e)

    if "texture_analysis" in metrics:
        try:
            gray_u8 = (gray * 255).astype(np.uint8)
            gray_f = gray_u8.astype(np.float32)
            mean_f = cv2.boxFilter(gray_f, cv2.CV_32F, (3, 3))
            mean_sq = cv2.boxFilter(gray_f ** 2, cv2.CV_32F, (3, 3))
            local_var = np.maximum(mean_sq - mean_f ** 2, 0.0)
            row["Texture_Local_Variance_Mean"] = round(float(np.mean(local_var)), 4)
            row["Texture_Local_Variance_Std"] = round(float(np.std(local_var)), 4)

            h_g, w_g = gray_u8.shape
            lbp = np.zeros((h_g - 2, w_g - 2), dtype=np.uint8)
            center = gray_u8[1:h_g - 1, 1:w_g - 1]
            for bit, (dy, dx) in enumerate(
                    [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]):
                neighbor = gray_u8[1 + dy:h_g - 1 + dy, 1 + dx:w_g - 1 + dx]
                lbp += (neighbor >= center).astype(np.uint8) << bit
            hist = np.bincount(lbp.flatten(), minlength=256).astype(np.float64)
            hist /= hist.sum() + 1e-9
            row["LBP_Entropy"] = round(float(-np.sum(hist * np.log2(hist + 1e-9))), 4)
            row["LBP_Uniformity"] = round(float(np.sum(hist ** 2)), 4)
        except Exception as e:
            _logger.warning("Texture analysis metric failed: %s", e)

    if "gradient_magnitude" in metrics:
        try:
            gray_u8 = (gray * 255).astype(np.uint8)
            sobel_x = cv2.Sobel(gray_u8, cv2.CV_64F, 1, 0, ksize=3)
            sobel_y = cv2.Sobel(gray_u8, cv2.CV_64F, 0, 1, ksize=3)
            magnitude = np.sqrt(sobel_x ** 2 + sobel_y ** 2)
            row["Gradient_Mean"] = round(float(np.mean(magnitude)), 2)
            row["Gradient_Max"] = round(float(np.max(magnitude)), 2)
            row["Gradient_Std"] = round(float(np.std(magnitude)), 2)
            direction = np.arctan2(sobel_y, sobel_x) * 180.0 / np.pi
            dir_bins = ((direction + 180) / 45).astype(np.int32) % 4
            row["Gradient_Direction_Dominant"] = int(
                np.argmax(np.bincount(dir_bins.flatten(), minlength=4)))
        except Exception as e:
            _logger.warning("Gradient magnitude metric failed: %s", e)

    return row

def saliency_map_from_opencv_or_numpy(
    bgr: np.ndarray,
    fine_grained_model: Optional[Any] = None,
) -> np.ndarray:
    """
    OpenCV StaticSaliencyFineGrained when available and ``computeSaliency`` succeeds;
    otherwise Itti–Koch numpy (same as legacy AnalysisWorker).
    """
    if fine_grained_model is not None:
        ok, smap = fine_grained_model.computeSaliency(bgr)
        if ok:
            return smap.astype(np.float32)
    return itti_koch_saliency_numpy(bgr)

def merge_onnx_branch_columns_into_row(
    row: Dict[str, Any],
    metrics: Set[str],
    bgr: np.ndarray,
    *,
    image_h: int,
    image_w: int,
    onnx_session: Optional[Any] = None,
    naps_categories: Optional[list[str]] = None,
    onnx_session_hq: Optional[Any] = None,
    naps_categories_hq: Optional[list[str]] = None,
    yolo_session: Optional[Any] = None,
    yolo_input_name: Optional[str] = None,
    seg_session: Optional[Any] = None,
    seg_input_name: Optional[str] = None,
    detection_mode: str = "quality",
    rtdetr_detector: Optional[Any] = None,
    detection_threshold: float = 0.35,
) -> None:
    """
    Classification (MobileNet / MobileViT), YOLO, and segmentation ONNX branches.

    Mutates ``row`` in place; mirrors ``AnalysisWorker._analyze`` ONNX blocks.
    """
    H, W = image_h, image_w

    if "classification_mobilenet" in metrics and onnx_session is not None:
        try:
            side = classifier_square_size_from_onnx_session(onnx_session)
            inp = preprocess_imagenet_nchw_bgr(bgr, size=side)
            iname = onnx_session.get_inputs()[0].name
            raw = onnx_session.run(None, {iname: inp})[0][0]
            probs = classification_scores_to_probabilities(raw)
            cats = naps_categories or [
                "doğa", "şehir", "iç mekan", "insanlar", "hayvanlar",
                "yiyecek", "sanat", "araç", "diğer",
            ]
            row.update(mobilenet_classification_row(probs, cats))
        except Exception as e:
            row["MobileNet_Category"] = "hata"
            row["MobileNet_Error"] = str(e)

    if "classification_mobilevit" in metrics:
        if onnx_session is not None:
            try:
                side = classifier_square_size_from_onnx_session(onnx_session)
                inp = preprocess_imagenet_nchw_bgr(bgr, size=side)
                iname = onnx_session.get_inputs()[0].name
                raw = onnx_session.run(None, {iname: inp})[0][0]
                probs = classification_scores_to_probabilities(raw)
                cats = naps_categories or []
                row.update(mobilevit_classification_row(probs, cats))
            except Exception as e:
                row["MobileViT_Error"] = str(e)
        else:
            row["MobileViT_Error"] = "ONNX model not loaded"

    if "classification_imagenet_hq" in metrics:
        if onnx_session_hq is not None:
            try:
                side = classifier_square_size_from_onnx_session(onnx_session_hq)
                inp = preprocess_imagenet_nchw_bgr(bgr, size=side)
                iname = onnx_session_hq.get_inputs()[0].name
                raw = onnx_session_hq.run(None, {iname: inp})[0][0]
                probs = classification_scores_to_probabilities(raw)
                cats = naps_categories_hq or []
                row.update(imagenet_hq_classification_row(probs, cats))
            except Exception as e:
                row["ImageNetHQ_Error"] = str(e)
        else:
            row["ImageNetHQ_Error"] = "ONNX model not loaded"

    if "object_detection" in metrics:
        if detection_mode == "off":
            row["Object_Detection"] = "RT-DETR disabled"
            row["Object_Detection_Count"] = 0
            row["Object_Detections"] = []
            row["Object_Detections_Class_Summary"] = ""
        elif detection_mode == "quality" and rtdetr_detector is not None:
            try:
                thr = float(detection_threshold)
                thr = max(0.01, min(0.99, thr))
                detections = rtdetr_detector.detect(
                    bgr, image_h=H, image_w=W, threshold=thr
                )
                row.update(rtdetr_detections_row(detections))
            except Exception as e:
                row["Object_Detection_Error"] = str(e)
        else:
            row["Object_Detection"] = "Model not loaded"

    if "semantic_segmentation" in metrics:
        if seg_session is not None and seg_input_name is not None:
            try:
                side = classifier_square_size_from_onnx_session(
                    seg_session, default=512)
                layout = onnx_image_layout_from_session(seg_session)
                inp = preprocess_seg_input_bgr(bgr, side, layout=layout)
                out = seg_session.run(None, {seg_input_name: inp})[0][0]
                row.update(segmentation_stats_row(out))
            except Exception as e:
                row["Segmentation_Error"] = str(e)
        else:
            row["Semantic_Segmentation"] = (
                "Model not loaded — place segmentation.onnx in models folder"
            )
