"""
UI micro-interaction hiz profilleri.

OS-seviyesi 'prefers-reduced-motion' algılaması:
  Windows : HKCU\\Control Panel\\Desktop  MinAnimate == "0"
            (Windows 11 "Animasyon efektlerini göster" ayarı)
  macOS   : defaults read com.apple.universalaccess reduceMotion == 1
  Diğer   : her zaman False döner (güvenli default)

Kullanım:
  os_reduced = detect_os_reduced_motion()        # True/False
  profile    = get_effective_motion_profile(      # settings profile + OS override
      user_profile="normal", os_override=os_reduced
  )
"""

from __future__ import annotations

import logging
import subprocess
import sys

_logger = logging.getLogger(__name__)

MOTION_PROFILE_IDS = ("fast", "normal", "slow", "reduced")

_MOTION_FACTORS: dict[str, float] = {
    "fast": 0.75,
    "normal": 1.0,
    "slow": 1.35,
    "reduced": 0.0,
}

def normalize_motion_profile(value: str | None) -> str:
    """Desteklenmeyen degerleri guvenli varsayilana dondur."""
    if not value:
        return "normal"
    val = str(value).strip().lower()
    return val if val in _MOTION_FACTORS else "normal"

def motion_duration(base_ms: int, profile: str, *, animations_enabled: bool = True, minimum_ms: int = 0) -> int:
    """Baz sureyi profile gore olcekle."""
    if not animations_enabled:
        return 0
    p = normalize_motion_profile(profile)
    factor = _MOTION_FACTORS.get(p, 1.0)
    if factor <= 0.0:
        return 0
    value = int(round(max(0, int(base_ms)) * factor))
    return max(int(minimum_ms), value) if value > 0 else 0

def detect_os_reduced_motion() -> bool:
    """OS seviyesinde 'animasyonları azalt' ayarını oku.

    Returns:
        True  — OS animasyonları kapalı/azaltılmış → 'reduced' profile önerilir.
        False — OS'tan bilgi alınamadı veya animasyonlar aktif.
    """
    try:
        if sys.platform == "win32":
            import winreg  # stdlib, sadece Windows'ta mevcut
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Control Panel\Desktop",
                access=winreg.KEY_READ,
            )
            try:
                val, _ = winreg.QueryValueEx(key, "MinAnimate")
                # "0" = animasyonlar devre dışı (Accessibility → azalt)
                return str(val).strip() == "0"
            finally:
                winreg.CloseKey(key)

        elif sys.platform == "darwin":
            result = subprocess.run(
                ["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            return result.stdout.strip() == "1"

    except Exception as e:
        _logger.debug("OS reduced-motion probe failed: %s", e)

    return False

def get_effective_motion_profile(
    user_profile: str,
    *,
    os_override: bool | None = None,
) -> str:
    """Kullanıcı ayarı + OS sinyalini birleştirerek etkin profili döndür.

    Öncelik sırası:
      1. os_override=True  → her zaman "reduced"
      2. user_profile="reduced"  → "reduced"
      3. Aksi halde user_profile (normalize edilmiş)

    os_override=None verilirse detect_os_reduced_motion() otomatik çağrılmaz;
    çağıran taraf istediğinde önbelleğe alıp geçirebilir.
    """
    if os_override is True:
        return "reduced"
    return normalize_motion_profile(user_profile)
