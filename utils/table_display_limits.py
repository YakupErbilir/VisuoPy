"""
QTableWidget doldururken görünen satır üst sınırı — çok büyük listelerde UI donmasını azaltır.
Dışa aktarma / iş mantığı tam veri üzerinden devam eder; yalnızca tablo görünümü kısaltılır.
"""
from __future__ import annotations

from application.services.settings_service import get_settings

DEFAULT_TABLE_DISPLAY_ROW_CAP = 5000

# Geriye uyumluluk (sabit import eden modüller)
TABLE_DISPLAY_ROW_CAP = DEFAULT_TABLE_DISPLAY_ROW_CAP

def get_table_display_row_cap() -> int:
    """Ayarlar `table_display_row_cap` veya varsayılan; 500–50_000 aralığında."""
    raw = get_settings().get("table_display_row_cap")
    if raw is None:
        return DEFAULT_TABLE_DISPLAY_ROW_CAP
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_TABLE_DISPLAY_ROW_CAP
    return max(500, min(50_000, v))
