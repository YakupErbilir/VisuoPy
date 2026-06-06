"""
YERB Suite — ValidatedLineEdit (Sprint 3 / C9).

Debounced (250 ms) inline validation ile QLineEdit alt sınıfı.

Kullanım
--------
::

    from utils.validated_line_edit import ValidatedLineEdit

    edit = ValidatedLineEdit(
        placeholder="Örn. 1-9999",
        validator=lambda t: ("ok", "") if t.isdigit() and 0 < int(t) < 10000
                            else ("error", "1–9999 arası tamsayı girin"),
    )
    edit.validation_changed.connect(lambda state, msg: ...)
    edit.committed.connect(lambda text: ...)    # Enter veya focusOut + ok

Durum renkleri (PALETTE tabanlı, tema değişiminde güncellenir)
--------------------------------------------------------------
- ``"ok"``    → accent_green kenarlık + hafif yeşil arka plan.
- ``"warn"``  → accent_yellow kenarlık.
- ``"error"`` → error kenarlık + hafif kırmızı arka plan.
- ``""``      → nötr (başlangıç, boş alan).

API
---
- ``set_validator(fn)``        — ``fn(text) -> (state, message)`` callable.
- ``set_hint(message, state)`` — dışarıdan ipucu metni+durumu.
- ``force_validate()``         — debounce beklemeden anında doğrula.
- ``validation_changed(state, message)`` Signal.
- ``committed(text)`` Signal   — Enter ya da focusOut + durum "ok".
- ``state`` property           — güncel durum string'i.
"""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from utils.ui_components import PALETTE, register_theme_refresh_callback

_ValidatorFn = Callable[[str], Tuple[str, str]]

_DEBOUNCE_MS = 250

def _noop_validator(text: str) -> tuple[str, str]:
    return ("ok", "") if text else ("", "")

class ValidatedLineEdit(QWidget):
    """Debounced inline validation göstergeli QLineEdit sarmalayıcı.

    ``validator`` callable ``(text) -> (state, message)`` döndürmelidir.
    ``state`` değerleri: ``"ok"`` | ``"warn"`` | ``"error"`` | ``""`` (nötr).
    """

    validation_changed = Signal(str, str)   # (state, message)
    committed = Signal(str)                  # text — durum "ok" iken Enter/focusOut

    def __init__(
        self,
        *,
        placeholder: str = "",
        validator: Optional[_ValidatorFn] = None,
        debounce_ms: int = _DEBOUNCE_MS,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._validator: _ValidatorFn = validator or _noop_validator
        self._state: str = ""
        self._message: str = ""
        self._debounce_ms = max(0, int(debounce_ms))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._edit = QLineEdit()
        self._edit.setPlaceholderText(placeholder)
        layout.addWidget(self._edit, 1)

        self._hint = QLabel()
        self._hint.setWordWrap(False)
        self._hint.hide()
        layout.addWidget(self._hint)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(self._debounce_ms)
        self._debounce.timeout.connect(self._run_validate)

        self._edit.textChanged.connect(self._on_text_changed)
        self._edit.returnPressed.connect(self._on_return_pressed)
        self._edit.editingFinished.connect(self._on_editing_finished)

        self._apply_theme()
        register_theme_refresh_callback(self._apply_theme)

    # ── Public API ───────────────────────────────────────────────────────────

    @property
    def state(self) -> str:
        """Güncel doğrulama durumu: 'ok' | 'warn' | 'error' | ''."""
        return self._state

    def text(self) -> str:
        return self._edit.text()

    def setText(self, text: str) -> None:
        self._edit.setText(text)

    def setPlaceholderText(self, text: str) -> None:
        self._edit.setPlaceholderText(text)

    def set_validator(self, fn: _ValidatorFn) -> None:
        """Validator callable'ı güncelle; mevcut metin hemen yeniden doğrulanır."""
        self._validator = fn
        self.force_validate()

    def set_hint(self, message: str, state: str = "warn") -> None:
        """Dışarıdan ipucu metni + durumu ayarla (validator sonucunu geçersiz kılar)."""
        self._state = state
        self._message = message
        self._apply_state_style()
        self.validation_changed.emit(state, message)

    def force_validate(self) -> None:
        """Debounce beklemeden anında doğrula."""
        self._debounce.stop()
        self._run_validate()

    def setEnabled(self, enabled: bool) -> None:
        self._edit.setEnabled(enabled)
        super().setEnabled(enabled)

    def setReadOnly(self, ro: bool) -> None:
        self._edit.setReadOnly(ro)

    def setMinimumWidth(self, w: int) -> None:
        self._edit.setMinimumWidth(w)

    # ── Internal ────────────────────────────────────────────────────────────

    def _on_text_changed(self, _text: str) -> None:
        self._debounce.start(self._debounce_ms)

    def _run_validate(self) -> None:
        text = self._edit.text()
        try:
            result = self._validator(text)
            if isinstance(result, (list, tuple)) and len(result) == 2:
                state, message = str(result[0]), str(result[1])
            else:
                state, message = "", ""
        except Exception:
            state, message = "error", "Validation error"

        if state not in ("ok", "warn", "error", ""):
            state = ""

        changed = (state != self._state) or (message != self._message)
        self._state = state
        self._message = message
        self._apply_state_style()
        if changed:
            self.validation_changed.emit(state, message)

    def _on_return_pressed(self) -> None:
        self._debounce.stop()
        self._run_validate()
        if self._state == "ok":
            self.committed.emit(self._edit.text())

    def _on_editing_finished(self) -> None:
        self._debounce.stop()
        self._run_validate()
        if self._state == "ok":
            self.committed.emit(self._edit.text())

    # ── Style ────────────────────────────────────────────────────────────────

    def _apply_theme(self) -> None:
        self._apply_state_style()

    def _apply_state_style(self) -> None:
        state = self._state
        message = self._message

        colors = {
            "ok":    (PALETTE.get("accent_green",  "#4ADE80"), "transparent"),
            "warn":  (PALETTE.get("accent_yellow", "#FCD34D"), "transparent"),
            "error": (PALETTE.get("error",         "#F87171"), "transparent"),
            "":      (PALETTE.get("border",        "#29324A"), "transparent"),
        }
        border_color, _bg = colors.get(state, colors[""])

        self._edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: {PALETTE.get('bg_card2', '#131327')};
                border: 1.5px solid {border_color};
                border-radius: 6px;
                padding: 8px 12px;
                color: {PALETTE.get('text_primary', '#E2E8F0')};
                font-size: 13px;
            }}
            QLineEdit:focus {{
                border-color: {PALETTE.get('accent_blue', '#38BDF8') if state == '' else border_color};
            }}
            """
        )

        hint_colors = {
            "ok":    PALETTE.get("accent_green",  "#4ADE80"),
            "warn":  PALETTE.get("accent_yellow", "#FCD34D"),
            "error": PALETTE.get("error",         "#F87171"),
            "":      PALETTE.get("text_dim",      "#64748B"),
        }
        self._hint.setStyleSheet(
            f"color:{hint_colors.get(state, hint_colors[''])};font-size:11px;"
            "background:transparent;border:none;"
        )

        if message:
            self._hint.setText(message)
            self._hint.show()
        else:
            self._hint.hide()
