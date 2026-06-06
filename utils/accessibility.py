"""
YERB Suite — Erişilebilirlik (Accessibility) yardımcıları.

Amaç
----
WCAG 2.2 AA + Qt 6 erişilebilirlik API'sinin birlikte kullanımını
standart hale getirmek; her panel/bileşende tek tip ``_setup_a11y()``
çağrısını mümkün kılmak.

Kullanım
--------
::

    from utils.accessibility import apply_a11y, set_tab_order, A11yRole

    # Tek widget:
    apply_a11y(self._start_btn, name="Analizi Başlat",
               description="Seçili klasördeki görüntüleri analiz eder.")

    # Tab traversal sırası:
    set_tab_order(self, [self._input_row, self._start_btn, self._cancel_btn])

    # Boş ad uyarısı (dev mode):
    from utils.accessibility import audit_accessible_names
    audit_accessible_names(panel_widget, panel_name="AnalyzerPanel")

Kural
-----
- ``name``   → ``setAccessibleName``  : kısa, eylem veya nesne odaklı.
  Örn. "Başlat", "Kaynak klasör", "Hash algoritması".
- ``description`` → ``setAccessibleDescription`` : uzun açıklama (screen reader).
  Boş geçilebilir; önemsiz tekrar eylemler için atla.
- ``role``   → Qt'de doğrudan role atama QAccessible::Role int'i gerektirir;
  bu modül yalnızca adlandırma + açıklama yönetimiyle sınırlıdır.
  Özel rol gereken durumlarda ``widget.setProperty("accessibleRole", role_int)``
  kullan (Qt belgesine bak).

Dev-mode uyarı modu
-------------------
``YERB_A11Y_AUDIT=1`` ortam değişkeni varsa ``audit_accessible_names``
her çağrısında ``accessibleName`` boş olan düğme/giriş widget'larını
``logging.warning`` ile raporlar.
"""

from __future__ import annotations

import logging
import os
from typing import Sequence

_log = logging.getLogger(__name__)

_AUDIT_ENV = "YERB_A11Y_AUDIT"

# ─────────────────────────────────────────────────────────────────────────────
# Rol sabitleri (okunabilir isimler — ileride genişletilebilir)
# ─────────────────────────────────────────────────────────────────────────────

class A11yRole:
    """Qt QAccessible::Role için okunabilir sabitler (int değerleri Qt kaynaklı).

    Yalnızca yaygın kullanılan roller tanımlanmıştır.
    Tam liste: https://doc.qt.io/qt-6/qaccessible.html#Role-enum
    """
    BUTTON       = 0x2B
    CHECK_BOX    = 0x2C
    COMBO_BOX    = 0x2E
    EDIT_BOX     = 0x2F
    LABEL        = 0x1D
    LIST         = 0x21
    LIST_ITEM    = 0x22
    MENU_ITEM    = 0x0C
    PROGRESS_BAR = 0x30
    SLIDER       = 0x33
    SPIN_BOX     = 0x34
    TABLE        = 0x35
    TOOL_BAR     = 0x16
    TOOL_TIP     = 0x18
    TREE         = 0x23
    WINDOW       = 0x09

# ─────────────────────────────────────────────────────────────────────────────
# Temel yardımcılar
# ─────────────────────────────────────────────────────────────────────────────

def apply_a11y(
    widget,
    *,
    name: str,
    description: str = "",
    role: int | None = None,
) -> None:
    """Widget'a erişilebilir ad + açıklama (+ isteğe bağlı rol) ata.

    Args:
        widget:      Herhangi bir QWidget alt sınıfı.
        name:        Kısa, eylem odaklı etiket (``setAccessibleName``).
                     Boş geçilmemelidir — düğme, giriş ve başlıklar için zorunlu.
        description: Uzun açıklama (``setAccessibleDescription``). Opsiyonel.
        role:        ``A11yRole`` sabit değerlerinden biri. Atanırsa
                     ``widget.setProperty("accessibleRole", role)`` çağrılır.
    """
    if name:
        widget.setAccessibleName(name)
    if description:
        widget.setAccessibleDescription(description)
    if role is not None:
        widget.setProperty("accessibleRole", role)

