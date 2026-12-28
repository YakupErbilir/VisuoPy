"""
Neuro / contrast pipeline steps for `apply_editor_pipeline_step` / legacy science stack.

fparams keys match editor_panel pipeline JSON and legacy _postprocess_legacy_stack wiring.

References:
- Mannos, J. L., & Sakrison, D. J. (1974). The effects of a visual fidelity criterion
  on the encoding of images. IEEE Transactions on Information Theory, 20(4), 525-536.
- Smith, V. C., & Pokorny, J. (1975). Spectral sensitivity of the foveal cone
  photopigments between 400 and 500 nm. Vision Research, 15(2), 161-171.
- von Kries, J. (1905). Die Gesichtsempfindungen. In Nagel's Handbuch d. Physiol.
- Wallach, H. (1948). Brightness constancy and the nature of achromatic colors.
  Journal of Experimental Psychology, 38(3), 310-324.
"""

from __future__ import annotations

import numpy as np
import cv2

from domain.use_cases.vision_math import linear_to_srgb, srgb_to_linear

# IEC 61966-2-1 sRGB (D65) <-> CIE 1931 XYZ
_M_SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)
_M_XYZ_TO_SRGB = np.linalg.inv(_M_SRGB_TO_XYZ)

# Bradford chromatic adaptation matrix (CIECAM02 / ICC)
_M_BRADFORD = np.array(
    [
        [0.8951, 0.2664, -0.1614],
        [-0.7502, 1.7135, 0.0367],
        [0.0389, -0.0685, 1.0296],
    ],
    dtype=np.float64,
)
_M_BRADFORD_INV = np.linalg.inv(_M_BRADFORD)

# Hunt-Pointer-Estevez (D65-normalized) XYZ -> LMS cone fundamentals
_M_XYZ_TO_LMS_HPE = np.array(
    [
        [0.4002, 0.7076, -0.0808],
        [-0.2263, 1.1653, 0.0457],
        [0.0000, 0.0000, 0.9182],
    ],
    dtype=np.float64,
)
_D65_XYZ = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)


def bgr_to_lms_hpe(bgr: np.ndarray) -> np.ndarray:
    """Convert sRGB BGR uint8 image to linear HPE LMS cone activations."""
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float64) / 255.0
    rgb_lin = srgb_to_linear(rgb)
    xyz = rgb_lin @ _M_SRGB_TO_XYZ.T
    return xyz @ _M_XYZ_TO_LMS_HPE.T


def _cct_to_xyz_white(temp_k: float) -> np.ndarray:
    """Approximate Planckian/daylight illuminant white XYZ (Y=1) from CCT (Kang et al., 2002)."""
    t = float(np.clip(temp_k, 1667.0, 25000.0))
    inv_t = 1000.0 / t
    if t <= 4000.0:
        x = (
            -0.2661239 * inv_t**3
            - 0.2343589 * inv_t**2
            + 0.8776956 * inv_t
            + 0.179910
        )
    else:
        x = (
            -3.0258469 * inv_t**3
            + 2.1070379 * inv_t**2
            + 0.2226347 * inv_t
            + 0.240390
        )

    if t <= 2222.0:
        y = -1.1063814 * x**3 - 1.34811020 * x**2 + 2.18555832 * x - 0.20219683
    elif t <= 4000.0:
        y = -0.9549476 * x**3 - 1.37418593 * x**2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x**3 - 5.87338670 * x**2 + 3.75112997 * x - 0.37001483

    y = max(y, 1e-6)
    return np.array([x / y, 1.0, (1.0 - x - y) / y], dtype=np.float64)


