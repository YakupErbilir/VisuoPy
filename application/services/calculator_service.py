"""
Application: Orchestrate vision calculations.

Delegates to domain/use_cases/ for math, infrastructure/hardware/ for probes.
No Qt dependencies — testable with mocked probes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional
from datetime import datetime

# Domain imports — pure math
from domain.use_cases.vision_math import (
    visual_angle_degrees,
    pixels_per_degree,
    eccentricity_degrees,
    frame_duration_ms,
    nearest_frame_count,
    analyze_frame_drops as _analyze_frame_drops,
    michelson_contrast,
    weber_contrast,
    generate_gamma_lut,
    achievable_contrast_with_ambient,
)
from domain.use_cases.unit_convert import lux_to_nits

# Infrastructure imports — hardware probing
from infrastructure.hardware.display_probe import DisplayProbe, DisplayInfo
from infrastructure.hardware.input_lag_estimator import InputLagEstimator

@dataclass
class CalculationResult:
    """Typed result container — serializable, no Qt."""
    category: Literal["spatial", "timing", "lighting"]
    operation: str
    inputs: dict
    outputs: dict
    warnings: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

class CalculatorService:
    """
    Application service: Coordinate domain calculations with hardware data.
    
    [AI_AGENT_NOTE]:
    - Stateless — thread-safe for single-instance usage
    - Probes injected for testability
    - All returns are plain dataclasses (no PySide)
    """
    
    def __init__(
        self,
        display_probe: Optional[DisplayProbe] = None,
        lag_estimator: Optional[InputLagEstimator] = None
    ):
        self._display = display_probe or DisplayProbe()
        self._lag = lag_estimator or InputLagEstimator()
    
    # ── Spatial Calculations ─────────────────────────
    
    def calculate_visual_angle(
        self,
        size_cm: float,
        distance_cm: float,
        use_57cm_rule: bool = False
    ) -> CalculationResult:
        """Visual angle with 57.3cm rule validation."""
        angle = visual_angle_degrees(size_cm, distance_cm)
        warnings = []
        
        if use_57cm_rule and 56.0 <= distance_cm <= 58.5:
            expected_cm_per_deg = size_cm / angle
            if abs(expected_cm_per_deg - 1.0) > 0.1:
                warnings.append(
                    f"57.3cm rule deviation: {expected_cm_per_deg:.2f} cm/° (expected ~1.0)"
                )
        
        return CalculationResult(
            category="spatial",
            operation="visual_angle",
            inputs={"size_cm": size_cm, "distance_cm": distance_cm},
            outputs={"angle_degrees": angle, "angle_minutes": angle * 60},
            warnings=warnings
        )
    
    def calculate_ppd(
        self,
        screen_width_px: int,
        screen_width_cm: float,
        distance_cm: float
    ) -> CalculationResult:
        """Pixels per degree calculation."""
        ppd = pixels_per_degree(screen_width_px, screen_width_cm, distance_cm)
        
        return CalculationResult(
            category="spatial",
            operation="pixels_per_degree",
            inputs={
                "screen_width_px": screen_width_px,
                "screen_width_cm": screen_width_cm,
                "distance_cm": distance_cm
            },
            outputs={"ppd": ppd, "recommended": ppd >= 30}
        )
    
    def detect_display_and_calculate_ppd(self, distance_cm: float) -> CalculationResult:
        """
        Probe hardware + calculate PPD in one operation.
        Falls back to manual entry if probe fails.
        """
        info = self._display.get_primary_display()
        if info.width_cm is None:
            return CalculationResult(
                category="spatial",
                operation="ppd_auto",
                inputs={"distance_cm": distance_cm},
                outputs={},
                warnings=[
                    (
                        "Display physical dimensions unavailable. "
                        "Please measure screen width manually."
                    )
                ]
            )
        
        return self.calculate_ppd(info.width_px, info.width_cm, distance_cm)
    
    def calculate_eccentricity(
        self,
        stimulus_x_px: float,
        stimulus_y_px: float,
        fovea_x_px: float,
        fovea_y_px: float,
        ppd: float
    ) -> CalculationResult:
        """Calculate eccentricity from fovea in degrees."""
        ecc_deg = eccentricity_degrees(
            stimulus_x_px, stimulus_y_px,
            fovea_x_px, fovea_y_px,
            ppd
        )
        
        # Visual acuity warning
        warnings = []
        if ecc_deg > 10:
            warnings.append(
                "High eccentricity (>10°): visual acuity significantly reduced"
            )
        elif ecc_deg > 5:
            warnings.append(
                "Moderate eccentricity (>5°): consider parafoveal effects"
            )
        
        return CalculationResult(
            category="spatial",
            operation="eccentricity",
            inputs={
                "stimulus_x": stimulus_x_px,
                "stimulus_y": stimulus_y_px,
                "fovea_x": fovea_x_px,
                "fovea_y": fovea_y_px,
                "ppd": ppd
            },
            outputs={
                "eccentricity_deg": ecc_deg,
                "category": "foveal" if ecc_deg < 1 else "parafoveal" if ecc_deg < 5 else "peripheral"
            },
            warnings=warnings
        )
    
    # ── Timing Calculations ─────────────────────────
    
    def calculate_frame_info(
        self,
        refresh_rate_hz: float,
        desired_duration_ms: Optional[float] = None
    ) -> CalculationResult:
        """Frame duration with frame-aligned rounding."""
        frame_dur = frame_duration_ms(refresh_rate_hz)
        
        outputs = {
            "frame_duration_ms": frame_dur,
            "refresh_rate_hz": refresh_rate_hz
        }
        warnings = []
        
        if desired_duration_ms is not None:
            frames, actual = nearest_frame_count(desired_duration_ms, refresh_rate_hz)
            outputs["requested_duration_ms"] = desired_duration_ms
            outputs["nearest_frames"] = frames
            outputs["actual_duration_ms"] = actual
            outputs["duration_error_ms"] = abs(actual - desired_duration_ms)
            
            if outputs["duration_error_ms"] > 1.0:
                warnings.append(
                    f"Duration rounded from {desired_duration_ms}ms to {actual:.2f}ms "
                    f"({frames} frames)"
                )
        
        return CalculationResult(
            category="timing",
            operation="frame_info",
            inputs={
                "refresh_rate_hz": refresh_rate_hz,
                "desired_duration_ms": desired_duration_ms
            },
            outputs=outputs,
            warnings=warnings
        )
    
    def detect_refresh_rate_and_calculate_frame_info(
        self,
        desired_duration_ms: Optional[float] = None
    ) -> CalculationResult:
        """Probe hardware refresh rate and calculate frame info."""
        info = self._display.get_primary_display()
        return self.calculate_frame_info(info.refresh_rate_hz, desired_duration_ms)
    
    def estimate_system_lag(
        self,
        vsync: bool = True,
        dual_monitor: bool = False
    ) -> CalculationResult:
        """Estimate input lag using heuristics."""
        import platform
        from typing import Literal, cast

        _plat_map: dict[str, Literal["windows", "macos", "linux", "unknown"]] = {
            "windows": "windows",
            "darwin": "macos",
            "linux": "linux",
        }
        plat = _plat_map.get(platform.system().lower(), "unknown")
        
        lag_ms = self._lag.estimate_lag_ms(
            platform=cast(Literal["windows", "macos", "linux", "unknown"], plat),
            gpu_type="nvidia",  # Default assumption
            vsync=vsync,
            dual_monitor=dual_monitor
        )
        
        suitable, recommendation = self._lag.is_suitable_for_research(lag_ms)
        
        return CalculationResult(
            category="timing",
            operation="lag_estimation",
            inputs={
                "platform": plat,
                "vsync": vsync,
                "dual_monitor": dual_monitor
            },
            outputs={
                "estimated_lag_ms": lag_ms,
                "min_jnd_ms": 16,  # Just-noticeable difference
                "suitable_for_research": suitable
            },
            warnings=[] if suitable else [recommendation]
        )
    
    def analyze_frame_drops(
        self,
        frame_timestamps_ms: list[float],
        refresh_rate_hz: float
    ) -> CalculationResult:
        """
        Analyze recorded frame timestamps for dropped frames.
        
        Args:
            frame_timestamps_ms: List of monotonic timestamps (ms) when frames drew
            refresh_rate_hz: Expected refresh rate
        
        Returns:
            CalculationResult with frame drop statistics
        """
        stats = _analyze_frame_drops(frame_timestamps_ms, refresh_rate_hz)
        
        warnings = []
        quality = stats.get("quality", "unknown")
        if quality == "poor":
            warnings.append(
                "Çok sayıda kare düşmesi tespit edildi — "
                "DWM kapatın, VSync test edin, GPU yükünü azaltın"
            )
        elif quality == "marginal":
            warnings.append(
                "Kare düşmeleri sınırda — psikofizik deneyler için "
                "uyaran sürelerini doğrulayın"
            )
        
        return CalculationResult(
            category="timing",
            operation="frame_drops",
            inputs={
                "total_samples": len(frame_timestamps_ms),
                "refresh_rate_hz": refresh_rate_hz,
            },
            outputs=stats,
            warnings=warnings,
        )
    
    # ── Lighting Calculations ────────────────────────
    
    def calculate_contrast(
        self,
        lum_max: float,
        lum_min: float,
        contrast_type: Literal["michelson", "weber"],
        lum_background: Optional[float] = None
    ) -> CalculationResult:
        """Michelson or Weber contrast with validation."""
        warnings = []
        
        if lum_max < 0 or lum_min < 0:
            warnings.append("Luminance values should be non-negative")
        
        if contrast_type == "michelson":
            value = michelson_contrast(lum_max, lum_min)
        else:
            if lum_background is None:
                lum_background = lum_min
            value = weber_contrast(lum_max, lum_background)
        
        return CalculationResult(
            category="lighting",
            operation=f"{contrast_type}_contrast",
            inputs={
                "lum_max": lum_max,
                "lum_min": lum_min,
                "lum_background": lum_background
            },
            outputs={
                "contrast": value,
                "contrast_percent": value * 100
            },
            warnings=warnings
        )
    
    def calculate_gamma_lut(
        self,
        target_luminance: list[float],
        display_gamma: float,
        bit_depth: int = 8
    ) -> CalculationResult:
        """Generate gamma-corrected lookup table."""
        lut = generate_gamma_lut(len(target_luminance), display_gamma, bit_depth)
        
        return CalculationResult(
            category="lighting",
            operation="gamma_lut",
            inputs={
                "target_levels": len(target_luminance),
                "gamma": display_gamma,
                "bit_depth": bit_depth
            },
            outputs={
                "lut_values": lut,
                "min": min(lut),
                "max": max(lut)
            }
        )
    
    def assess_ambient_suitability(
        self,
        ambient_lux: float,
        screen_max_nits: float,
        desired_contrast: float
    ) -> CalculationResult:
        """
        Check if ambient light allows desired Michelson contrast.
        Ambient light adds to black level, reducing achievable contrast.
        """
        achievable = achievable_contrast_with_ambient(
            screen_max_nits, ambient_lux
        )
        
        warnings = []
        if achievable < desired_contrast:
            warnings.append(
                f"Ambient light too high: max achievable contrast {achievable:.2%}, "
                f"need {desired_contrast:.2%}"
            )
        
        if ambient_lux > 50:
            warnings.append(
                "High ambient light may cause pupillary reflex — consider dimming room"
            )
        
        return CalculationResult(
            category="lighting",
            operation="ambient_assessment",
            inputs={
                "ambient_lux": ambient_lux,
                "screen_max_nits": screen_max_nits,
                "desired_contrast": desired_contrast
            },
            outputs={
                "achievable_contrast": achievable,
                "ambient_nits": lux_to_nits(ambient_lux),
                "suitable": achievable >= desired_contrast
            },
            warnings=warnings
        )

__all__ = ["CalculatorService", "CalculationResult"]