def apply_a11y_label_for(label_widget, target_widget) -> None:
    """QLabel'ı hedef input widget'ına ``setBuddy`` ile bağla.

    Screen reader'lar (JAWS, NVDA) ``setBuddy`` bağlantısını okuyarak
    label metnini input'un adı olarak sunar. Qt'de ``QLabel.setBuddy``
    zaten bu amaçla mevcuttur; bu yardımcı standart çağrıyı sarmalar.
    """
    try:
        label_widget.setBuddy(target_widget)
    except AttributeError:
        pass

def set_tab_order(parent_widget, ordered_widgets: Sequence) -> None:
    """Widget listesini verilen sıraya göre tab traversal zinciri oluştur.

    Args:
        parent_widget:    Panelin kendisi veya ortak üst widget (yalnızca
                          referans amaçlı; Qt set_tab_order doğrudan
                          widget çiftleri alır).
        ordered_widgets:  Sekme sırasında geçilecek widget'lar (liste/tuple).

    Notlar:
        - Gizli veya devre dışı widget'lar listeye dahil edilmemelidir;
          Qt onları traversal'den otomatik atlar.
        - ``QWidget.setTabOrder(a, b)`` çağrısı statik metottur;
          ``parent_widget`` parametresi yalnızca bağlam netliği içindir.
    """
    try:
        from PySide6.QtWidgets import QWidget
        widgets = [w for w in ordered_widgets if w is not None]
        for i in range(len(widgets) - 1):
            QWidget.setTabOrder(widgets[i], widgets[i + 1])
    except Exception as exc:
        _log.debug("set_tab_order: %s", exc)

# ─────────────────────────────────────────────────────────────────────────────
# Dev-mode audit
# ─────────────────────────────────────────────────────────────────────────────

_AUDIT_WIDGET_TYPES: tuple[str, ...] = (
    "QPushButton", "QToolButton", "QLineEdit", "QComboBox",
    "QCheckBox", "QRadioButton", "QSpinBox", "QDoubleSpinBox",
    "QSlider", "QTabBar",
)

def audit_accessible_names(
    root_widget,
    *,
    panel_name: str = "",
    log_level: int = logging.WARNING,
) -> list[str]:
    """``root_widget`` ağacındaki tüm interaktif widget'ları tara.

    ``accessibleName()`` boş olanları loglar ve liste olarak döndürür.
    Sadece ``YERB_A11Y_AUDIT=1`` ortam değişkeni aktifken veya
    ``force=True`` ile çalışır.

    Returns:
        Boş accessibleName'e sahip widget'ların repr listesi.
    """
    if not os.environ.get(_AUDIT_ENV):
        return []

    missing: list[str] = []
    try:
        for child in root_widget.findChildren(type(root_widget).__mro__[-2]):
            _check_child(child, panel_name, missing, log_level)
    except Exception as exc:
        _log.debug("audit_accessible_names mro scan error: %s", exc)

    try:
        from PySide6.QtWidgets import QWidget
        for child in root_widget.findChildren(QWidget):
            _check_child(child, panel_name, missing, log_level)
    except Exception as exc:
        _log.debug("audit_accessible_names scan error: %s", exc)

    return missing

def _check_child(
    child,
    panel_name: str,
    missing: list[str],
    log_level: int,
) -> None:
    type_name = type(child).__name__
    if type_name not in _AUDIT_WIDGET_TYPES:
        return
    name = child.accessibleName() if hasattr(child, "accessibleName") else ""
    if not name.strip():
        entry = f"{panel_name}::{type_name}(objectName={child.objectName()!r})"
        missing.append(entry)
        _log.log(log_level, "A11Y MISSING accessibleName: %s", entry)

# ─────────────────────────────────────────────────────────────────────────────
# Toplu yardımcı: bir dict'ten toplu apply_a11y
# ─────────────────────────────────────────────────────────────────────────────

def bulk_apply_a11y(mapping: dict) -> None:
    """Widget → (name, description) eşlemesini toplu uygula.

    Args:
        mapping: ``{widget: (name, description)}`` veya
                 ``{widget: name}`` formatında dict.

    Örnek::

        bulk_apply_a11y({
            self._start_btn:  ("Analizi Başlat", "Seçili klasörü analiz eder."),
            self._cancel_btn: ("İptal Et", ""),
            self._out_row:    "Çıktı klasörü",
        })
    """
    for widget, value in mapping.items():
        if widget is None:
            continue
        if isinstance(value, str):
            apply_a11y(widget, name=value)
        else:
            name = value[0] if len(value) > 0 else ""
            desc = value[1] if len(value) > 1 else ""
            apply_a11y(widget, name=name, description=desc)
