"""
Vision science psychophysics calculations — pure functions.

No Qt dependencies. No I/O. Testable with standard unit tests.

References:
- Brainard, D. H. (1997). The Psychophysics Toolbox. Spatial Vision.
- Psychopy documentation on visual angle calculations.
"""
from __future__ import annotations

import math
from typing import Literal

import numpy as np


def srgb_to_linear(srgb: float | np.ndarray) -> np.ndarray:
    """Convert sRGB values in [0, 1] to linear light (IEC 61966-2-1 EOTF)."""
    c = np.clip(np.asarray(srgb, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(linear: float | np.ndarray) -> np.ndarray:
    """Convert linear light values in [0, 1] to sRGB (IEC 61966-2-1 OETF)."""
    c = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * (c ** (1.0 / 2.4)) - 0.055)

def visual_angle_degrees(size_cm: float, distance_cm: float) -> float:
    """
    Calculate visual angle in degrees.
    
    Formula: V = 2 * arctan(size / (2 * distance))
    
    The "57.3 cm rule": At 57.3 cm viewing distance, 1 cm stimulus width
    subtends approximately 1 degree of visual angle. This is because
    2 * arctan(1 / (2 * 57.3)) * (180/π) ≈ 1.0°
    
    Args:
        size_cm: Physical stimulus size (width or height) in centimeters
        distance_cm: Viewing distance from eye to screen in centimeters
        
    Returns:
        Visual angle in degrees
        
    Raises:
        ValueError: If size_cm or distance_cm <= 0
        
    Example:
        >>> visual_angle_degrees(1.0, 57.3)  # ~1.0 degrees
        1.0
    """
    if size_cm <= 0:
        raise ValueError(f"size_cm must be positive, got {size_cm}")
    if distance_cm <= 0:
        raise ValueError(f"distance_cm must be positive, got {distance_cm}")
    
    return 2.0 * math.degrees(math.atan(size_cm / (2.0 * distance_cm)))

def pixels_per_degree(screen_width_px: int, screen_width_cm: float, distance_cm: float) -> float:
    """
    Calculate pixels per degree of visual angle (PPD).
    
    PPD = screen_width_px / visual_angle_of_screen_in_degrees
    
    This is the critical conversion factor for drawing stimuli in psychophysics
    experiments. Once PPD is known, stimuli can be sized in pixels using:
        pixels = degrees * PPD
    
    Args:
        screen_width_px: Screen resolution width in pixels
        screen_width_cm: Physical screen width in centimeters
        distance_cm: Viewing distance from eye to screen in centimeters
        
    Returns:
        Pixels per degree of visual angle
        
    Raises:
        ValueError: If any input <= 0
    """
    if screen_width_px <= 0:
        raise ValueError(f"screen_width_px must be positive, got {screen_width_px}")
    if screen_width_cm <= 0:
        raise ValueError(f"screen_width_cm must be positive, got {screen_width_cm}")
    if distance_cm <= 0:
        raise ValueError(f"distance_cm must be positive, got {distance_cm}")
    
    # Total visual angle subtended by screen
    total_angle_deg = visual_angle_degrees(screen_width_cm, distance_cm)
    
    if total_angle_deg == 0:
        return 0.0
    
    return screen_width_px / total_angle_deg

def eccentricity_degrees(
    stimulus_x_px: float,
    stimulus_y_px: float,
    fovea_x_px: float,
    fovea_y_px: float,
    ppd: float
) -> float:
    """
    Calculate eccentricity from fovea (central vision) in degrees.
    
    Eccentricity is the angular distance between the fovea (where the observer
    is fixating) and a peripheral stimulus location. Critical for parafoveal
    and perifoveal stimulus placement in vision research.
    
    Args:
        stimulus_x_px: Stimulus X position in pixels
        stimulus_y_px: Stimulus Y position in pixels
        fovea_x_px: Fixation point X position in pixels
        fovea_y_px: Fixation point Y position in pixels
        ppd: Pixels per degree conversion factor
        
    Returns:
        Eccentricity in visual degrees
        
    Raises:
        ValueError: If ppd <= 0
    """
    if ppd <= 0:
        raise ValueError(f"ppd must be positive, got {ppd}")
    
    # Euclidean distance in pixels
    pixel_distance = math.sqrt(
        (stimulus_x_px - fovea_x_px) ** 2 + 
        (stimulus_y_px - fovea_y_px) ** 2
    )
    
    return pixel_distance / ppd

def frame_duration_ms(refresh_rate_hz: float) -> float:
    """
    Calculate duration of a single frame in milliseconds.
    
    Formula: duration_ms = 1000 / refresh_rate_hz
    
    Common values:
        - 60 Hz → 16.67 ms
        - 120 Hz → 8.33 ms
        - 144 Hz → 6.94 ms
        - 240 Hz → 4.17 ms
    
    Args:
        refresh_rate_hz: Monitor refresh rate in Hz
        
    Returns:
        Frame duration in milliseconds
        
    Raises:
        ValueError: If refresh_rate_hz <= 0
    """
    if refresh_rate_hz <= 0:
        raise ValueError(f"refresh_rate_hz must be positive, got {refresh_rate_hz}")
    
    return 1000.0 / refresh_rate_hz

def nearest_frame_count(desired_duration_ms: float, refresh_rate_hz: float) -> tuple[int, float]:
    """
    Round desired duration to nearest integer frame count.
    
    In psychophysics timing, stimulus durations must align with the monitor's
    refresh cycle. This function finds the nearest achievable duration and
    the actual duration it represents.
    
    Args:
        desired_duration_ms: Target duration in milliseconds
        refresh_rate_hz: Monitor refresh rate in Hz
        
    Returns:
        Tuple of (frame_count, actual_duration_ms)
        
    Example:
        >>> nearest_frame_count(50, 60)  # Request 50ms @ 60Hz
        (3, 50.01)  # Actually 3 frames = 50.01ms
    """
    frame_dur = frame_duration_ms(refresh_rate_hz)
    
    if frame_dur <= 0:
        return 0, 0.0
    
    # Calculate frames needed (minimum 1 frame)
    exact_frames = desired_duration_ms / frame_dur
    frames = max(1, round(exact_frames))
    
    actual_duration = frames * frame_dur
    
    return frames, actual_duration

def analyze_frame_drops(
    frame_timestamps_ms: list[float],
    refresh_rate_hz: float,
    tolerance_ratio: float = 0.5
) -> dict:
    """
    Analyze frame timestamps to detect dropped frames.
    
    A "dropped frame" occurs when the actual interval between consecutive
    frames exceeds the expected frame duration by more than `tolerance_ratio`
    of a frame.
    
    Args:
        frame_timestamps_ms: Monotonic timestamps when each frame was drawn (ms)
        refresh_rate_hz: Monitor refresh rate
        tolerance_ratio: Acceptable jitter as fraction of frame duration (default 0.5)
    
    Returns:
        Dict with:
            - total_frames: Number of frames recorded
            - expected_duration_ms: Expected frame duration
            - mean_interval_ms: Average measured interval
            - max_interval_ms: Worst-case interval
            - std_interval_ms: Standard deviation of intervals
            - dropped_count: Estimated number of dropped frames
            - drop_rate: Fraction of frames dropped [0.0, 1.0]
            - quality: "excellent" | "good" | "marginal" | "poor"
    
    Example:
        >>> stamps = [0, 16.67, 33.34, 50.01, 83.35]  # one frame dropped
        >>> result = analyze_frame_drops(stamps, 60.0)
        >>> result["dropped_count"]
        1
    """
    if refresh_rate_hz <= 0:
        raise ValueError(f"refresh_rate_hz must be positive, got {refresh_rate_hz}")
    
    n = len(frame_timestamps_ms)
    if n < 2:
        return {
            "total_frames": n,
            "expected_duration_ms": 1000.0 / refresh_rate_hz,
            "mean_interval_ms": 0.0,
            "max_interval_ms": 0.0,
            "std_interval_ms": 0.0,
            "dropped_count": 0,
            "drop_rate": 0.0,
            "quality": "unknown",
        }
    
    expected = 1000.0 / refresh_rate_hz
    threshold = expected * (1.0 + tolerance_ratio)
    
    intervals = [
        frame_timestamps_ms[i + 1] - frame_timestamps_ms[i]
        for i in range(n - 1)
    ]
    
    mean_interval = sum(intervals) / len(intervals)
    max_interval = max(intervals)
    
    # Standard deviation
    variance = sum((x - mean_interval) ** 2 for x in intervals) / len(intervals)
    std_interval = variance ** 0.5
    
    # Count drops: each over-threshold interval contains at least one drop
    # Number of drops in an interval = round(interval / expected) - 1
    dropped_count = 0
    for interval in intervals:
        if interval > threshold:
            drops_in_interval = max(0, round(interval / expected) - 1)
            dropped_count += drops_in_interval
    
    drop_rate = dropped_count / n if n > 0 else 0.0
    
    if drop_rate < 0.001:
        quality = "excellent"
    elif drop_rate < 0.01:
        quality = "good"
    elif drop_rate < 0.05:
        quality = "marginal"
    else:
        quality = "poor"
    
    return {
        "total_frames": n,
        "expected_duration_ms": expected,
        "mean_interval_ms": mean_interval,
        "max_interval_ms": max_interval,
        "std_interval_ms": std_interval,
        "dropped_count": dropped_count,
        "drop_rate": drop_rate,
        "quality": quality,
    }

def michelson_contrast(lum_max: float, lum_min: float) -> float:
    """
    Calculate Michelson contrast.
    
    Formula: (Lmax - Lmin) / (Lmax + Lmin)
    
    Michelson contrast ranges from -1.0 to +1.0:
        - 0.0: No contrast (uniform luminance)
        - 1.0: Maximum contrast (Lmin = 0)
        - -1.0: Inverse contrast (Lmax = 0)
    
    Standard for gratings and periodic stimuli in vision science.
    
    Args:
        lum_max: Maximum luminance (cd/m² or arbitrary units)
        lum_min: Minimum luminance (cd/m² or arbitrary units)
        
    Returns:
        Michelson contrast value [-1.0, 1.0]
        
    Raises:
        ValueError: If both luminances are negative
    """
    if lum_max < 0 or lum_min < 0:
        raise ValueError("Luminance values cannot be negative")
    
    denominator = lum_max + lum_min
    
    if denominator == 0:
        return 0.0
    
    return (lum_max - lum_min) / denominator

def weber_contrast(lum_target: float, lum_background: float) -> float:
    """
    Calculate Weber contrast.
    
    Formula: (Ltarget - Lbackground) / Lbackground
    
    Weber contrast expresses contrast relative to the background.
    Commonly used for single target detection and increment/decrement
    stimuli.
    
    Args:
        lum_target: Target luminance
        lum_background: Background luminance
        
    Returns:
        Weber contrast value (unbounded, but typically -1 to +∞)
        
    Raises:
        ValueError: If background luminance is zero
    """
    if lum_background == 0:
        raise ValueError("Background luminance cannot be zero for Weber contrast")
    
    return (lum_target - lum_background) / lum_background

def contrast_from_type(
    contrast_type: Literal["michelson", "weber"],
    lum_max: float,
    lum_min: float,
    lum_background: float | None = None
) -> float:
    """
    Unified contrast calculation dispatcher.
    
    Args:
        contrast_type: "michelson" or "weber"
        lum_max: Maximum luminance
        lum_min: Minimum luminance (used for Michelson, fallback for Weber background)
        lum_background: Background luminance (for Weber), defaults to lum_min
        
    Returns:
        Contrast value per selected type
    """
    if contrast_type == "michelson":
        return michelson_contrast(lum_max, lum_min)
    else:  # weber
        bg = lum_background if lum_background is not None else lum_min
        return weber_contrast(lum_max, bg)

def gamma_linearization(value: float, gamma: float) -> float:
    """
    Apply inverse gamma correction (linearization).
    
    Monitors have non-linear response. To get linear luminance increase,
    apply inverse gamma to the desired linear value before sending to display.
    
    Formula: output = input^(1/gamma)
    
    Standard gamma values:
        - sRGB: ~2.2
        - Rec.709: ~2.4
        - Linear: 1.0
    
    Args:
        value: Linear input value [0.0, 1.0]
        gamma: Display gamma value
        
    Returns:
        Gamma-corrected value for display DAC
    """
    if value <= 0:
        return 0.0
    if value > 1.0:
        value = 1.0
    if gamma <= 0:
        raise ValueError(f"gamma must be positive, got {gamma}")

    return value ** (1.0 / gamma)

def generate_gamma_lut(
    target_levels: int,
    display_gamma: float,
    bit_depth: int = 8
) -> list[int]:
    """
    Generate a gamma-corrected lookup table (LUT).
    
    Creates a lookup table mapping linear luminance levels to DAC values
    with inverse gamma correction applied.
    
    Args:
        target_levels: Number of luminance levels to generate (e.g., 256 for 8-bit)
        display_gamma: Display gamma value (typically 2.2)
        bit_depth: DAC bit depth (8 or 10)
        
    Returns:
        List of DAC values [0, 2^bit_depth - 1]
        
    Example:
        >>> lut = generate_gamma_lut(256, 2.2, 8)
        >>> len(lut)
        256
        >>> lut[0], lut[-1]
        0, 255
    """
    if target_levels <= 0:
        raise ValueError(f"target_levels must be positive, got {target_levels}")
    if bit_depth not in (8, 10):
        raise ValueError(f"bit_depth must be 8 or 10, got {bit_depth}")
    
    max_dac = (1 << bit_depth) - 1  # 255 for 8-bit, 1023 for 10-bit
    
    lut = []
    for i in range(target_levels):
        # Normalized linear input [0, 1]
        linear = i / (target_levels - 1) if target_levels > 1 else 0.0
        
        # Apply inverse gamma
        corrected = gamma_linearization(linear, display_gamma)
        
        # Scale to DAC range
        dac_value = int(round(corrected * max_dac))
        dac_value = max(0, min(max_dac, dac_value))  # Clamp
        
        lut.append(dac_value)
    
    return lut

def achievable_contrast_with_ambient(
    screen_max_nits: float,
    ambient_lux: float,
    reflection_factor: float = 0.05
) -> float:
    """
    Estimate achievable Michelson contrast given ambient lighting.
    
    Ambient light reflects off the screen, raising the effective black level.
    This reduces achievable contrast.
    
    Formula:
        ambient_nits = ambient_lux * reflection_factor / π
        effective_black = ambient_nits
        effective_white = screen_max_nits + ambient_nits
        achievable = (effective_white - effective_black) / (effective_white + effective_black)

    Args:
        screen_max_nits: Maximum screen luminance in cd/m² (nits)
        ambient_lux: Ambient illuminance in lux
        reflection_factor: Screen reflectance (default 5% for matte LCD)

    Returns:
        Estimated achievable Michelson contrast in [0.0, 1.0]
    """
    if screen_max_nits < 0:
        raise ValueError(f"screen_max_nits must be non-negative, got {screen_max_nits}")
    if ambient_lux < 0:
        raise ValueError(f"ambient_lux must be non-negative, got {ambient_lux}")

    ambient_nits = ambient_lux * reflection_factor / math.pi
    effective_black = ambient_nits
    effective_white = screen_max_nits + ambient_nits

    denom = effective_white + effective_black
    if denom <= 0:
        return 0.0

    return (effective_white - effective_black) / denom

def is_57cm_rule_applicable(distance_cm: float, tolerance_cm: float = 1.5) -> bool:
    """
    Check if viewing distance is near the 57.3 cm "1cm = 1deg" rule.
    
    Args:
        distance_cm: Viewing distance in cm
        tolerance_cm: Acceptable deviation from 57.3 cm
        
    Returns:
        True if distance is within tolerance of 57.3 cm
    """
    return abs(distance_cm - 57.3) <= tolerance_cm

def estimate_cm_per_degree(distance_cm: float) -> float:
    """
    Estimate cm per degree at given viewing distance.
    
    At 57.3 cm, this returns ~1.0 cm/deg.
    Useful for quick mental calculations in lab settings.
    
    Args:
        distance_cm: Viewing distance in cm
        
    Returns:
        Centimeters per degree of visual angle
    """
    if distance_cm <= 0:
        raise ValueError(f"distance_cm must be positive, got {distance_cm}")
    
    # For small angles: size ≈ distance * angle_in_radians
    # angle_in_radians = 1 degree = π/180
    # size ≈ distance * π/180
    return distance_cm * math.pi / 180.0

__all__ = [
    "srgb_to_linear",
    "linear_to_srgb",
    "visual_angle_degrees",
    "pixels_per_degree",
    "eccentricity_degrees",
    "frame_duration_ms",
    "nearest_frame_count",
    "analyze_frame_drops",
    "michelson_contrast",
    "weber_contrast",
    "contrast_from_type",
    "gamma_linearization",
    "generate_gamma_lut",
    "achievable_contrast_with_ambient",
    "is_57cm_rule_applicable",
    "estimate_cm_per_degree",
]
