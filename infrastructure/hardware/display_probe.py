"""
Cross-platform display hardware probing.

Windows: Win32 API + EDID via ctypes/wmi
macOS: CoreGraphics (placeholder)
Linux: xrandr / wayland-info parsing (placeholder)

[AI_AGENT_NOTE]:
- No business logic — pure data extraction
- Returns DisplayInfo dataclass
- Graceful fallback to manual entry mode
"""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import Optional

_logger = logging.getLogger(__name__)

@dataclass
class DisplayInfo:
    """
    Display hardware information container.
    
    Attributes:
        width_px: Screen resolution width in pixels
        height_px: Screen resolution height in pixels
        width_cm: Physical screen width in cm (None if EDID unavailable)
        height_cm: Physical screen height in cm (None if EDID unavailable)
        refresh_rate_hz: Current refresh rate
        gamma: Display gamma (typically 2.2)
        bit_depth: Color depth (8 or 10)
        name: Monitor model name
    """
    width_px: int
    height_px: int
    width_cm: Optional[float]
    height_cm: Optional[float]
    refresh_rate_hz: float
    gamma: float
    bit_depth: int
    name: str

class DisplayProbe:
    """
    Infrastructure: Detect display hardware capabilities.
    
    No business logic — pure data extraction.
    Cross-platform with graceful degradation.
    """
    
    def __init__(self):
        self._platform = sys.platform
    
    def get_primary_display(self) -> DisplayInfo:
        """
        Query primary monitor specifications.
        
        Returns:
            DisplayInfo with available fields populated.
            Physical dimensions may be None if EDID unavailable.
        """
        if self._platform == "win32":
            return self._get_windows_display()
        elif self._platform == "darwin":
            return self._get_macos_display()
        else:
            return self._get_linux_display()
    
    def get_all_displays(self) -> list[DisplayInfo]:
        """
        Query all connected monitors.
        
        Returns:
            List of DisplayInfo for all detected displays.
        """
        if self._platform == "win32":
            return self._get_all_windows_displays()
        elif self._platform == "darwin":
            return [self._get_macos_display()]  # Simplified
        else:
            return [self._get_linux_display()]  # Simplified
    
    def _get_windows_display(self) -> DisplayInfo:
        """Windows primary display detection via ctypes + EDID."""
        try:
            info = self._get_windows_display_ctypes()
            # Try to enrich with EDID physical dimensions
            width_cm, height_cm = self._try_windows_edid()
            if width_cm is not None and height_cm is not None:
                info.width_cm = width_cm
                info.height_cm = height_cm
            return info
        except Exception:
            # Fallback to basic info
            return DisplayInfo(
                width_px=1920,
                height_px=1080,
                width_cm=None,
                height_cm=None,
                refresh_rate_hz=60.0,
                gamma=2.2,
                bit_depth=8,
                name="Unknown (fallback)"
            )
    
    def _get_windows_display_ctypes(self) -> DisplayInfo:
        """Windows display info via ctypes (no external deps)."""
        import ctypes
        from ctypes import wintypes
        
        user32 = ctypes.windll.user32
        
        # Get primary monitor dimensions
        width_px = user32.GetSystemMetrics(0)  # SM_CXSCREEN
        height_px = user32.GetSystemMetrics(1)   # SM_CYSCREEN
        
        # Try to get device info for refresh rate
        # This is a simplified version - full EDID parsing requires WMI
        refresh_rate = 60.0  # Default
        
        # Try to use EnumDisplaySettings for refresh rate
        try:
            dm = ctypes.create_string_buffer(156)  # DEVMODE size
            dm[0:4] = ctypes.c_ubyte * 4  # dmSize
            
            # DEVMODE structure (simplified)
            class DEVMODE(ctypes.Structure):
                _fields_ = [
                    ("dmDeviceName", wintypes.BYTE * 32),
                    ("dmSpecVersion", wintypes.WORD),
                    ("dmDriverVersion", wintypes.WORD),
                    ("dmSize", wintypes.WORD),
                    ("dmDriverExtra", wintypes.WORD),
                    ("dmFields", wintypes.DWORD),
                    ("dmOrientation", ctypes.c_short),
                    ("dmPaperSize", ctypes.c_short),
                    ("dmPaperLength", ctypes.c_short),
                    ("dmPaperWidth", ctypes.c_short),
                    ("dmScale", ctypes.c_short),
                    ("dmCopies", ctypes.c_short),
                    ("dmDefaultSource", ctypes.c_short),
                    ("dmPrintQuality", ctypes.c_short),
                    ("dmColor", ctypes.c_short),
                    ("dmDuplex", ctypes.c_short),
                    ("dmYResolution", ctypes.c_short),
                    ("dmTTOption", ctypes.c_short),
                    ("dmCollate", ctypes.c_short),
                    ("dmFormName", wintypes.BYTE * 32),
                    ("dmLogPixels", wintypes.WORD),
                    ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD),
                    ("dmPelsHeight", wintypes.DWORD),
                    ("dmDisplayFlags", wintypes.DWORD),
                    ("dmDisplayFrequency", wintypes.DWORD),
                    ("dmICMMethod", wintypes.DWORD),
                    ("dmICMIntent", wintypes.DWORD),
                    ("dmMediaType", wintypes.DWORD),
                    ("dmDitherType", wintypes.DWORD),
                    ("dmReserved1", wintypes.DWORD),
                    ("dmReserved2", wintypes.DWORD),
                    ("dmPanningWidth", wintypes.DWORD),
                    ("dmPanningHeight", wintypes.DWORD),
                ]
            
            dm_struct = DEVMODE()
            dm_struct.dmSize = ctypes.sizeof(DEVMODE)
            
            result = user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm_struct))  # ENUM_CURRENT_SETTINGS = -1
            if result:
                refresh_rate = float(dm_struct.dmDisplayFrequency)
                width_px = dm_struct.dmPelsWidth
                height_px = dm_struct.dmPelsHeight
                bit_depth = dm_struct.dmBitsPerPel if dm_struct.dmBitsPerPel > 0 else 8
            else:
                bit_depth = 8
        except Exception:
            bit_depth = 8
        
        return DisplayInfo(
            width_px=width_px,
            height_px=height_px,
            width_cm=None,  # EDID requires WMI/registry parsing
            height_cm=None,
            refresh_rate_hz=refresh_rate,
            gamma=2.2,
            bit_depth=bit_depth,
            name="Primary Display (Windows)"
        )
    
    def _get_all_windows_displays(self) -> list[DisplayInfo]:
        """Get all Windows displays (simplified)."""
        primary = self._get_windows_display()
        return [primary]  # Multi-monitor requires more complex implementation
    
    def _get_macos_display(self) -> DisplayInfo:
        """
        macOS display detection via CoreGraphics.
        
        [AI_AGENT_NOTE]: Placeholder implementation.
        Full implementation requires pyobjc-framework-CoreGraphics.
        """
        # Placeholder - would use CoreGraphics in production
        return DisplayInfo(
            width_px=1920,
            height_px=1080,
            width_cm=None,
            height_cm=None,
            refresh_rate_hz=60.0,
            gamma=2.2,
            bit_depth=8,
            name="Primary Display (macOS placeholder)"
        )
    
    def _get_linux_display(self) -> DisplayInfo:
        """
        Linux display detection via xrandr or wayland-info.
        
        [AI_AGENT_NOTE]: Placeholder implementation.
        Full implementation would parse xrandr output or use D-Bus.
        """
        # Placeholder - would parse xrandr in production
        return DisplayInfo(
            width_px=1920,
            height_px=1080,
            width_cm=None,
            height_cm=None,
            refresh_rate_hz=60.0,
            gamma=2.2,
            bit_depth=8,
            name="Primary Display (Linux placeholder)"
        )
    
    def try_get_edid_dimensions(self) -> tuple[Optional[float], Optional[float]]:
        """
        Attempt to extract physical dimensions from EDID.
        
        Returns:
            (width_cm, height_cm) or (None, None) if unavailable
        """
        if self._platform == "win32":
            return self._try_windows_edid()
        return None, None
    
    def _try_windows_edid(self) -> tuple[Optional[float], Optional[float]]:
        r"""
        Try to read EDID from Windows registry.
        
        EDID is stored at:
        HKLM\SYSTEM\CurrentControlSet\Enum\DISPLAY\{monitor_id}
        
        Returns:
            (width_cm, height_cm) or (None, None)
        """
        try:
            import winreg
            
            # Open display registry key
            base_key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Enum\DISPLAY"
            )
            
            # Try to find EDID in first subkey
            try:
                monitor_id = winreg.EnumKey(base_key, 0)
                monitor_key = winreg.OpenKey(base_key, monitor_id)
                
                # Try hardware IDs
                try:
                    instance_id = winreg.EnumKey(monitor_key, 0)
                    instance_key = winreg.OpenKey(monitor_key, instance_id)
                    
                    # Try to read EDID value
                    try:
                        edid_data, _ = winreg.QueryValueEx(instance_key, "EDID")
                        if edid_data and len(edid_data) >= 128:
                            # Parse EDID bytes
                            # Physical dimensions are at bytes 21 and 22 (in cm)
                            width_cm = edid_data[21]
                            height_cm = edid_data[22]
                            
                            if width_cm > 0 and height_cm > 0:
                                return float(width_cm), float(height_cm)
                    except OSError:
                        pass
                    finally:
                        winreg.CloseKey(instance_key)
                except OSError:
                    pass
                finally:
                    winreg.CloseKey(monitor_key)
            except OSError:
                pass
            finally:
                winreg.CloseKey(base_key)
                
        except Exception as e:
            _logger.debug("EDID probe failed: %s", e)
        
        return None, None

__all__ = ["DisplayProbe", "DisplayInfo"]
