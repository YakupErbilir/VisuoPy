"""
Spatial Frequency Physical Processing (PPD/CPD-based).

Implements scientifically rigorous spatial frequency filtering for
neuro-vision stimulus preparation:

  - Physical-to-digital conversion (PPD → CPI)
  - Butterworth Low-Pass filter  (Option B / LSF)
  - Butterworth High-Pass filter (Option C / HSF)
  - Butterworth Band-Pass filter (Option D / BPF)
  - Control/Baseline: no filter, just normalize luminance & RMS contrast
  - Strict float64 normalization pipeline:
      new_px = (old_px - img_mean) * (target_rms / img_rms) + target_mean
  - Final [0,255] clip + uint8 cast
  - Lossless output enforced upstream (PNG)

Mathematical conventions
------------------------
All intermediate computations run in **float64** to handle negative FFT
residuals safely and prevent integer overflow.

Luminance extraction uses the standard BT.601 formula:
    Y = 0.299*R + 0.587*G + 0.114*B

PPD (Pixels Per Degree):
    ppd = (screen_width_px / screen_width_cm) * (pi / 180) * viewing_distance_cm
        ≈ 2 * viewing_distance_cm * tan(0.5°) * (screen_width_px / screen_width_cm)

CPI (Cycles Per Image) from CPD (Cycles Per Degree):
    cpi = cpd * (image_width_px / ppd)
        = cpd * image_width_px / ppd

Butterworth filter of order n at normalised cut-off frequency f_c (in CPI):
    H(u,v) = 1 / (1 + (D(u,v) / f_c)^(2n))     [Low-Pass]
    H(u,v) = 1 - H_LP(u,v)                       [High-Pass]
    H(u,v) = H_LP_high(u,v) - H_LP_low(u,v)     [Band-Pass]
where D(u,v) is the Euclidean distance from the DC component in the DFT.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

# ---------------------------------------------------------------------------
# Constants & defaults
# ---------------------------------------------------------------------------

DEFAULT_BUTTERWORTH_ORDER: int = 4
"""4th-order Butterworth: steep roll-off with minimal ringing."""

_BT601_WEIGHTS = np.array([0.114, 0.587, 0.299], dtype=np.float64)  # B G R (OpenCV order)

# ---------------------------------------------------------------------------
# Public dataclass-like namedtuple
# ---------------------------------------------------------------------------

class SFPhysicalParams:
    """
    Container for all physical-setup and filter parameters.

    Attributes
    ----------
    screen_width_px : int
        Horizontal screen resolution in pixels.
    screen_width_cm : float
        Physical screen width in centimetres.
    viewing_distance_cm : float
        Observer-to-screen distance in centimetres.
    sf_mode : str
        One of "control", "lowpass", "highpass", "bandpass".
    cutoff_cpd : float
        Primary cut-off frequency in Cycles Per Degree.
        For bandpass: the LOW-CUT (minimum pass frequency).
    cutoff_high_cpd : float
        HIGH-CUT frequency for bandpass only (ignored for other modes).
    butterworth_order : int
        Filter order (steepness). Default 4.
    target_mean : float | None
        Target mean luminance [0–255]. None → use batch mean.
    target_rms : float | None
        Target RMS contrast [0–255]. None → use batch RMS.
    """

    __slots__ = (
        "screen_width_px",
        "screen_width_cm",
        "viewing_distance_cm",
        "sf_mode",
        "cutoff_cpd",
        "cutoff_high_cpd",
        "butterworth_order",
        "target_mean",
        "target_rms",
    )

    def __init__(
        self,
        *,
        screen_width_px: int = 1920,
        screen_width_cm: float = 52.7,
        viewing_distance_cm: float = 57.0,
        sf_mode: str = "control",
        cutoff_cpd: float = 6.0,
        cutoff_high_cpd: float = 18.0,
        butterworth_order: int = DEFAULT_BUTTERWORTH_ORDER,
        target_mean: float | None = None,
        target_rms: float | None = None,
    ) -> None:
        self.screen_width_px = int(screen_width_px)
        self.screen_width_cm = float(screen_width_cm)
        self.viewing_distance_cm = float(viewing_distance_cm)
        self.sf_mode = str(sf_mode).lower().strip()
        self.cutoff_cpd = float(cutoff_cpd)
        self.cutoff_high_cpd = float(cutoff_high_cpd)
        self.butterworth_order = int(butterworth_order)
        self.target_mean = None if target_mean is None else float(target_mean)
        self.target_rms = None if target_rms is None else float(target_rms)

    @classmethod
    def from_params_dict(cls, p: dict) -> "SFPhysicalParams":
        """Construct from a flat params dict (as produced by editor panel _get_params)."""
        return cls(
            screen_width_px=int(p.get("sf_screen_w_px", 1920) or 1920),
            screen_width_cm=float(p.get("sf_screen_w_cm", 52.7) or 52.7),
            viewing_distance_cm=float(p.get("sf_view_dist_cm", 57.0) or 57.0),
            sf_mode=str(p.get("sf_filter_mode", "control") or "control"),
            cutoff_cpd=float(p.get("sf_cutoff_cpd", 6.0) or 6.0),
            cutoff_high_cpd=float(p.get("sf_cutoff_high_cpd", 18.0) or 18.0),
            butterworth_order=int(p.get("sf_order", DEFAULT_BUTTERWORTH_ORDER) or DEFAULT_BUTTERWORTH_ORDER),
            target_mean=p.get("sf_target_mean"),
            target_rms=p.get("sf_target_rms"),
        )

# ---------------------------------------------------------------------------
# PPD / CPI conversion
# ---------------------------------------------------------------------------

from domain.use_cases.vision_math import pixels_per_degree


def compute_ppd(screen_width_px: int, screen_width_cm: float, viewing_distance_cm: float) -> float:
    """
    Compute exact Pixels Per Degree (PPD) using ``vision_math.pixels_per_degree``.

    Returns at least 1.0 to avoid division by zero or invalid configurations.
    """
    if screen_width_px <= 0 or screen_width_cm <= 0 or viewing_distance_cm <= 0:
        return 1.0
    ppd = pixels_per_degree(screen_width_px, screen_width_cm, viewing_distance_cm)
    return max(1.0, ppd)

def cpd_to_cpi(cpd: float, image_width_px: int, ppd: float) -> float:
    """
    Convert Cycles Per Degree to Cycles Per Image.

        CPI = CPD * (image_width_px / PPD)

    Returns at least 0.5.
    """
    if ppd <= 0:
        return 0.5
    return max(0.5, cpd * image_width_px / ppd)

# ---------------------------------------------------------------------------
# Distance matrix (centre-normalised, in cycles per image)
# ---------------------------------------------------------------------------

def _distance_matrix_cpd(rows: int, cols: int, ppd: float) -> np.ndarray:
    """Isotropic radial spatial frequency grid in Cycles Per Degree (CPD)."""
    u_cpd = np.fft.fftfreq(cols) * ppd
    v_cpd = np.fft.fftfreq(rows) * ppd
    U, V = np.meshgrid(u_cpd, v_cpd)
    return np.sqrt(U ** 2 + V ** 2)


def _distance_matrix_cpi(rows: int, cols: int) -> np.ndarray:
    """
    Euclidean distance from DC (centre after fftshift) for every frequency bin.

    The returned matrix is in units of Cycles Per Image, with the maximum
    possible frequency equal to min(rows, cols) / 2.
    """
    u = np.fft.fftfreq(cols) * cols  # [-cols/2 .. cols/2) in cycles/image
    v = np.fft.fftfreq(rows) * rows
    U, V = np.meshgrid(u, v)
    D = np.sqrt(U ** 2 + V ** 2)
    return D  # shape (rows, cols), dtype float64

# ---------------------------------------------------------------------------
# Butterworth filter masks
# ---------------------------------------------------------------------------

def _butterworth_lp_mask(D: np.ndarray, cutoff_cpi: float, order: int) -> np.ndarray:
    """
    Low-pass Butterworth mask H(u,v).

        H = 1 / (1 + (D / cutoff_cpi)^(2*order))
    """
    if cutoff_cpi <= 0:
        return np.zeros_like(D, dtype=np.float64)
    ratio = D / cutoff_cpi
    return 1.0 / (1.0 + ratio ** (2 * order))

def _butterworth_hp_mask(D: np.ndarray, cutoff_cpi: float, order: int) -> np.ndarray:
    """
    High-pass Butterworth mask = 1 - LP mask.
    """
    return 1.0 - _butterworth_lp_mask(D, cutoff_cpi, order)

def _butterworth_bp_mask(
    D: np.ndarray,
    low_cutoff_cpi: float,
    high_cutoff_cpi: float,
    order: int,
) -> np.ndarray:
    """
    Band-pass mask: frequencies between [low_cutoff_cpi, high_cutoff_cpi].

    Computed as:  H_BP = H_LP(high_cut) - H_LP(low_cut)
    i.e. we keep what passes the high-cut LP but NOT what passes the low-cut LP.
    This gives a clean Butterworth band-pass with no artefacts.
    """
    h_high = _butterworth_lp_mask(D, high_cutoff_cpi, order)
    h_low = _butterworth_lp_mask(D, low_cutoff_cpi, order)
    mask = h_high - h_low
    return np.clip(mask, 0.0, 1.0)

# ---------------------------------------------------------------------------
# Luminance (grayscale) extraction
# ---------------------------------------------------------------------------

def _bgr_to_lum_f64(bgr: np.ndarray) -> np.ndarray:
    """
    Convert BGR uint8 to float64 luminance channel [0–255] using BT.601.

        Y = 0.299*R + 0.587*G + 0.114*B
    OpenCV channel order is B, G, R → weights = [0.114, 0.587, 0.299].
    """
    return bgr.astype(np.float64) @ _BT601_WEIGHTS

# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def _normalize_lum(
    lum: np.ndarray,
    target_mean: float,
    target_rms: float,
) -> np.ndarray:
    """
    Normalize a float64 luminance matrix to the target mean and RMS contrast.

        new_px = (old_px - img_mean) * (target_rms / img_rms) + target_mean

    If img_rms == 0 (flat image) the image is set to target_mean uniformly.
    Returns float64 array (NOT clipped here; caller clips to [0,255]).
    """
    img_mean = float(np.mean(lum))
    img_rms = float(np.std(lum))
    if img_rms < 1e-9:
        return np.full_like(lum, target_mean, dtype=np.float64)
    return (lum - img_mean) * (target_rms / img_rms) + target_mean

# ---------------------------------------------------------------------------
# Single-image SF filter (float64 path)
# ---------------------------------------------------------------------------

def apply_sf_filter_gray(
    lum_f64: np.ndarray,
    sp: SFPhysicalParams,
    *,
    target_mean: float,
    target_rms: float,
) -> np.ndarray:
    """
    Apply Butterworth SF filter to a float64 luminance array [0–255].

    Parameters
    ----------
    lum_f64 : np.ndarray  shape (H, W), dtype float64
    sp : SFPhysicalParams
    target_mean : float   batch-level target mean luminance
    target_rms  : float   batch-level target RMS contrast

    Returns
    -------
    np.ndarray  shape (H, W), dtype uint8, values in [0,255]
    """
    rows, cols = lum_f64.shape

    ppd = compute_ppd(sp.screen_width_px, sp.screen_width_cm, sp.viewing_distance_cm)

    mode = sp.sf_mode

    if mode == "control":
        # No filtering: only normalize.
        filtered = lum_f64.copy()
    else:
        cutoff_cpd = max(1e-3, float(sp.cutoff_cpd))
        D_cpd = _distance_matrix_cpd(rows, cols, ppd)
        order = max(1, int(sp.butterworth_order))

        if mode == "lowpass":
            mask = _butterworth_lp_mask(D_cpd, cutoff_cpd, order)
        elif mode == "highpass":
            mask = _butterworth_hp_mask(D_cpd, cutoff_cpd, order)
        elif mode == "bandpass":
            high_cpd = max(1e-3, float(sp.cutoff_high_cpd))
            low_cpd = min(cutoff_cpd, high_cpd)
            high_cpd = max(cutoff_cpd, high_cpd)
            mask = _butterworth_bp_mask(D_cpd, low_cpd, high_cpd, order)
        else:
            mask = np.ones((rows, cols), dtype=np.float64)

        # Apply mask in frequency domain (no fftshift needed: fft2 ↔ mask ↔ ifft2)
        F = np.fft.fft2(lum_f64)
        # Mask is generated with fftfreq (unshifted) → directly multiply
        F_filtered = F * mask
        filtered = np.real(np.fft.ifft2(F_filtered))

    # Strict normalization (float64)
    normalized = _normalize_lum(filtered, target_mean, target_rms)

    # Clip and convert to uint8
    return np.clip(normalized, 0.0, 255.0).astype(np.uint8)

# ---------------------------------------------------------------------------
# BGR wrapper: applies SF to luminance, recombines colour channels
# ---------------------------------------------------------------------------

def apply_sf_physical_bgr(
    bgr: np.ndarray,
    sp: SFPhysicalParams,
    *,
    target_mean: float,
    target_rms: float,
) -> np.ndarray:
    """
    Apply physical SF filtering to a BGR uint8 image.

    Strategy
    --------
    1. Extract luminance (Y, BT.601) from BGR as float64.
    2. Apply Butterworth filter + normalization → Y_new (uint8).
    3. Reconstruct BGR by scaling each channel proportionally:
         new_ch = clip(old_ch * Y_new / max(Y_old, 1), 0, 255)

    This preserves hue and saturation while manipulating luminance SF.
    For fully grayscale stimuli (already converted upstream) the three
    channels are identical so reconstruction is trivial.

    Returns
    -------
    np.ndarray  shape (H, W, 3), dtype uint8
    """
    bgr_f64 = bgr.astype(np.float64)
    lum = _bgr_to_lum_f64(bgr)  # float64, [0–255]

    lum_new_u8 = apply_sf_filter_gray(lum, sp, target_mean=target_mean, target_rms=target_rms)
    lum_new = lum_new_u8.astype(np.float64)

    # Avoid division by zero where original luminance is 0
    lum_safe = np.where(lum < 1.0, 1.0, lum)
    scale = lum_new / lum_safe  # (H, W)

    out = np.clip(bgr_f64 * scale[:, :, np.newaxis], 0.0, 255.0).astype(np.uint8)
    return out

# ---------------------------------------------------------------------------
# Batch statistics collector
# ---------------------------------------------------------------------------

class SFBatchStats:
    """
    Accumulates per-image luminance statistics across a batch.

    Usage
    -----
    stats = SFBatchStats()
    for bgr in images:
        stats.add(bgr)
    target_mean, target_rms = stats.finalize()
    """

    def __init__(self) -> None:
        self._mean_sum: float = 0.0
        self._rms_sum: float = 0.0
        self._count: int = 0

    def add(self, bgr: np.ndarray) -> None:
        """Accumulate statistics from one BGR uint8 image."""
        lum = _bgr_to_lum_f64(bgr)
        self._mean_sum += float(np.mean(lum))
        self._rms_sum += float(np.std(lum))
        self._count += 1

    def finalize(self) -> tuple[float, float]:
        """
        Return (target_mean_luminance, target_rms_contrast) as the
        arithmetic mean of individual image statistics.

        Returns (128.0, 30.0) if no images were added.
        """
        if self._count == 0:
            return 128.0, 30.0
        return self._mean_sum / self._count, self._rms_sum / self._count

    @property
    def count(self) -> int:
        return self._count
