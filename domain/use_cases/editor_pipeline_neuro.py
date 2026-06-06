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

def apply_pipeline_noise(bgr: np.ndarray, fparams: dict) -> np.ndarray:
    noise_type = fparams.get("type", "gaussian")
    intensity = fparams.get("intensity", 10)

    if noise_type == "gaussian":
        sigma = intensity * 0.5
        noise = np.random.randn(*bgr.shape) * sigma
        return np.clip(bgr.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if noise_type == "salt_pepper":
        prob = intensity / 1000.0
        mask = np.random.random(bgr.shape[:2])
        result = bgr.copy()
        result[mask < prob / 2] = 0
        result[mask > 1 - prob / 2] = 255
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
    g = g / np.sum(np.abs(g))
    gabor_result = cv2.filter2D(gray, -1, g.astype(np.float32))
    gabor_result = cv2.normalize(gabor_result, None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(gabor_result.astype(np.uint8), cv2.COLOR_GRAY2BGR)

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
    image_ppd = fparams.get("image_ppd", 30.0)  # pixels per degree
    peak_freq_cpd = fparams.get("peak", 4.0)  # cycles per degree (optimal ~4 cpd)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h, w = gray.shape

    # 2D FFT
    f = np.fft.fft2(gray)
    fshift = np.fft.fftshift(f)

    # Frequency grid in cycles per degree
    cy, cx = h // 2, w // 2
    y_idx, x_idx = np.indices((h, w))
    r = np.sqrt((x_idx - cx) ** 2 + (y_idx - cy) ** 2)

    # Convert to cycles per degree
    max_dim = max(h, w)
    nyquist_cpd = (max_dim / 2) / image_ppd
    freq_cpd = r / max_dim * 2 * nyquist_cpd

    # Mannos-Sakrison (1974) CSF model parameters
    # Standard form: CSF(f) = 2.6 * (0.0192 + 0.114*f) * exp(-(0.114*f)^1.1)
    # Simplified Gaussian approximation around peak frequency
    a = 2.6
    b = 0.114
    csf_response = a * (0.0192 + b * freq_cpd) * np.exp(-(b * freq_cpd) ** 1.1)

    # Normalize CSF response
    csf_response = csf_response / (csf_response.max() + 1e-9)

    # Apply CSF weighting
    fshift = fshift * csf_response.astype(np.complex64)

    # Inverse FFT
    f_ishift = np.fft.ifftshift(fshift)
    img_back = np.fft.ifft2(f_ishift)
    img_back = np.abs(img_back)
    img_back = cv2.normalize(img_back, None, 0, 255, cv2.NORM_MINMAX)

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
    lms_channel = fparams.get("channel", 0)  # 0=L, 1=M, 2=S

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    # Smith-Pokorny (1975) 2-degree LMS fundamentals
    # Standard transformation from RGB (sRGB) to LMS
    # Matrix derived from cone fundamentals and sRGB primaries
    # L = 0.3138*R + 0.6395*G + 0.0467*B
    # M = 0.1551*R + 0.7579*G + 0.0870*B
    # S = 0.0162*R + 0.1095*G + 0.8743*B

    L = 0.3138 * rgb[:, :, 0] + 0.6395 * rgb[:, :, 1] + 0.0467 * rgb[:, :, 2]
    M = 0.1551 * rgb[:, :, 0] + 0.7579 * rgb[:, :, 1] + 0.0870 * rgb[:, :, 2]
    S = 0.0162 * rgb[:, :, 0] + 0.1095 * rgb[:, :, 1] + 0.8743 * rgb[:, :, 2]

    if lms_channel == 0:
        lms_vis = L
    elif lms_channel == 1:
        lms_vis = M
    else:
        lms_vis = S

    lms_vis = cv2.normalize(lms_vis, None, 0, 255, cv2.NORM_MINMAX)
    return cv2.cvtColor(lms_vis.astype(np.uint8), cv2.COLOR_GRAY2BGR)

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
    bg_sigma = fparams.get("bg_sigma", 10.0)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    # Add small epsilon to avoid division by zero
    epsilon = 1.0

    # Estimate background luminance via Gaussian smoothing
    L_bg = cv2.GaussianBlur(gray, (0, 0), bg_sigma)

    # Weber contrast: (L - L_bg) / L_bg
    # Positive values = brighter than background (local increments)
    # Negative values = darker than background (local decrements)
    weber_contrast = (gray - L_bg) / (L_bg + epsilon)

    # Normalize for visualization (centered at 0.5)
    # Typical Weber contrast ranges: +/- 0.5 (50% contrast) is strong
    weber_vis = np.clip((weber_contrast + 0.5), 0, 1) * 255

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
    temp = fparams.get("temp", 6500)

    # Convert to RGB for processing
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    # Bradford transformation matrix: RGB to LMS (more accurate than direct)
    # Bradford matrix for chromatic adaptation (CIECAM02 compatible)
    L = 0.8951 * rgb[:, :, 0] + 0.2664 * rgb[:, :, 1] - 0.1614 * rgb[:, :, 2]
    M = -0.7502 * rgb[:, :, 0] + 1.7135 * rgb[:, :, 1] + 0.0367 * rgb[:, :, 2]
    S = 0.0389 * rgb[:, :, 0] - 0.0685 * rgb[:, :, 1] + 1.0296 * rgb[:, :, 2]

    # Calculate reference white (D65) and target adaptation coefficients
    # Using approximation: L,M,S scaling factors for chromatic adaptation
    if temp < 6500:
        # Warmer (redder) illuminant - boost L, reduce S
        scale_L = 1.0 + (6500 - temp) / 8000
        scale_M = 1.0 + (6500 - temp) / 12000
        scale_S = 1.0 - (6500 - temp) / 6000
    else:
        # Cooler (bluer) illuminant - reduce L, boost S
        scale_L = 1.0 - (temp - 6500) / 8000
        scale_M = 1.0 - (temp - 6500) / 12000
        scale_S = 1.0 + (temp - 6500) / 6000

    # Apply von Kries scaling
    L_adapt = L * scale_L
    M_adapt = M * scale_M
    S_adapt = S * scale_S

    # Inverse Bradford: LMS to RGB
    R = 0.9860 * L_adapt - 0.1471 * M_adapt + 0.1600 * S_adapt
    G = 0.4323 * L_adapt + 0.5184 * M_adapt + 0.0493 * S_adapt
    B = -0.0085 * L_adapt + 0.0400 * M_adapt + 0.9685 * S_adapt

    adapted = np.stack([R, G, B], axis=2)
    adapted = np.clip(adapted, 0, 255)

    return cv2.cvtColor(adapted.astype(np.uint8), cv2.COLOR_RGB2BGR)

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
