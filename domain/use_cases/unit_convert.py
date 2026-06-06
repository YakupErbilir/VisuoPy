"""
Physical unit conversions for vision science.

No Qt dependencies. No I/O. Pure conversion functions.
"""
from __future__ import annotations

# Length conversions
def cm_to_inches(cm: float) -> float:
    """Convert centimeters to inches."""
    return cm / 2.54

def inches_to_cm(inches: float) -> float:
    """Convert inches to centimeters."""
    return inches * 2.54

def mm_to_cm(mm: float) -> float:
    """Convert millimeters to centimeters."""
    return mm / 10.0

def cm_to_mm(cm: float) -> float:
    """Convert centimeters to millimeters."""
    return cm * 10.0

# Luminance / Illuminance conversions
def lux_to_nits(lux: float, reflectance: float = 1.0) -> float:
    """
    Convert illuminance (lux) to luminance (nits/cd/m²).
    
    For a perfect Lambertian reflector: L = E / π
    where L is luminance (nits), E is illuminance (lux).
    
    With surface reflectance: L = E * reflectance / π
    
    Args:
        lux: Illuminance in lux (lumens/m²)
        reflectance: Surface reflectance [0.0, 1.0], default 1.0 (perfect white)
        
    Returns:
        Luminance in nits (cd/m²)
    """
    import math
    return lux * reflectance / math.pi

def nits_to_lux(nits: float, reflectance: float = 1.0) -> float:
    """
    Convert luminance (nits) to illuminance (lux).
    
    Inverse of lux_to_nits.
    
    Args:
        nits: Luminance in nits (cd/m²)
        reflectance: Surface reflectance [0.0, 1.0], default 1.0
        
    Returns:
        Illuminance in lux
    """
    import math
    if reflectance <= 0:
        raise ValueError("reflectance must be positive")
    return nits * math.pi / reflectance

def nits_to_cdm2(nits: float) -> float:
    """
    Nits to candela per square meter (1:1 conversion).
    
    "Nits" and "cd/m²" are synonymous.
    """
    return nits

def cdm2_to_nits(cdm2: float) -> float:
    """
    Candela per square meter to nits (1:1 conversion).
    """
    return cdm2

# Pixel/Degree conversions
def degrees_to_pixels(degrees: float, ppd: float) -> float:
    """
    Convert visual angle in degrees to pixels.
    
    Args:
        degrees: Visual angle in degrees
        ppd: Pixels per degree conversion factor
        
    Returns:
        Pixel count
    """
    return degrees * ppd

def pixels_to_degrees(pixels: float, ppd: float) -> float:
    """
    Convert pixels to visual angle in degrees.
    
    Args:
        pixels: Pixel count
        ppd: Pixels per degree conversion factor
        
    Returns:
        Visual angle in degrees
    """
    if ppd == 0:
        raise ValueError("ppd cannot be zero")
    return pixels / ppd

# Time conversions
def ms_to_frames(duration_ms: float, refresh_rate_hz: float) -> float:
    """
    Convert duration in milliseconds to frame count (may be fractional).
    
    Args:
        duration_ms: Duration in milliseconds
        refresh_rate_hz: Refresh rate in Hz
        
    Returns:
        Frame count (float)
    """
    frame_duration = 1000.0 / refresh_rate_hz
    return duration_ms / frame_duration if frame_duration > 0 else 0.0

def frames_to_ms(frame_count: float, refresh_rate_hz: float) -> float:
    """
    Convert frame count to duration in milliseconds.
    
    Args:
        frame_count: Number of frames (may be fractional)
        refresh_rate_hz: Refresh rate in Hz
        
    Returns:
        Duration in milliseconds
    """
    frame_duration = 1000.0 / refresh_rate_hz
    return frame_count * frame_duration

# Resolution conversions
def dpi_to_dpcm(dpi: float) -> float:
    """Convert dots per inch to dots per centimeter."""
    return dpi / 2.54

def dpcm_to_dpi(dpcm: float) -> float:
    """Convert dots per centimeter to dots per inch."""
    return dpcm * 2.54

# Bit depth conversions
def normalize_to_float(value: int, bit_depth: int) -> float:
    """
    Normalize integer DAC value to float [0.0, 1.0].
    
    Args:
        value: Integer DAC value
        bit_depth: Bit depth (8, 10, 12, etc.)
        
    Returns:
        Normalized float value
    """
    max_val = (1 << bit_depth) - 1
    return value / max_val if max_val > 0 else 0.0

def float_to_normalized(value: float, bit_depth: int) -> int:
    """
    Convert float [0.0, 1.0] to integer DAC value.
    
    Args:
        value: Float value [0.0, 1.0]
        bit_depth: Bit depth
        
    Returns:
        Integer DAC value
    """
    max_val = (1 << bit_depth) - 1
    return int(round(max(0.0, min(1.0, value)) * max_val))

__all__ = [
    # Length
    "cm_to_inches",
    "inches_to_cm",
    "mm_to_cm",
    "cm_to_mm",
    # Luminance
    "lux_to_nits",
    "nits_to_lux",
    "nits_to_cdm2",
    "cdm2_to_nits",
    # Visual angle
    "degrees_to_pixels",
    "pixels_to_degrees",
    # Time
    "ms_to_frames",
    "frames_to_ms",
    # Resolution
    "dpi_to_dpcm",
    "dpcm_to_dpi",
    # Bit depth
    "normalize_to_float",
    "float_to_normalized",
]