def apply_pipeline_noise(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    nt = str(fparams.get("type", "gaussian") or "gaussian").strip().lower()
    intensity = float(fparams.get("intensity", 10) or 0)
    rng = np.random.default_rng(fparams.get("seed"))

    if "gauss" in nt:
        sigma = intensity * 0.5
        noise = rng.normal(0.0, sigma, size=bgr.shape)
        return np.clip(bgr.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if any(tok in nt for tok in ("salt", "pepper", "tuz", "biber")):
        prob = max(0.0, min(1.0, intensity / 1000.0))
        mask = rng.random(bgr.shape[:2])
        result = bgr.copy()
        result[mask < prob / 2.0] = 0
        result[mask > 1.0 - prob / 2.0] = 255
        return result
    return bgr

def apply_pipeline_gabor(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    theta = fparams.get("theta", 0) * np.pi / 180.0
    freq = fparams.get("freq", 0.15)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    sigma_x, sigma_y = 5.0, 5.0
    nstds = 3
    xmax = max(abs(nstds * sigma_x * np.cos(theta)), abs(nstds * sigma_y * np.sin(theta)))
    xmax = int(np.ceil(max(1.0, xmax)))
    ymax = max(abs(nstds * sigma_x * np.sin(theta)), abs(nstds * sigma_y * np.cos(theta)))
    ymax = int(np.ceil(max(1.0, ymax)))
    xmin, ymin = -xmax, -ymax
    x, y = np.meshgrid(np.arange(xmin, xmax + 1), np.arange(ymin, ymax + 1))
    rotx = x * np.cos(theta) + y * np.sin(theta)
    roty = -x * np.sin(theta) + y * np.cos(theta)
    g = np.exp(-0.5 * (rotx**2 / sigma_x**2 + roty**2 / sigma_y**2))
    g = g * np.cos(2 * np.pi * freq * rotx)
    g = g - np.mean(g)  # zero-DC balanced Gabor kernel
    denom = float(np.sum(np.abs(g)))
    if denom > 1e-12:
        g = g / denom
    gabor_result = cv2.filter2D(gray, cv2.CV_32F, g.astype(np.float32))
    if float(np.ptp(gabor_result)) > 1e-9:
        gabor_vis = cv2.normalize(gabor_result, None, 0, 255, cv2.NORM_MINMAX)
    else:
        gabor_vis = np.full_like(gabor_result, 128.0)
    return cv2.cvtColor(np.clip(gabor_vis, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)

def apply_pipeline_dog(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    sigma1 = fparams.get("sigma1", 1.0)
    sigma2 = fparams.get("sigma2", 2.0)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g1 = cv2.GaussianBlur(gray, (0, 0), sigma1)
    g2 = cv2.GaussianBlur(gray, (0, 0), sigma2)
    dog = g1 - g2
    dog = cv2.normalize(dog, None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(dog.astype(np.uint8), cv2.COLOR_GRAY2BGR)

def apply_pipeline_csf(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Contrast Sensitivity Function filtering using Mannos-Sakrison (1974) model.

    Implements the standard CSF model: CSF(f) = a * f * exp(-b * f) * sqrt(1 + c * exp(b * f))
    where f is spatial frequency in cycles/degree.

    Note: This requires image_ppd parameter for physical calibration.
    Without image_ppd, defaults to 30 ppd which is typical for vision experiments.
    """
    image_ppd = max(1.0, float(fparams.get("image_ppd", 30.0) or 30.0))  # pixels per degree
    peak_freq_cpd = max(0.25, float(fparams.get("peak", 4.0) or 4.0))  # cycles per degree

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float64)
    h, w = gray.shape

    # 2D isotropic frequency grid in cycles per degree (unshifted, matches fft2)
    fx = np.fft.fftfreq(w) * image_ppd
    fy = np.fft.fftfreq(h) * image_ppd
    FX, FY = np.meshgrid(fx, fy)
    freq_cpd = np.sqrt(FX**2 + FY**2)

    # Mannos-Sakrison (1974) CSF scaled so its peak sits at peak_freq_cpd
    # Natural peak of 2.6*(0.0192 + 0.114*f)*exp(-(0.114*f)^1.1) is ~7.93 cpd
    f_ms_peak = 7.93
    f_scaled = freq_cpd * (f_ms_peak / peak_freq_cpd)
    csf_response = 2.6 * (0.0192 + 0.114 * f_scaled) * np.exp(-((0.114 * f_scaled) ** 1.1))
    csf_max = float(np.max(csf_response))
    if csf_max > 1e-12:
        csf_response = csf_response / csf_max
    # Preserve DC (mean luminance)
    csf_response[0, 0] = 1.0

    # Real-part inverse FFT (never np.abs, which destroys signed contrast residuals)
    f_filtered = np.fft.fft2(gray) * csf_response
    img_back = np.real(np.fft.ifft2(f_filtered))
    img_back = np.clip(img_back, 0.0, 255.0)

    return cv2.cvtColor(img_back.astype(np.uint8), cv2.COLOR_GRAY2BGR)

def apply_pipeline_lms(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    LMS cone activation visualization using Smith-Pokorny (1975) fundamentals.

    Converts RGB to LMS cone space using the standard transformation matrix
    derived from 2-deg fundamental measurements.

    References:
    - Smith, V. C., & Pokorny, J. (1975). Spectral sensitivity of the foveal cone
      photopigments between 400 and 500 nm. Vision Research, 15(2), 161-171.
    - Stockman, A., & Sharpe, L. T. (2000). The spectral sensitivities of the middle-
      and long-wavelength-sensitive cones derived from measurements in observers
      of known genotype. Vision Research, 40(13), 1711-1737.
    """
    lms_channel = int(fparams.get("channel", 0) or 0)  # 0=L, 1=M, 2=S
    lms = bgr_to_lms_hpe(bgr)
    if lms_channel == 0:
        lms_vis = lms[:, :, 0]
    elif lms_channel == 1:
        lms_vis = lms[:, :, 1]
    else:
        lms_vis = lms[:, :, 2]

    lms_vis = cv2.normalize(lms_vis.astype(np.float32), None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(np.clip(lms_vis, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)

# Backward-compatible alias (deprecated, use apply_pipeline_weber_local)
def apply_pipeline_weber(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """Deprecated: Use apply_pipeline_weber_local for correct Weber contrast."""
    return apply_pipeline_weber_local(bgr, fparams)

def apply_pipeline_weber_local(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Local Weber contrast visualization.

    Weber contrast: C = (L - L_bg) / L_bg
    where L is local luminance and L_bg is background luminance estimated via
    Gaussian smoothing (larger sigma = more global background estimate).

    Parameters:
    -----------
    bg_sigma : float
        Standard deviation of Gaussian for background estimation (in pixels).
        Larger values = more global background, smaller = more local.
        Default 10.0 pixels.
    """
    bg_sigma = max(0.5, float(fparams.get("bg_sigma", fparams.get("i0", 10.0)) or 10.0))

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float64) / 255.0
    rgb_lin = srgb_to_linear(rgb)
    # Linear BT.709 relative luminance
    lum = 0.2126 * rgb_lin[:, :, 0] + 0.7152 * rgb_lin[:, :, 1] + 0.0722 * rgb_lin[:, :, 2]

    epsilon = 1e-3
    L_bg = cv2.GaussianBlur(lum, (0, 0), bg_sigma)
    weber_contrast = (lum - L_bg) / (L_bg + epsilon)

    # Normalize for visualization (centered at 0.5; +/- 0.5 contrast maps to [0, 1])
    weber_vis = np.clip((weber_contrast + 0.5), 0.0, 1.0) * 255.0

    return cv2.cvtColor(weber_vis.astype(np.uint8), cv2.COLOR_GRAY2BGR)

def apply_pipeline_michelson(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    window = fparams.get("window", 10)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    ksize = (window, window)
    L_max = cv2.dilate(gray, np.ones(ksize, np.uint8))
    L_min = cv2.erode(gray, np.ones(ksize, np.uint8))
    michelson = (L_max - L_min) / (L_max + L_min + 1e-6)
    michelson_vis = cv2.normalize(michelson, None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(michelson_vis.astype(np.uint8), cv2.COLOR_GRAY2BGR)

def apply_pipeline_chromatic(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Chromatic adaptation using von Kries transform with Bradford cone responses.

    Simulates color appearance under different illuminant temperatures using
    the standard von Kries coefficient law applied in LMS space.

    Parameters:
    -----------
    temp : float
        Target color temperature in Kelvin.
        Daylight: 6500K (D65 reference), Tungsten: 2700K, Shade: 7500K

    References:
    -----------
    - von Kries, J. (1905). Die Gesichtsempfindungen.
    - Fairchild, M. D. (2013). Color Appearance Models (3rd ed.). Wiley.
    """
    temp = float(fparams.get("temp", 6500) or 6500.0)
    if abs(temp - 6500.0) < 1e-3:
        return bgr.copy()

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float64) / 255.0
    rgb_lin = srgb_to_linear(rgb)
    xyz = rgb_lin @ _M_SRGB_TO_XYZ.T
    lms = xyz @ _M_BRADFORD.T

    # True von Kries adaptation in Bradford cone space from D65 to target CCT white
    lms_d65 = _D65_XYZ @ _M_BRADFORD.T
    lms_tgt = _cct_to_xyz_white(temp) @ _M_BRADFORD.T
    gains = lms_tgt / np.maximum(lms_d65, 1e-9)

    xyz_adapt = (lms * gains) @ _M_BRADFORD_INV.T
    rgb_lin_adapt = xyz_adapt @ _M_XYZ_TO_SRGB.T
    rgb_srgb_adapt = linear_to_srgb(rgb_lin_adapt)
    adapted = np.clip(rgb_srgb_adapt * 255.0, 0.0, 255.0).astype(np.uint8)

    return cv2.cvtColor(adapted, cv2.COLOR_RGB2BGR)

def apply_pipeline_simultaneous(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    """
    Simultaneous contrast (induction) effect visualization.

    Implements local contrast induction where surround regions influence
    perceived brightness of center regions - the classic simultaneous
    contrast illusion mechanism.

    Formula: L_center - k * (L_surround - L_center)
    where k is the induction strength (typically 0.2-0.5)

    Parameters:
    -----------
    radius : float
        Surround Gaussian radius in pixels (controls spatial extent of induction)
    strength : float
        Induction strength factor (0.0-1.0), default 0.3

    References:
    -----------
    - Wallach, H. (1948). Brightness constancy and the nature of achromatic colors.
      Journal of Experimental Psychology, 38(3), 310-324.
    - Rudd, M. E., & Zemach, I. K. (2004). Quantitative properties of achromatic
      color induction: An edge integration analysis. Vision Research, 44(10), 971-981.
    """
    radius = fparams.get("radius", 10.0)
    strength = fparams.get("strength", 0.3)  # Induction strength

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    # Surround estimate via Gaussian blur
    surround = cv2.GaussianBlur(gray, (0, 0), radius)

    # Simultaneous contrast: center appears brighter when surround is dark
    # L_perceived = L_center - strength * (L_surround - L_center)
    # This creates the classic induction effect
    simultaneous = gray - strength * (surround - gray)

    simultaneous = cv2.normalize(simultaneous, None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(simultaneous.astype(np.uint8), cv2.COLOR_GRAY2BGR)
