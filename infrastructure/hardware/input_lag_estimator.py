"""
System input lag estimation based on OS/GPU configuration.

Heuristic-based estimation without direct hardware measurement.
Uses known OS/GPU overhead values from psychophysics literature.

References:
- Windows DWM: ~3-16ms compositor delay
- GPU driver overhead: ~1-3ms
- USB polling: ~1-8ms (keyboard/mouse)
"""
from __future__ import annotations

import sys
from typing import Literal, Optional

Platform = Literal["windows", "macos", "linux", "unknown"]
GpuType = Literal["integrated", "nvidia", "amd", "intel", "unknown"]

class InputLagEstimator:
    """
    Infrastructure: Estimate input lag without hardware sensors.
    
    Uses known OS/GPU overhead values for heuristics.
    Provides conservative (worst-case) estimates for research planning.
    """
    
    # Known latency components (in milliseconds)
    LATENCY_TABLE = {
        # OS compositor overhead
        "dwm_enabled": 8.0,       # Windows DWM (typical)
        "dwm_disabled": 1.0,      # Full-screen exclusive
        "macos_compositor": 3.0,   # macOS WindowServer
        "linux_x11": 2.0,        # X11 overhead
        "linux_wayland": 4.0,    # Wayland compositor
        
        # GPU driver overhead
        "gpu_driver_nvidia": 2.0,
        "gpu_driver_amd": 3.0,
        "gpu_driver_intel": 4.0,
        "gpu_driver_integrated": 5.0,
        
        # VSync/flip timing
        "vsync_half_frame": 8.33,  # At 60Hz, half frame wait
        "vsync_full_frame": 16.67, # At 60Hz, full frame wait
        "vsync_none": 1.0,
        
        # USB polling
        "usb_125hz": 4.0,    # 125Hz polling
        "usb_500hz": 2.0,    # 500Hz polling
        "usb_1000hz": 1.0,   # 1000Hz polling
        
        # Display processing
        "display_processing": 4.0,  # Monitor scalar processing
    }
    
    def __init__(self):
        self._platform = self._detect_platform()
        self._gpu_info = self._detect_gpu()
    
    def _detect_platform(self) -> Platform:
        """Detect operating system."""
        if sys.platform == "win32":
            return "windows"
        elif sys.platform == "darwin":
            return "macos"
        elif sys.platform.startswith("linux"):
            return "linux"
        return "unknown"
    
    def _detect_gpu(self) -> tuple[GpuType, bool]:
        """
        Detect GPU type and DWM status.
        
        Returns:
            (gpu_type, dwm_enabled)
        """
        gpu_type: GpuType = "unknown"
        dwm_enabled = True
        
        if self._platform == "windows":
            try:
                # Check for NVIDIA
                import ctypes
                nvidia_dll = ctypes.windll.LoadLibrary("nvcuda.dll")
                if nvidia_dll:
                    gpu_type = "nvidia"
            except OSError:
                pass
            
            if gpu_type == "unknown":
                try:
                    # Check for AMD
                    ctypes.windll.LoadLibrary("atiadlxx.dll")
                    gpu_type = "amd"
                except OSError:
                    pass
            
            # Check DWM status
            try:
                dwmapi = ctypes.windll.dwmapi
                dwm_enabled = ctypes.c_bool()
                dwmapi.DwmIsCompositionEnabled(ctypes.byref(dwm_enabled))
                dwm_enabled = dwm_enabled.value
            except Exception:
                dwm_enabled = True
                
        return gpu_type, dwm_enabled
    
    def estimate_lag_ms(
        self,
        platform: Optional[Platform] = None,
        gpu_type: Optional[GpuType] = None,
        dwm_enabled: bool = True,
        vsync: bool = True,
        dual_monitor: bool = False,
        high_refresh_rate: bool = False,
        usb_polling_hz: int = 125,
        refresh_rate_hz: float | None = None,
    ) -> float:
        """
        Estimate total system input lag in milliseconds.
        
        Args:
            platform: OS platform (auto-detected if None)
            gpu_type: GPU vendor (auto-detected if None)
            dwm_enabled: Windows DWM compositor enabled
            vsync: Vertical sync enabled
            dual_monitor: Multiple monitors (adds ~1-2ms)
            high_refresh_rate: 120Hz+ monitor (reduces vsync penalty)
            usb_polling_hz: USB polling rate for input device
            
        Returns:
            Estimated input lag in milliseconds (conservative/worst-case)
        """
        plat = platform or self._platform
        gpu = gpu_type or self._gpu_info[0]
        
        total_lag = 0.0
        
        # OS compositor latency
        if plat == "windows":
            if dwm_enabled:
                total_lag += self.LATENCY_TABLE["dwm_enabled"]
            else:
                total_lag += self.LATENCY_TABLE["dwm_disabled"]
        elif plat == "macos":
            total_lag += self.LATENCY_TABLE["macos_compositor"]
        elif plat == "linux":
            # Assume Wayland for conservative estimate
            total_lag += self.LATENCY_TABLE["linux_wayland"]
        
        # GPU driver overhead
        gpu_key = f"gpu_driver_{gpu}"
        if gpu_key in self.LATENCY_TABLE:
            total_lag += self.LATENCY_TABLE[gpu_key]
        else:
            total_lag += self.LATENCY_TABLE["gpu_driver_integrated"]
        
        # VSync penalty (exact half-frame delay when refresh_rate_hz is provided)
        if vsync:
            if refresh_rate_hz is not None and float(refresh_rate_hz) > 0:
                total_lag += 0.5 * (1000.0 / float(refresh_rate_hz))
            elif high_refresh_rate:
                # 120Hz = half the penalty
                total_lag += self.LATENCY_TABLE["vsync_half_frame"] / 2
            else:
                total_lag += self.LATENCY_TABLE["vsync_half_frame"]
        else:
            total_lag += self.LATENCY_TABLE["vsync_none"]
        
        # USB polling
        if usb_polling_hz >= 1000:
            total_lag += self.LATENCY_TABLE["usb_1000hz"]
        elif usb_polling_hz >= 500:
            total_lag += self.LATENCY_TABLE["usb_500hz"]
        else:
            total_lag += self.LATENCY_TABLE["usb_125hz"]
        
        # Display processing
        total_lag += self.LATENCY_TABLE["display_processing"]
        
        # Dual monitor penalty (additional frame buffer copy)
        if dual_monitor:
            total_lag += 2.0
        
        return round(total_lag, 1)
    
    def get_lag_breakdown(
        self,
        platform: Optional[Platform] = None,
        gpu_type: Optional[GpuType] = None,
        dwm_enabled: bool = True,
        vsync: bool = True,
        usb_polling_hz: int = 125
    ) -> dict[str, float]:
        """
        Get detailed breakdown of latency components.
        
        Returns:
            Dict mapping component name to latency in ms
        """
        plat = platform or self._platform
        gpu = gpu_type or self._gpu_info[0]
        
        breakdown = {}
        
        # OS
        if plat == "windows":
            breakdown["os_compositor"] = (
                self.LATENCY_TABLE["dwm_enabled"] if dwm_enabled 
                else self.LATENCY_TABLE["dwm_disabled"]
            )
        elif plat == "macos":
            breakdown["os_compositor"] = self.LATENCY_TABLE["macos_compositor"]
        else:
            breakdown["os_compositor"] = self.LATENCY_TABLE["linux_wayland"]
        
        # GPU
        gpu_key = f"gpu_driver_{gpu}"
        breakdown["gpu_driver"] = self.LATENCY_TABLE.get(
            gpu_key, self.LATENCY_TABLE["gpu_driver_integrated"]
        )
        
        # VSync
        breakdown["vsync"] = (
            self.LATENCY_TABLE["vsync_half_frame"] if vsync 
            else self.LATENCY_TABLE["vsync_none"]
        )
        
        # USB
        if usb_polling_hz >= 1000:
            breakdown["usb_polling"] = self.LATENCY_TABLE["usb_1000hz"]
        elif usb_polling_hz >= 500:
            breakdown["usb_polling"] = self.LATENCY_TABLE["usb_500hz"]
        else:
            breakdown["usb_polling"] = self.LATENCY_TABLE["usb_125hz"]
        
        # Display
        breakdown["display_processing"] = self.LATENCY_TABLE["display_processing"]
        
        return breakdown
    
    def is_suitable_for_research(self, estimated_lag_ms: float) -> tuple[bool, str]:
        """
        Check if system is suitable for psychophysics research.
        
        Args:
            estimated_lag_ms: Estimated lag from estimate_lag_ms()
            
        Returns:
            (is_suitable, recommendation_string)
        """
        if estimated_lag_ms < 15:
            return True, "Excellent for psychophysics research"
        elif estimated_lag_ms < 25:
            return True, "Acceptable for most research (consider disabling DWM)"
        elif estimated_lag_ms < 35:
            return False, "Marginal - disable vsync, use exclusive fullscreen"
        else:
            return False, "Not recommended - high latency configuration"

__all__ = ["InputLagEstimator", "Platform", "GpuType"]
