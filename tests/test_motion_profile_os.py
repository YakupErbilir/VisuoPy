"""Sprint 1 / C3 — motion_profile OS-seviyesi reduced-motion algılama testleri.

Kapsam:
  - detect_os_reduced_motion() her platformda exception fırlatmaz.
  - get_effective_motion_profile() öncelik sırası doğru çalışır.
  - Mevcut normalize_motion_profile / motion_duration davranışı bozulmamış (regresyon).
"""

from __future__ import annotations

import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from utils.motion_profile import (
    detect_os_reduced_motion,
    get_effective_motion_profile,
    motion_duration,
    normalize_motion_profile,
)

class TestNormalize(unittest.TestCase):
    def test_valid_profiles(self):
        for p in ("fast", "normal", "slow", "reduced"):
            self.assertEqual(normalize_motion_profile(p), p)

    def test_unknown_falls_back(self):
        self.assertEqual(normalize_motion_profile("turbo"), "normal")
        self.assertEqual(normalize_motion_profile(None), "normal")
        self.assertEqual(normalize_motion_profile(""), "normal")

    def test_case_insensitive(self):
        self.assertEqual(normalize_motion_profile("FAST"), "fast")
        self.assertEqual(normalize_motion_profile("Normal"), "normal")

class TestMotionDuration(unittest.TestCase):
    def test_fast_shorter(self):
        self.assertLess(motion_duration(200, "fast"), motion_duration(200, "normal"))

    def test_reduced_zero(self):
        self.assertEqual(motion_duration(500, "reduced"), 0)

    def test_animations_disabled(self):
        self.assertEqual(motion_duration(500, "normal", animations_enabled=False), 0)

    def test_minimum_ms(self):
        result = motion_duration(100, "fast", minimum_ms=80)
        self.assertGreaterEqual(result, 80)

class TestDetectOsReducedMotion(unittest.TestCase):
    """detect_os_reduced_motion() her durumda exception fırlatmamalı."""

    def test_returns_bool_on_windows_animate_on(self):
        """MinAnimate == "1" → False döner."""
        if sys.platform != "win32":
            self.skipTest("Windows-only path")
        # Gerçek registry okunur; sadece bool döndüğünü doğrula.
        result = detect_os_reduced_motion()
        self.assertIsInstance(result, bool)

    def test_windows_min_animate_0(self):
        """MinAnimate == "0" → True (animasyonlar kapalı)."""
        fake_winreg = types.ModuleType("winreg")
        fake_winreg.HKEY_CURRENT_USER = 0
        fake_winreg.KEY_READ = 1
        fake_key = MagicMock()
        fake_winreg.OpenKey = MagicMock(return_value=fake_key)
        fake_winreg.QueryValueEx = MagicMock(return_value=("0", 1))
        fake_winreg.CloseKey = MagicMock()

        with patch.dict(sys.modules, {"winreg": fake_winreg}), \
             patch.object(sys, "platform", "win32"):
            result = detect_os_reduced_motion()

        self.assertTrue(result)

    def test_windows_min_animate_1(self):
        """MinAnimate == "1" → False (animasyonlar açık)."""
        fake_winreg = types.ModuleType("winreg")
        fake_winreg.HKEY_CURRENT_USER = 0
        fake_winreg.KEY_READ = 1
        fake_key = MagicMock()
        fake_winreg.OpenKey = MagicMock(return_value=fake_key)
        fake_winreg.QueryValueEx = MagicMock(return_value=("1", 1))
        fake_winreg.CloseKey = MagicMock()

        with patch.dict(sys.modules, {"winreg": fake_winreg}), \
             patch.object(sys, "platform", "win32"):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

    def test_windows_registry_error_safe(self):
        """Registry erişim hatası → False (güvenli default)."""
        fake_winreg = types.ModuleType("winreg")
        fake_winreg.HKEY_CURRENT_USER = 0
        fake_winreg.KEY_READ = 1
        fake_winreg.OpenKey = MagicMock(side_effect=OSError("permission denied"))
        fake_winreg.CloseKey = MagicMock()

        with patch.dict(sys.modules, {"winreg": fake_winreg}), \
             patch.object(sys, "platform", "win32"):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

    def test_macos_reduce_motion_1(self):
        """macOS reduceMotion == 1 → True."""
        mock_result = MagicMock()
        mock_result.stdout = "1\n"

        with patch.object(sys, "platform", "darwin"), \
             patch("subprocess.run", return_value=mock_result):
            result = detect_os_reduced_motion()

        self.assertTrue(result)

    def test_macos_reduce_motion_0(self):
        """macOS reduceMotion == 0 → False."""
        mock_result = MagicMock()
        mock_result.stdout = "0\n"

        with patch.object(sys, "platform", "darwin"), \
             patch("subprocess.run", return_value=mock_result):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

    def test_macos_subprocess_error_safe(self):
        """macOS subprocess hatası → False."""
        with patch.object(sys, "platform", "darwin"), \
             patch("subprocess.run", side_effect=FileNotFoundError("defaults not found")):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

    def test_linux_always_false(self):
        """Linux/diğer platformlarda False döner."""
        with patch.object(sys, "platform", "linux"):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

    def test_unknown_platform_safe(self):
        """Tanınmayan platform → False, exception yok."""
        with patch.object(sys, "platform", "haiku"):
            result = detect_os_reduced_motion()

        self.assertFalse(result)

class TestGetEffectiveMotionProfile(unittest.TestCase):
    def test_os_override_true_always_reduced(self):
        """OS reduced=True → her zaman 'reduced', user_profile ne olursa olsun."""
        for p in ("fast", "normal", "slow", "reduced"):
            self.assertEqual(get_effective_motion_profile(p, os_override=True), "reduced")

    def test_os_override_false_uses_user_profile(self):
        """OS reduced=False → user_profile döner."""
        self.assertEqual(get_effective_motion_profile("fast", os_override=False), "fast")
        self.assertEqual(get_effective_motion_profile("slow", os_override=False), "slow")

    def test_os_override_none_uses_user_profile(self):
        """os_override=None → detect otomatik çağrılmaz, user_profile döner."""
        self.assertEqual(get_effective_motion_profile("normal", os_override=None), "normal")

    def test_user_profile_reduced_kept(self):
        """Kullanıcı 'reduced' seçmişse os_override=False olsa bile korunur."""
        self.assertEqual(get_effective_motion_profile("reduced", os_override=False), "reduced")

    def test_invalid_user_profile_normalized(self):
        """Geçersiz user_profile → normalize edilerek 'normal'."""
        self.assertEqual(get_effective_motion_profile("turbo", os_override=False), "normal")

    def test_os_override_true_beats_invalid(self):
        """os_override=True, geçersiz profil bile olsa 'reduced'."""
        self.assertEqual(get_effective_motion_profile("turbo", os_override=True), "reduced")

if __name__ == "__main__":
    unittest.main()
