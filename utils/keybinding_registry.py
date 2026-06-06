"""
YERB Suite — KeybindingRegistry (Sprint 3 / A7).

Uygulama genelinde kısayol kaydı ve çakışma denetimi.

Kullanım
--------
::

    from utils.keybinding_registry import KeybindingRegistry

    reg = KeybindingRegistry.instance()
    reg.register("nav_home",  "Ctrl+1", label="Ana Sayfa")
    reg.register("nav_hash",  "Ctrl+2", label="Hash")
    ...

    # Çakışma kontrolü
    conflict = reg.conflict_for("Ctrl+2", exclude_id="nav_hash")
    # → None  (çakışma yok)

    # Atama
    reg.assign("nav_home", "Ctrl+Home")
    conflict = reg.conflict_for("Ctrl+Home", exclude_id="nav_home")
    # → "nav_home" (kendi kaydı) ama exclude_id eşleştiğinden → None

API
---
- ``register(id, default, *, label)``  — kısayol tanımla.
- ``assign(id, sequence)``             — kısayolu güncelle.
- ``reset(id)``                        — varsayılana döndür.
- ``reset_all()``                      — tümünü varsayılana döndür.
- ``sequence_for(id)``                 — geçerli atanmış kısayol.
- ``conflict_for(sequence, *, exclude_id)`` — başka bir id ile çakışma varsa döndür.
- ``all_bindings()``                   — {id: (sequence, label, default)} dict.
- ``changed`` Signal                   — (id, new_sequence) — atama değişince.
- ``KeybindingRegistry.instance()``    — uygulama geneli tekil örnek.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

from PySide6.QtCore import QObject, Signal

@dataclass
class _Binding:
    id: str
    default: str
    label: str
    current: str = field(init=False)

    def __post_init__(self) -> None:
        self.current = self.default

class KeybindingRegistry(QObject):
    """Uygulama geneli kısayol kaydı — tekil örnek (singleton)."""

    changed = Signal(str, str)   # (id, new_sequence)

    _instance: Optional["KeybindingRegistry"] = None

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._bindings: Dict[str, _Binding] = {}

    @classmethod
    def instance(cls) -> "KeybindingRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── Registration ─────────────────────────────────────────────────────────

    def register(self, id: str, default: str, *, label: str = "") -> None:
        """Yeni kısayol tanımla; zaten varsa güncelleme yapılmaz."""
        if id not in self._bindings:
            self._bindings[id] = _Binding(id=id, default=default, label=label or id)

    def assign(self, id: str, sequence: str) -> bool:
        """Kısayolu güncelle.  Çakışma yoksa True döner; çakışma varsa atama
        yapılmaz ve False döner.  Boş dizge atamasına izin verilir (devre dışı)."""
        if id not in self._bindings:
            return False
        if sequence and self.conflict_for(sequence, exclude_id=id) is not None:
            return False
        self._bindings[id].current = sequence
        self.changed.emit(id, sequence)
        return True

    def force_assign(self, id: str, sequence: str) -> None:
        """Çakışma kontrolü olmadan doğrudan ata (yükleme sırasında kullanılır)."""
        if id in self._bindings:
            self._bindings[id].current = sequence
            self.changed.emit(id, sequence)

    def reset(self, id: str) -> None:
        """Kısayolu varsayılana döndür."""
        if id in self._bindings:
            b = self._bindings[id]
            b.current = b.default
            self.changed.emit(id, b.default)

    def reset_all(self) -> None:
        """Tüm kısayolları varsayılana döndür."""
        for b in self._bindings.values():
            b.current = b.default
            self.changed.emit(b.id, b.default)

    # ── Query ────────────────────────────────────────────────────────────────

    def sequence_for(self, id: str) -> str:
        """Geçerli kısayol string'i; kayıt yoksa boş string."""
        b = self._bindings.get(id)
        return b.current if b else ""

    def default_for(self, id: str) -> str:
        b = self._bindings.get(id)
        return b.default if b else ""

    def label_for(self, id: str) -> str:
        b = self._bindings.get(id)
        return b.label if b else id

    def conflict_for(self, sequence: str, *, exclude_id: str = "") -> Optional[str]:
        """``sequence`` ile çakışan başka bir id varsa döndür; yoksa None.

        ``exclude_id`` kendi kaydını kontrol dışı bırakmak için kullanılır.
        Boş sequence asla çakışma sayılmaz.
        """
        if not sequence:
            return None
        seq_norm = _normalize(sequence)
        for b in self._bindings.values():
            if b.id == exclude_id:
                continue
            if b.current and _normalize(b.current) == seq_norm:
                return b.id
        return None

    def all_bindings(self) -> Dict[str, tuple[str, str, str]]:
        """``{id: (current, label, default)}`` sözlüğü döndür."""
        return {b.id: (b.current, b.label, b.default) for b in self._bindings.values()}

    def ids(self) -> list[str]:
        return list(self._bindings.keys())

def _normalize(seq: str) -> str:
    """'ctrl+1', 'Ctrl+1', 'CTRL+1' → 'ctrl+1'."""
    return seq.strip().lower().replace(" ", "")
