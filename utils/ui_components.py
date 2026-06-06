"""
YERB Suite UI Components - Temel UI Bileşenleri

Tema senkronu: Global QSS ``build_stylesheet()`` ile panel yerel stilleri aynı
``PALETTE`` / ``effective_palette_for_stylesheet()`` zincirinden beslenmelidir.
Yerel QSS yazarken ``stylesheet_palette_snapshot()`` kullanmak, cam kenarı ve
metin tonu ayarlarıyla tutarlılığı kolaylaştırır.
"""
import sys
import os
import re
import logging
from datetime import datetime
from enum import Enum

_logger = logging.getLogger(__name__)

from PySide6.QtCore import (
    Qt, QThread, Signal, QObject, QPropertyAnimation,
    QEasingCurve, QTimer, QSize, QRect, QEvent,
    QParallelAnimationGroup
)
from PySide6.QtGui import (
    QColor, QFont, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap, QRadialGradient,
    QFontDatabase, QCursor,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QProgressBar, QTextEdit, QFileDialog,
    QFrame, QSizePolicy, QSpacerItem, QGraphicsDropShadowEffect,
    QScrollBar, QStatusBar, QStackedWidget, QScrollArea,
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox,
    QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QAbstractItemView, QGridLayout, QSlider, QInputDialog,
    QMenu, QToolButton,
)

from .translations import tr
from .svg_icon import qicon_svg
from application.services.app_config_service import app_config
from application.services.recent_paths_service import (
    get_recent_folders,
    get_recent_folders_for_context,
    remember_folder,
    remember_folder_context,
)
from application.services.preset_service import (
    delete_preset,
    get_presets,
    save_preset,
)

# ─────────────────────────────────────────────────────────────────────────────
# FACTORY METOTLARI (Kod Tekrarını %80 Azalt)
# ─────────────────────────────────────────────────────────────────────────────

class UIFactory:
    """
    UI Bileşen Fabrikası - Tekrarlayan UI pattern'leri için merkezi üretim.
    """
    
    @staticmethod
    def create_slider_spinbox_row(parent_layout, label_text: str, 
                                   slider_range: tuple = (0, 100),
                                   spinbox_range: tuple = (0, 100),
                                   spinbox_decimals: int = 0,
                                   default_value: int = 0,
                                   suffix: str = "",
                                   tooltip: str = "") -> dict:
        """
        Slider + SpinBox + Label grubu oluştur.
        
        Returns:
            dict: {'label': QLabel, 'slider': QSlider, 'spinbox': QSpinBox/QDoubleSpinBox, 'row': QWidget}
        """
        from PySide6.QtWidgets import QHBoxLayout, QWidget, QLabel, QSlider, QSpinBox, QDoubleSpinBox
        from PySide6.QtCore import Qt
        
        row_widget = QWidget(parent_layout.parentWidget() if hasattr(parent_layout, 'parentWidget') else None)
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 4, 0, 4)
        row_layout.setSpacing(8)
        
        # Label
        label = QLabel(label_text)
        label.setStyleSheet(f"color: {PALETTE['text_primary']}; font-size: 13px;")
        if tooltip:
            label.setToolTip(tooltip)
        row_layout.addWidget(label)
        
        # Slider
        slider = QSlider(Qt.Horizontal)
        slider.setRange(slider_range[0], slider_range[1])
        slider.setValue(default_value)
        slider.setStyleSheet(_slider_stylesheet())
        row_layout.addWidget(slider, 1)
        
        # SpinBox (int veya float)
        if spinbox_decimals > 0:
            spinbox = QDoubleSpinBox()
            spinbox.setDecimals(spinbox_decimals)
            spinbox.setSingleStep(0.1 if spinbox_decimals == 1 else 0.01)
        else:
            spinbox = QSpinBox()
        
        spinbox.setRange(spinbox_range[0], spinbox_range[1])
        spinbox.setValue(default_value)
        if suffix:
            spinbox.setSuffix(f" {suffix}")
        spinbox.setStyleSheet(_spinbox_stylesheet())
        spinbox.setMinimumWidth(72)
        spinbox.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Fixed)
        row_layout.addWidget(spinbox)
        
        # İki yönlü senkronizasyon
        slider.valueChanged.connect(lambda v: spinbox.setValue(v / (10 ** spinbox_decimals) if spinbox_decimals > 0 else v))
        spinbox.valueChanged.connect(lambda v: slider.setValue(int(v * (10 ** spinbox_decimals)) if spinbox_decimals > 0 else int(v)))
        
        parent_layout.addWidget(row_widget)
        
        return {
            'label': label,
            'slider': slider,
            'spinbox': spinbox,
            'row': row_widget,
            'get_value': lambda: spinbox.value(),
            'set_value': lambda v: (slider.setValue(int(v * (10 ** spinbox_decimals)) if spinbox_decimals > 0 else int(v)), 
                                   spinbox.setValue(v))
        }
    
    @staticmethod
    def create_input_row(parent_layout, label_text: str, placeholder: str = "", 
                         is_folder: bool = False, is_file: bool = False,
                         file_filter: str = "All Files (*)", browse_tooltip: str = "") -> dict:
        """
        Input Row (Label + LineEdit + Browse Button) oluştur.
        
        Returns:
            dict: {'label': QLabel, 'lineedit': QLineEdit, 'browse_btn': QPushButton, 'row': QWidget}
        """
        from PySide6.QtWidgets import QHBoxLayout, QWidget, QLabel, QLineEdit, QPushButton
        from PySide6.QtCore import Qt
        
        row_widget = QWidget(parent_layout.parentWidget() if hasattr(parent_layout, 'parentWidget') else None)
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 4, 0, 4)
        row_layout.setSpacing(8)
        
        label = QLabel(label_text)
        label.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 13px;")
        row_layout.addWidget(label)
        
        lineedit = QLineEdit()
        lineedit.setPlaceholderText(placeholder)
        lineedit.setStyleSheet(_input_stylesheet())
        row_layout.addWidget(lineedit, 1)
        
        browse_btn = None
        if is_folder or is_file:
            browse_btn = QPushButton()
            browse_btn.setFixedSize(32, 32)
            stem = "folder" if is_folder else "file-text"
            browse_btn.setIcon(qicon_svg(stem, PALETTE["text_primary"], 18))
            browse_btn.setIconSize(QSize(18, 18))
            browse_btn.setStyleSheet(_icon_button_stylesheet())
            if browse_tooltip:
                browse_btn.setToolTip(browse_tooltip)
            
            if is_folder:
                browse_btn.clicked.connect(lambda: _browse_folder(lineedit))
            else:
                browse_btn.clicked.connect(lambda: _browse_file(lineedit, file_filter))
            
            row_layout.addWidget(browse_btn)
        
        parent_layout.addWidget(row_widget)
        
        return {
            'label': label,
            'lineedit': lineedit,
            'browse_btn': browse_btn,
            'row': row_widget,
            'text': lambda: lineedit.text(),
            'set_text': lambda t: lineedit.setText(t)
        }

# ─────────────────────────────────────────────────────────────────────────────
# STYLESHEET HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _slider_stylesheet() -> str:
    """Slider için stil şablonu"""
    return f"""
        QSlider::groove:horizontal {{
            background: {PALETTE['border']};
            height: 4px;
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: {PALETTE['accent_blue']};
            width: 16px;
            height: 16px;
            margin: -6px 0;
            border-radius: 8px;
        }}
        QSlider::sub-page:horizontal {{
            background: {PALETTE['accent_blue']};
            border-radius: 2px;
        }}
    """

def _spinbox_stylesheet() -> str:
    """SpinBox için stil şablonu"""
    return f"""
        QSpinBox, QDoubleSpinBox {{
            background: {PALETTE['bg_card2']};
            border: 1px solid {PALETTE['border']};
            border-radius: 6px;
            padding: 4px 8px;
            color: {PALETTE['text_primary']};
            font-size: 12px;
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            width: 16px;
            border: none;
            background: transparent;
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            width: 16px;
            border: none;
            background: transparent;
        }}
    """

def _input_stylesheet() -> str:
    """LineEdit için stil şablonu"""
    return f"""
        QLineEdit {{
            background: {PALETTE['bg_card2']};
            border: 1px solid {PALETTE['border']};
            border-radius: 6px;
            padding: 8px 12px;
            color: {PALETTE['text_primary']};
            font-size: 13px;
        }}
        QLineEdit:focus {{
            border-color: {PALETTE['accent_blue']};
        }}
    """

def _icon_button_stylesheet() -> str:
    """İkon buton için stil şablonu"""
    return f"""
        QPushButton {{
            background: {PALETTE['bg_card2']};
            border: 1px solid {PALETTE['border']};
            border-radius: 6px;
            font-size: 14px;
        }}
        QPushButton:hover {{
            background: {PALETTE['border']};
            border-color: {PALETTE['accent_blue']};
        }}
    """

# ─────────────────────────────────────────────────────────────────────────────
# THEME PALETTES
# ─────────────────────────────────────────────────────────────────────────────

PALETTE_DARK = {
    "bg_deep":        "#08080F",
    "bg_panel":       "#0F0F1A",
    "bg_card":        "#171726",
    "bg_card2":       "#1C1C30",
    "border":         "#252540",
    "border_active":  "#4F46E5",
    "accent_blue":    "#3B82F6",
    "accent_purple":  "#8B5CF6",
    "accent_orange":  "#F97316",
    "accent_cyan":    "#06B6D4",
    "accent_green":   "#22C55E",
    "accent_yellow":  "#EAB308",
    "accent_red":     "#EF4444",
    "nav_active_bg":  "#1E1B4B",
    "nav_active_border": "#6366F1",
    "text_primary":   "#F1F5F9",
    "text_secondary": "#94A3B8",
    "text_dim":       "#758397",
    "success":        "#22C55E",
    "warning":        "#EAB308",
    "error":          "#EF4444",
}

PALETTE_LIGHT = {
    "bg_deep":        "#F8FAFC",
    "bg_panel":       "#F1F5F9",
    "bg_card":        "#FFFFFF",
    "bg_card2":       "#E2E8F0",
    "border":         "#CBD5E1",
    "border_active":  "#4F46E5",
    "accent_blue":    "#3B82F6",
    "accent_purple":  "#8B5CF6",
    "accent_orange":  "#F97316",
    "accent_cyan":    "#06B6D4",
    "accent_green":   "#22C55E",
    "nav_active_bg":  "#E0E7FF",
    "nav_active_border": "#6366F1",
    "text_primary":   "#0F172A",
    "text_secondary": "#475569",
    "text_dim":       "#627186",
    "success":        "#16A34A",
    "warning":        "#CA8A04",
    "error":          "#DC2626",
}

# Ekstra tema paletleri
PALETTE_OCEAN = {
    "bg_deep":        "#0A1628",
    "bg_panel":       "#0F2942",
    "bg_card":        "#1A3A5C",
    "bg_card2":       "#0F2942",
    "border":         "#1E4976",
    "border_active":  "#3498DB",
    "accent_blue":    "#3498DB",
    "accent_purple":  "#9B59B6",
    "accent_orange":  "#E67E22",
    "accent_cyan":    "#1ABC9C",
    "accent_green":   "#2ECC71",
    "nav_active_bg":  "#1E4976",
    "nav_active_border": "#3498DB",
    "text_primary":   "#ECF0F1",
    "text_secondary": "#A4B0BE",
    "text_dim":       "#94A4BB",
    "success":        "#2ECC71",
    "warning":        "#F39C12",
    "error":          "#E74C3C",
}

PALETTE_FOREST = {
    "bg_deep":        "#0A1F0A",
    "bg_panel":       "#0F2E0F",
    "bg_card":        "#1A3D1A",
    "bg_card2":       "#0F2E0F",
    "border":         "#2E5A2E",
    "border_active":  "#27AE60",
    "accent_blue":    "#3498DB",
    "accent_purple":  "#9B59B6",
    "accent_orange":  "#E67E22",
    "accent_cyan":    "#1ABC9C",
    "accent_green":   "#27AE60",
    "nav_active_bg":  "#1E441E",
    "nav_active_border": "#27AE60",
    "text_primary":   "#E8F5E9",
    "text_secondary": "#A5D6A7",
    "text_dim":       "#66BB6A",
    "success":        "#27AE60",
    "warning":        "#F39C12",
    "error":          "#E74C3C",
}

PALETTE_PINK = {
    "bg_deep":        "#1F0A1F",
    "bg_panel":       "#2E152E",
    "bg_card":        "#3D203D",
    "bg_card2":       "#2E152E",
    "border":         "#5A2E5A",
    "border_active":  "#E91E63",
    "accent_blue":    "#FF6B9D",
    "accent_purple":  "#9C27B0",
    "accent_orange":  "#FF8A65",
    "accent_cyan":    "#F48FB1",
    "accent_green":   "#FF6B9D",
    "nav_active_bg":  "#4A1E4A",
    "nav_active_border": "#E91E63",
    "text_primary":   "#FCE4EC",
    "text_secondary": "#F8BBD9",
    "text_dim":       "#F48FB1",
    "success":        "#E91E63",
    "warning":        "#FF8A65",
    "error":          "#F44336",
}

PALETTE_BW = {
    "bg_deep":        "#000000",
    "bg_panel":       "#0A0A0A",
    "bg_card":        "#141414",
    "bg_card2":       "#1E1E1E",
    "border":         "#2E2E2E",
    "border_active":  "#FFFFFF",
    "accent_blue":    "#FFFFFF",
    "accent_purple":  "#CCCCCC",
    "accent_orange":  "#999999",
    "accent_cyan":    "#DDDDDD",
    "accent_green":   "#AAAAAA",
    "nav_active_bg":  "#1E1E1E",
    "nav_active_border": "#FFFFFF",
    "text_primary":   "#FFFFFF",
    "text_secondary": "#B0B0B0",
    "text_dim":       "#7E7E7E",
    "success":        "#FFFFFF",
    "warning":        "#CCCCCC",
    "error":          "#FF0000",
}

# Popüler Kod Editörü Temaları
PALETTE_DRACULA = {
    "bg_deep":        "#282A36",
    "bg_panel":       "#44475A",
    "bg_card":        "#44475A",
    "bg_card2":       "#6272A4",
    "border":         "#6272A4",
    "border_active":  "#BD93F9",
    "accent_blue":    "#8BE9FD",
    "accent_purple":  "#BD93F9",
    "accent_orange":  "#FFB86C",
    "accent_cyan":    "#8BE9FD",
    "accent_green":   "#50FA7B",
    "nav_active_bg":  "#6272A4",
    "nav_active_border": "#BD93F9",
    "text_primary":   "#F8F8F2",
    "text_secondary": "#6272A4",
    "text_dim":       "#A6B6E8",
    "success":        "#50FA7B",
    "warning":        "#FFB86C",
    "error":          "#FF5555",
}

PALETTE_NORD = {
    "bg_deep":        "#2E3440",
    "bg_panel":       "#3B4252",
    "bg_card":        "#434C5E",
    "bg_card2":       "#4C566A",
    "border":         "#4C566A",
    "border_active":  "#88C0D0",
    "accent_blue":    "#81A1C1",
    "accent_purple":  "#B48EAD",
    "accent_orange":  "#D08770",
    "accent_cyan":    "#88C0D0",
    "accent_green":   "#A3BE8C",
    "nav_active_bg":  "#4C566A",
    "nav_active_border": "#88C0D0",
    "text_primary":   "#D8DEE9",
    "text_secondary": "#81A1C1",
    "text_dim":       "#AFBCD6",
    "success":        "#A3BE8C",
    "warning":        "#EBCB8B",
    "error":          "#BF616A",
}

PALETTE_MONOKAI = {
    "bg_deep":        "#272822",
    "bg_panel":       "#3E3D32",
    "bg_card":        "#49483E",
    "bg_card2":       "#75715E",
    "border":         "#75715E",
    "border_active":  "#F92672",
    "accent_blue":    "#66D9EF",
    "accent_purple":  "#AE81FF",
    "accent_orange":  "#FD971F",
    "accent_cyan":    "#66D9EF",
    "accent_green":   "#A6E22E",
    "nav_active_bg":  "#49483E",
    "nav_active_border": "#F92672",
    "text_primary":   "#F8F8F2",
    "text_secondary": "#A59F85",
    "text_dim":       "#BBB7A4",
    "success":        "#A6E22E",
    "warning":        "#E6DB74",
    "error":          "#F92672",
}

PALETTE_SOLARIZED_DARK = {
    "bg_deep":        "#002B36",
    "bg_panel":       "#073642",
    "bg_card":        "#073642",
    "bg_card2":       "#586E75",
    "border":         "#586E75",
    "border_active":  "#268BD2",
    "accent_blue":    "#268BD2",
    "accent_purple":  "#6C71C4",
    "accent_orange":  "#CB4B16",
    "accent_cyan":    "#2AA198",
    "accent_green":   "#859900",
    "nav_active_bg":  "#586E75",
    "nav_active_border": "#268BD2",
    "text_primary":   "#EEE8D5",
    "text_secondary": "#93A1A1",
    "text_dim":       "#879DA5",
    "success":        "#859900",
    "warning":        "#B58900",
    "error":          "#DC322F",
}

PALETTE_SOLARIZED_LIGHT = {
    "bg_deep":        "#FDF6E3",
    "bg_panel":       "#EEE8D5",
    "bg_card":        "#EEE8D5",
    "bg_card2":       "#D3C8B4",
    "border":         "#93A1A1",
    "border_active":  "#268BD2",
    "accent_blue":    "#268BD2",
    "accent_purple":  "#6C71C4",
    "accent_orange":  "#CB4B16",
    "accent_cyan":    "#2AA198",
    "accent_green":   "#859900",
    "nav_active_bg":  "#D3C8B4",
    "nav_active_border": "#268BD2",
    "text_primary":   "#073642",
    "text_secondary": "#586E75",
    "text_dim":       "#5D6B6B",
    "success":        "#859900",
    "warning":        "#B58900",
    "error":          "#DC322F",
}

PALETTE_ONE_DARK = {
    "bg_deep":        "#282C34",
    "bg_panel":       "#31353F",
    "bg_card":        "#3E4451",
    "bg_card2":       "#4B5263",
    "border":         "#5C6370",
    "border_active":  "#61AFEF",
    "accent_blue":    "#61AFEF",
    "accent_purple":  "#C678DD",
    "accent_orange":  "#E5C07B",
    "accent_cyan":    "#56B6C2",
    "accent_green":   "#98C379",
    "nav_active_bg":  "#4B5263",
    "nav_active_border": "#61AFEF",
    "text_primary":   "#ABB2BF",
    "text_secondary": "#828997",
    "text_dim":       "#AAB1BE",
    "success":        "#98C379",
    "warning":        "#E5C07B",
    "error":          "#E06C75",
}

PALETTE_GRUVBOX_DARK = {
    "bg_deep":        "#282828",
    "bg_panel":       "#3C3836",
    "bg_card":        "#504945",
    "bg_card2":       "#665C54",
    "border":         "#7C6F64",
    "border_active":  "#83A598",
    "accent_blue":    "#83A598",
    "accent_purple":  "#D3869B",
    "accent_orange":  "#FE8019",
    "accent_cyan":    "#8EC07C",
    "accent_green":   "#B8BB26",
    "nav_active_bg":  "#504945",
    "nav_active_border": "#83A598",
    "text_primary":   "#EBDBB2",
    "text_secondary": "#A89984",
    "text_dim":       "#C6B7A8",
    "success":        "#B8BB26",
    "warning":        "#FABD2F",
    "error":          "#FB4934",
}

PALETTE_CATPPUCCIN = {
    "bg_deep":        "#1E1E2E",
    "bg_panel":       "#302D41",
    "bg_card":        "#414355",
    "bg_card2":       "#524B62",
    "border":         "#6E6C7E",
    "border_active":  "#89B4FA",
    "accent_blue":    "#89B4FA",
    "accent_purple":  "#CBA6F7",
    "accent_orange":  "#FAB387",
    "accent_cyan":    "#94E2D5",
    "accent_green":   "#A6E3A1",
    "nav_active_bg":  "#414355",
    "nav_active_border": "#89B4FA",
    "text_primary":   "#CDD6F4",
    "text_secondary": "#A6ADC8",
    "text_dim":       "#B2B0C2",
    "success":        "#A6E3A1",
    "warning":        "#F9E2AF",
    "error":          "#F38BA8",
}

PALETTE_TOKYO_NIGHT = {
    "bg_deep":        "#1A1B26",
    "bg_panel":       "#24283B",
    "bg_card":        "#414868",
    "bg_card2":       "#565F89",
    "border":         "#565F89",
    "border_active":  "#7AA2F7",
    "accent_blue":    "#7AA2F7",
    "accent_purple":  "#BB9AF7",
    "accent_orange":  "#FF9E64",
    "accent_cyan":    "#73DACA",
    "accent_green":   "#9ECE6A",
    "nav_active_bg":  "#414868",
    "nav_active_border": "#7AA2F7",
    "text_primary":   "#A9B1D6",
    "text_secondary": "#7882A3",
    "text_dim":       "#AEB7E1",
    "success":        "#9ECE6A",
    "warning":        "#E0AF68",
    "error":          "#F7768E",
}

PALETTE_HIGH_CONTRAST = {
    "bg_deep":        "#000000",
    "bg_panel":       "#111111",
    "bg_card":        "#222222",
    "bg_card2":       "#333333",
    "border":         "#FFFF00",
    "border_active":  "#00FF00",
    "accent_blue":    "#00FFFF",
    "accent_purple":  "#FF00FF",
    "accent_orange":  "#FFA500",
    "accent_cyan":    "#00FFFF",
    "accent_green":   "#00FF00",
    "nav_active_bg":  "#222222",
    "nav_active_border": "#00FF00",
    "text_primary":   "#FFFFFF",
    "text_secondary": "#FFFF00",
    "text_dim":       "#AAAAAA",
    "success":        "#00FF00",
    "warning":        "#FFA500",
    "error":          "#FF0000",
}

# ── Özel temalar: neon, nörobilim, beyin, psikoloji, yapay zeka ──
PALETTE_NEON_CYBER = {
    "bg_deep":        "#06060E",
    "bg_panel":       "#0D0D18",
    "bg_card":        "#12122A",
    "bg_card2":       "#1A1A3A",
    "border":         "#2D3B5C",
    "border_active":  "#00E5FF",
    "accent_blue":    "#00D4FF",
    "accent_purple":  "#D946FF",
    "accent_orange":  "#FF6B35",
    "accent_cyan":    "#00FFF0",
    "accent_green":   "#39FF14",
    "accent_yellow":  "#FFE135",
    "accent_red":     "#FF2E6D",
    "nav_active_bg":  "#1A1A3A",
    "nav_active_border": "#00E5FF",
    "text_primary":   "#E8F4FF",
    "text_secondary": "#8BA4C7",
    "text_dim":       "#6E7FA0",
    "success":        "#39FF14",
    "warning":        "#FFE135",
    "error":          "#FF2E6D",
}

PALETTE_NEON_SYNTH = {
    "bg_deep":        "#100818",
    "bg_panel":       "#1A0F24",
    "bg_card":        "#251833",
    "bg_card2":       "#301C40",
    "border":         "#5B2D8B",
    "border_active":  "#FF2D92",
    "accent_blue":    "#A855F7",
    "accent_purple":  "#E879F9",
    "accent_orange":  "#FF6B9D",
    "accent_cyan":    "#22D3EE",
    "accent_green":   "#34D399",
    "accent_yellow":  "#FBBF24",
    "accent_red":     "#FB7185",
    "nav_active_bg":  "#301C40",
    "nav_active_border": "#FF2D92",
    "text_primary":   "#FCE7F6",
    "text_secondary": "#D8B4E2",
    "text_dim":       "#A371BE",
    "success":        "#34D399",
    "warning":        "#FBBF24",
    "error":          "#FB7185",
}

PALETTE_NEURO_SYNAPSE = {
    "bg_deep":        "#0A1020",
    "bg_panel":       "#121B32",
    "bg_card":        "#1A2744",
    "bg_card2":       "#243552",
    "border":         "#3D5A80",
    "border_active":  "#48CAE4",
    "accent_blue":    "#4CC9F0",
    "accent_purple":  "#B388EB",
    "accent_orange":  "#FF9F1C",
    "accent_cyan":    "#00F5D4",
    "accent_green":   "#06FFA5",
    "accent_yellow":  "#FFD60A",
    "accent_red":     "#FF006E",
    "nav_active_bg":  "#243552",
    "nav_active_border": "#48CAE4",
    "text_primary":   "#E0E7FF",
    "text_secondary": "#8DA4C7",
    "text_dim":       "#808FAE",
    "success":        "#06FFA5",
    "warning":        "#FFD60A",
    "error":          "#FF006E",
}

PALETTE_NEURO_PLASTICITY = {
    "bg_deep":        "#0E1020",
    "bg_panel":       "#161933",
    "bg_card":        "#1E2245",
    "bg_card2":       "#262B55",
    "border":         "#4338CA",
    "border_active":  "#A78BFA",
    "accent_blue":    "#818CF8",
    "accent_purple":  "#C084FC",
    "accent_orange":  "#F472B6",
    "accent_cyan":    "#22D3EE",
    "accent_green":   "#34D399",
    "accent_yellow":  "#FCD34D",
    "accent_red":     "#F87171",
    "nav_active_bg":  "#262B55",
    "nav_active_border": "#A78BFA",
    "text_primary":   "#F1F5FF",
    "text_secondary": "#A5B4FC",
    "text_dim":       "#858C9A",
    "success":        "#34D399",
    "warning":        "#FCD34D",
    "error":          "#F87171",
}

PALETTE_BRAIN_MATTER = {
    "bg_deep":        "#1A1216",
    "bg_panel":       "#251A1F",
    "bg_card":        "#322428",
    "bg_card2":       "#3D2D32",
    "border":         "#6D4C57",
    "border_active":  "#E8B4BC",
    "accent_blue":    "#BF9ACA",
    "accent_purple":  "#C084B8",
    "accent_orange":  "#F0AB9E",
    "accent_cyan":    "#D4A5D9",
    "accent_green":   "#B5D4C4",
    "accent_yellow":  "#F5E6C8",
    "accent_red":     "#E87A8A",
    "nav_active_bg":  "#322428",
    "nav_active_border": "#E8B4BC",
    "text_primary":   "#FCEFF3",
    "text_secondary": "#D4A5AF",
    "text_dim":       "#A68791",
    "success":        "#B5D4C4",
    "warning":        "#F5E6C8",
    "error":          "#E87A8A",
}

PALETTE_BRAIN_CORTEX = {
    "bg_deep":        "#151018",
    "bg_panel":       "#1E1924",
    "bg_card":        "#282030",
    "bg_card2":       "#322A3C",
    "border":         "#5B5366",
    "border_active":  "#C4B5FD",
    "accent_blue":    "#A5B4FC",
    "accent_purple":  "#DDD6FE",
    "accent_orange":  "#FDBA74",
    "accent_cyan":    "#99F6E4",
    "accent_green":   "#86EFAC",
    "accent_yellow":  "#FDE047",
    "accent_red":     "#FB923C",
    "nav_active_bg":  "#322A3C",
    "nav_active_border": "#C4B5FD",
    "text_primary":   "#F5F3FF",
    "text_secondary": "#C4B5FD",
    "text_dim":       "#8D85A5",
    "success":        "#86EFAC",
    "warning":        "#FDE047",
    "error":          "#FB923C",
}

PALETTE_PSY_COGNITION = {
    "bg_deep":        "#0D1818",
    "bg_panel":       "#142828",
    "bg_card":        "#1C3838",
    "bg_card2":       "#244848",
    "border":         "#3D6666",
    "border_active":  "#5EEAD4",
    "accent_blue":    "#5EB8C9",
    "accent_purple":  "#94A3C8",
    "accent_orange":  "#D4A574",
    "accent_cyan":    "#5EEAD4",
    "accent_green":   "#6EE7B7",
    "accent_yellow":  "#FDE68A",
    "accent_red":     "#F87171",
    "nav_active_bg":  "#244848",
    "nav_active_border": "#5EEAD4",
    "text_primary":   "#ECFDF5",
    "text_secondary": "#99F6E4",
    "text_dim":       "#82A2A2",
    "success":        "#6EE7B7",
    "warning":        "#FDE68A",
    "error":          "#F87171",
}

PALETTE_PSY_FLOW = {
    "bg_deep":        "#141008",
    "bg_panel":       "#1C170C",
    "bg_card":        "#282018",
    "bg_card2":       "#342A1C",
    "border":         "#6B5B3D",
    "border_active":  "#FBBF24",
    "accent_blue":    "#93C5FD",
    "accent_purple":  "#C4B5FD",
    "accent_orange":  "#FDBA74",
    "accent_cyan":    "#67E8F9",
    "accent_green":   "#A7F3D0",
    "accent_yellow":  "#FBBF24",
    "accent_red":     "#FB7185",
    "nav_active_bg":  "#342A1C",
    "nav_active_border": "#FBBF24",
    "text_primary":   "#FFFBEB",
    "text_secondary": "#D4C4A8",
    "text_dim":       "#9A8B6E",
    "success":        "#A7F3D0",
    "warning":        "#FBBF24",
    "error":          "#FB7185",
}

PALETTE_AI_NEURAL = {
    "bg_deep":        "#020805",
    "bg_panel":       "#051A0F",
    "bg_card":        "#0A2818",
    "bg_card2":       "#0F3520",
    "border":         "#14532D",
    "border_active":  "#00FF88",
    "accent_blue":    "#38BDF8",
    "accent_purple":  "#A78BFA",
    "accent_orange":  "#FB923C",
    "accent_cyan":    "#22D3EE",
    "accent_green":   "#00FF41",
    "accent_yellow":  "#FACC15",
    "accent_red":     "#F43F5E",
    "nav_active_bg":  "#0F3520",
    "nav_active_border": "#00FF88",
    "text_primary":   "#ECFDF5",
    "text_secondary": "#86EFAC",
    "text_dim":       "#4ADE80",
    "success":        "#00FF41",
    "warning":        "#FACC15",
    "error":          "#F43F5E",
}

PALETTE_AI_SINGULARITY = {
    "bg_deep":        "#0A0612",
    "bg_panel":       "#120C1E",
    "bg_card":        "#1C1430",
    "bg_card2":       "#261C40",
    "border":         "#4C3D6B",
    "border_active":  "#38BDF8",
    "accent_blue":    "#38BDF8",
    "accent_purple":  "#C084FC",
    "accent_orange":  "#F472B6",
    "accent_cyan":    "#2DD4BF",
    "accent_green":   "#4ADE80",
    "accent_yellow":  "#EAB308",
    "accent_red":     "#F43F5E",
    "nav_active_bg":  "#261C40",
    "nav_active_border": "#38BDF8",
    "text_primary":   "#F0F9FF",
    "text_secondary": "#A5B4FC",
    "text_dim":       "#6F72FD",
    "success":        "#4ADE80",
    "warning":        "#EAB308",
    "error":          "#F43F5E",
}

def _with_glass_tokens(base: dict) -> dict:
    """Attach glass/acrylic design tokens without breaking old themes."""
    p = (base or {}).copy()
    p.setdefault("glass_surface_1", p.get("bg_panel", "#101522"))
    p.setdefault("glass_surface_2", p.get("bg_card", "#171c2a"))
    p.setdefault("glass_surface_3", p.get("bg_card2", "#1d2436"))
    p.setdefault("glass_border_soft", p.get("border", "#2a334a"))
    p.setdefault("glass_border_strong", p.get("border_active", p.get("accent_blue", "#4f46e5")))
    p.setdefault("glass_glow_blue", p.get("accent_blue", "#3b82f6"))
    p.setdefault("glass_glow_purple", p.get("accent_purple", "#8b5cf6"))
    p.setdefault("glass_glow_magenta", p.get("accent_orange", "#d946ef"))
    p.setdefault("glass_shadow", "rgba(2, 6, 23, 0.35)")
    p.setdefault("glass_inner_shadow", "rgba(148, 163, 184, 0.08)")
    p.setdefault("glass_text_on_surface", p.get("text_primary", "#e2e8f0"))
    p.setdefault("glass_text_muted", p.get("text_secondary", "#94a3b8"))
    return p

# Global aktif palette
PALETTE = _with_glass_tokens(PALETTE_DARK)

_THEME_PRESETS = {
    "dark": PALETTE_DARK,
    "light": PALETTE_LIGHT,
    "ocean": PALETTE_OCEAN,
    "forest": PALETTE_FOREST,
    "pink": PALETTE_PINK,
    "bw": PALETTE_BW,
    "dracula": PALETTE_DRACULA,
    "nord": PALETTE_NORD,
    "monokai": PALETTE_MONOKAI,
    "solarized_dark": PALETTE_SOLARIZED_DARK,
    "solarized_light": PALETTE_SOLARIZED_LIGHT,
    "one_dark": PALETTE_ONE_DARK,
    "gruvbox": PALETTE_GRUVBOX_DARK,
    "catppuccin": PALETTE_CATPPUCCIN,
    "tokyo_night": PALETTE_TOKYO_NIGHT,
    "high_contrast": PALETTE_HIGH_CONTRAST,
    "neon_cyber": PALETTE_NEON_CYBER,
    "neon_synth": PALETTE_NEON_SYNTH,
    "neuro_synapse": PALETTE_NEURO_SYNAPSE,
    "neuro_plasticity": PALETTE_NEURO_PLASTICITY,
    "brain_matter": PALETTE_BRAIN_MATTER,
    "brain_cortex": PALETTE_BRAIN_CORTEX,
    "psy_cognition": PALETTE_PSY_COGNITION,
    "psy_flow": PALETTE_PSY_FLOW,
    "ai_neural": PALETTE_AI_NEURAL,
    "ai_singularity": PALETTE_AI_SINGULARITY,
}
_THEME_PRESETS = {k: _with_glass_tokens(v) for k, v in _THEME_PRESETS.items()}

# Ayarlar combobox sırası — _THEME_PRESETS anahtarları ile aynı olmalı
THEME_IDS = tuple(_THEME_PRESETS.keys())

# B2 — Tema meta verileri: display adı, kategori ("standard"|"experimental"), accent hex
THEMES_META: dict[str, dict] = {
    "dark":              {"label": "Dark",              "category": "standard",     "accent": "#38BDF8"},
    "light":             {"label": "Light",             "category": "standard",     "accent": "#0284C7"},
    "ocean":             {"label": "Ocean",             "category": "standard",     "accent": "#22D3EE"},
    "forest":            {"label": "Forest",            "category": "standard",     "accent": "#4ADE80"},
    "pink":              {"label": "Pink",              "category": "standard",     "accent": "#F472B6"},
    "bw":                {"label": "B&W",               "category": "standard",     "accent": "#FFFFFF"},
    "dracula":           {"label": "Dracula",           "category": "standard",     "accent": "#BD93F9"},
    "nord":              {"label": "Nord",              "category": "standard",     "accent": "#88C0D0"},
    "monokai":           {"label": "Monokai",           "category": "standard",     "accent": "#A6E22E"},
    "solarized_dark":    {"label": "Solarized Dark",   "category": "standard",     "accent": "#268BD2"},
    "solarized_light":   {"label": "Solarized Light",  "category": "standard",     "accent": "#268BD2"},
    "one_dark":          {"label": "One Dark",          "category": "standard",     "accent": "#61AFEF"},
    "gruvbox":           {"label": "Gruvbox",           "category": "standard",     "accent": "#D79921"},
    "catppuccin":        {"label": "Catppuccin",        "category": "standard",     "accent": "#CBA6F7"},
    "tokyo_night":       {"label": "Tokyo Night",       "category": "standard",     "accent": "#7AA2F7"},
    "high_contrast":     {"label": "High Contrast",     "category": "standard",     "accent": "#FFFF00"},
    "neon_cyber":        {"label": "Neon Cyber",        "category": "experimental", "accent": "#00FFE1"},
    "neon_synth":        {"label": "Neon Synth",        "category": "experimental", "accent": "#FF00FF"},
    "neuro_synapse":     {"label": "Neuro Synapse",     "category": "experimental", "accent": "#A78BFA"},
    "neuro_plasticity":  {"label": "Neuro Plasticity",  "category": "experimental", "accent": "#F472B6"},
    "brain_matter":      {"label": "Brain Matter",      "category": "experimental", "accent": "#FB923C"},
    "brain_cortex":      {"label": "Brain Cortex",      "category": "experimental", "accent": "#34D399"},
    "psy_cognition":     {"label": "Psy Cognition",     "category": "experimental", "accent": "#818CF8"},
    "psy_flow":          {"label": "Psy Flow",          "category": "experimental", "accent": "#2DD4BF"},
    "ai_neural":         {"label": "AI Neural",         "category": "experimental", "accent": "#60A5FA"},
    "ai_singularity":    {"label": "AI Singularity",    "category": "experimental", "accent": "#E879F9"},
}

# Görünüm (ayarlardan; build_stylesheet / global QSS)
_ui_font_family = "Inter"
_ui_font_size = 13
_ui_font_bold = False
_text_tone = "default"  # default | soft | strong
_glass_mode = "soft"  # soft | strong
_glass_border_mode = "soft"  # soft | normal | off

def _css_font_family_list(primary: str) -> str:
    """Qt stylesheet için güvenli font yığını (kullanıcı seçimi + yedekler)."""
    p = (primary or "Segoe UI").strip() or "Segoe UI"
    esc = p.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{esc}", "Segoe UI", "Inter", "Arial", "Helvetica Neue", sans-serif'

def _palette_with_text_tone(base: dict, tone: str) -> dict:
    """Metin kontrastı: tema paletinin kopyası üzerinde ince ayar."""
    p = base.copy()
    if tone not in ("soft", "strong"):
        return p
    bg_panel = QColor(p["bg_panel"])
    deep = QColor(p["bg_deep"])
    dark_ui = deep.lightness() < 140

    def mix_toward(fg_hex: str, toward: QColor, amount: float) -> str:
        c = QColor(fg_hex)
        t = max(0.0, min(1.0, amount))
        return QColor(
            round(c.red() * (1 - t) + toward.red() * t),
            round(c.green() * (1 - t) + toward.green() * t),
            round(c.blue() * (1 - t) + toward.blue() * t),
        ).name(QColor.NameFormat.HexRgb)

    if tone == "soft":
        for k in ("text_primary", "text_secondary", "text_dim"):
            if k in p:
                p[k] = mix_toward(p[k], bg_panel, 0.2)
        return p

    for k in ("text_primary", "text_secondary", "text_dim"):
        if k not in p:
            continue
        c = QColor(p[k])
        if dark_ui:
            c = c.lighter(118)
        else:
            c = c.darker(118)
        p[k] = c.name(QColor.NameFormat.HexRgb)
    return p

def _palette_with_glass_mode(base: dict, mode: str) -> dict:
    """Glass yüzey kontrastını iki kademede ayarla."""
    p = base.copy()
    m = str(mode or "soft").strip().lower()
    if m not in {"soft", "strong"}:
        m = "soft"
    if m == "strong":
        p["glass_surface_1"] = p.get("bg_panel", p.get("glass_surface_1", "#101522"))
        p["glass_surface_2"] = p.get("bg_card", p.get("glass_surface_2", "#171c2a"))
        p["glass_surface_3"] = p.get("bg_card2", p.get("glass_surface_3", "#1d2436"))
        p["glass_border_soft"] = p.get("border_active", p.get("glass_border_soft", "#334155"))
        p["glass_border_strong"] = p.get("accent_blue", p.get("glass_border_strong", "#3b82f6"))
        return p
    # soft
    p["glass_surface_1"] = p.get("glass_surface_1", p.get("bg_panel", "#101522"))
    p["glass_surface_2"] = p.get("glass_surface_1", p.get("bg_panel", "#101522"))
    p["glass_surface_3"] = p.get("glass_surface_2", p.get("bg_card", "#171c2a"))
    p["glass_border_soft"] = p.get("border", p.get("glass_border_soft", "#334155"))
    p["glass_border_strong"] = p.get("border_active", p.get("glass_border_strong", "#4f46e5"))
    return p

def _palette_with_glass_border_mode(base: dict, mode: str) -> dict:
    """Glass kenarlik vurgusu: soft | normal | off."""
    p = base.copy()
    m = str(mode or "soft").strip().lower()
    if m not in {"soft", "normal", "off"}:
        m = "soft"
    if m == "off":
        p["glass_border_soft"] = "transparent"
        p["glass_border_strong"] = "transparent"
        return p
    if m == "normal":
        p["glass_border_soft"] = p.get("border_active", p.get("glass_border_soft", "#4f46e5"))
        p["glass_border_strong"] = p.get("accent_blue", p.get("glass_border_strong", "#3b82f6"))
        return p
    # soft
    p["glass_border_soft"] = p.get("border", p.get("glass_border_soft", "#334155"))
    p["glass_border_strong"] = p.get("border_active", p.get("glass_border_strong", "#4f46e5"))
    return p

def effective_palette_for_stylesheet() -> dict:
    """Aktif tema + metin tonu ile QSS'te kullanılacak renkler."""
    p = _palette_with_text_tone(PALETTE, _text_tone)
    p = _palette_with_glass_mode(p, _glass_mode)
    return _palette_with_glass_border_mode(p, _glass_border_mode)

def stylesheet_palette_snapshot() -> dict[str, str]:
    """
    Panel içi setStyleSheet dizelerinde kullanılacak güncel renkler.
    Global QSS ile aynı kaynaktır (glass/metin tonu dahil); refresh_theme
    içinde PALETTE yerine bunu tercih ederek tema sapması azaltılabilir.
    """
    return dict(effective_palette_for_stylesheet())

def rebuild_and_apply_global_stylesheet() -> str:
    """Tüm uygulama için QSS güncelle ve kayıtlı bileşenleri yenile."""
    ss = build_stylesheet()
    app = QApplication.instance()
    if app:
        app.setStyleSheet(ss)
    refresh_all_widget_themes()
    return ss

def set_theme(theme_name: str):
    """Temayı değiştirir — anahtarlar `THEME_IDS` ile aynı (ör. 'dark', 'neon_cyber', 'ai_neural')."""
    global PALETTE
    PALETTE.update(_THEME_PRESETS.get(theme_name, PALETTE_DARK))
    return rebuild_and_apply_global_stylesheet()

def set_text_tone(tone: str):
    """Metin kontrastı: default | soft | strong"""
    global _text_tone
    _text_tone = tone if tone in ("default", "soft", "strong") else "default"
    return rebuild_and_apply_global_stylesheet()

def set_glass_mode(mode: str):
    """Glass yoğunluğu: soft | strong"""
    global _glass_mode
    _glass_mode = mode if mode in ("soft", "strong") else "soft"
    return rebuild_and_apply_global_stylesheet()

def set_glass_border_mode(mode: str):
    """Glass kenarlik yogunlugu: soft | normal | off"""
    global _glass_border_mode
    _glass_border_mode = mode if mode in ("soft", "normal", "off") else "soft"
    return rebuild_and_apply_global_stylesheet()

def set_ui_typography(font_family: str, size: int, bold: bool = False):
    """Font ailesi, boyut ve kalınlık — QFont + global QSS (font-family/size)."""
    global _ui_font_family, _ui_font_size, _ui_font_bold
    _ui_font_family = (font_family or "Segoe UI").strip() or "Segoe UI"
    _ui_font_size = max(8, min(28, int(size)))
    _ui_font_bold = bool(bold)
    font = QFont(_ui_font_family, _ui_font_size)
    font.setBold(_ui_font_bold)
    app = QApplication.instance()
    if app:
        app.setFont(font)
    return rebuild_and_apply_global_stylesheet()

def apply_appearance_from_settings(settings: dict) -> None:
    """Başlangıç veya içe aktarma: tek seferde tema + metin tonu + font (bir yenileme)."""
    global PALETTE, _text_tone, _ui_font_family, _ui_font_size, _ui_font_bold, _glass_mode, _glass_border_mode
    theme_name = settings.get("theme", "dark")
    PALETTE.update(_THEME_PRESETS.get(theme_name, PALETTE_DARK))
    tt = settings.get("text_tone", "default")
    _text_tone = tt if tt in ("default", "soft", "strong") else "default"
    gm = settings.get("glass_mode", "soft")
    _glass_mode = gm if gm in ("soft", "strong") else "soft"
    gbm = settings.get("glass_border_mode", "soft")
    _glass_border_mode = gbm if gbm in ("soft", "normal", "off") else "soft"
    _ui_font_family = (settings.get("font_family") or "Inter").strip() or "Inter"
    _ui_font_size = max(8, min(28, int(settings.get("font_size", 13))))
    _ui_font_bold = bool(settings.get("font_bold", False))
    font = QFont(_ui_font_family, _ui_font_size)
    font.setBold(_ui_font_bold)
    app = QApplication.instance()
    if app:
        app.setFont(font)
    rebuild_and_apply_global_stylesheet()

def build_stylesheet() -> str:
    """Uygulama geneli CSS stil şablonu oluşturur."""
    p = effective_palette_for_stylesheet()
    ff = _css_font_family_list(_ui_font_family)
    fs = _ui_font_size
    return f"""
    /* ── Global ── */
    QWidget {{
        background-color: {p['glass_surface_1']};
        color: {p['text_primary']};
        font-family: {ff};
        font-size: {fs}px;
    }}
    /* Metin / işaret: QWidget arka planını miras alınca panel üzerinde koyu yama oluşuyordu */
    QLabel, QCheckBox, QRadioButton {{
        background-color: transparent;
    }}
    QMainWindow {{ background-color: {p['glass_surface_1']}; }}

    /* ── Glass Containers (suite-wide) ── */
    QFrame, QScrollArea, QStackedWidget, QListWidget, QTableView {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {p['glass_surface_1']},
            stop:0.55 {p['glass_surface_2']},
            stop:1 {p['glass_surface_3']});
        border: 1.5px solid {p['glass_border_soft']};
        border-radius: 10px;
    }}
    QFrame[flat="true"], QScrollArea[flat="true"] {{
        border: none;
        background: transparent;
    }}

    QPushButton:focus {{
        outline: none;
        border: 2px solid {p['accent_blue']};
    }}
    QCheckBox:focus {{
        outline: none;
    }}

    /* ── Scroll Bars ── */
    QScrollBar:vertical {{
        background: {p['glass_surface_2']};
        width: 7px; border-radius: 3px; margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border']}; border-radius: 3px; min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {p['accent_blue']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{
        background: {p['bg_panel']}; height: 7px; border-radius: 3px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p['border']}; border-radius: 3px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {p['accent_blue']}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

    /* ── Progress Bar ── */
    QProgressBar {{
        background-color: {p['glass_surface_2']};
        border: 1px solid {p['glass_border_soft']};
        border-radius: 6px;
        text-align: center;
        color: {p['text_primary']};
        font-weight: 600; font-size: 11px; height: 18px;
    }}
    QProgressBar::chunk {{
        border-radius: 5px;
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
            stop:0 {p['accent_blue']}, stop:1 {p['accent_purple']});
    }}

    /* ── Plain QPushButton (fallback for non-StyledButton) ── */
    QPushButton {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {p['glass_glow_blue']}, stop:1 {p['glass_glow_purple']});
        color: #FFFFFF;
        border: 1px solid {p['glass_border_strong']};
        border-radius: 9px;
        padding: 7px 14px;
        font-weight: 700;
    }}
    QPushButton:hover {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {p['glass_glow_purple']}, stop:1 {p['glass_glow_magenta']});
    }}
    QPushButton:disabled {{
        background: {p['glass_surface_3']};
        color: {p['text_dim']};
        border: 1px solid {p['glass_border_soft']};
    }}

    /* ── Text Edit ── */
    QTextEdit {{
        background-color: {p['glass_surface_2']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        color: {p['accent_cyan']};
        font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
        font-size: {max(11, fs - 1)}px; padding: 8px;
        selection-background-color: {p['accent_purple']};
    }}

    /* ── LineEdit ── */
    QLineEdit {{
        background: {p['glass_surface_3']}; border: 1.5px solid {p['glass_border_soft']};
        border-radius: 7px; padding: 6px 10px; color: {p['text_primary']};
        selection-background-color: {p['accent_purple']};
    }}
    QLineEdit:focus {{ border-color: {p['accent_blue']}; }}

    /* ── SpinBox / DoubleSpinBox ── */
    QSpinBox, QDoubleSpinBox {{
        background: {p['glass_surface_3']}; border: 1.5px solid {p['glass_border_soft']};
        border-radius: 7px; padding: 5px 8px; color: {p['text_primary']};
    }}
    QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {p['accent_blue']}; }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        background: {p['border']}; border-radius: 3px; width: 16px;
    }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover,
    QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
        background: {p['accent_purple']};
    }}

    /* ── ComboBox ── */
    QComboBox {{
        background: {p['glass_surface_3']}; border: 1.5px solid {p['glass_border_soft']};
        border-radius: 7px; padding: 5px 10px; color: {p['text_primary']};
        min-width: 80px;
    }}
    QComboBox:focus {{ border-color: {p['accent_blue']}; }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QComboBox::down-arrow {{
        image: none; border-left: 5px solid transparent;
        border-right: 5px solid transparent; border-top: 6px solid {p['accent_purple']};
        width: 0; height: 0; margin-right: 6px;
    }}
    QComboBox QAbstractItemView {{
        background: {p['bg_card']}; border: 1px solid {p['border']};
        border-radius: 7px; selection-background-color: {p['accent_purple']}; padding: 4px;
    }}
    QComboBox QAbstractScrollArea {{
        background: {p['bg_card']};
    }}

    /* ── CheckBox ── */
    QCheckBox {{ color: {p['text_primary']}; spacing: 8px; }}
    QCheckBox::indicator {{
        width: 17px; height: 17px; border-radius: 4px;
        border: 2px solid {p['border']}; background: {p['bg_card']};
    }}
    QCheckBox::indicator:checked {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {p['accent_blue']}, stop:1 {p['accent_purple']});
        border-color: {p['accent_blue']};
    }}
    QCheckBox::indicator:hover {{ border-color: {p['accent_blue']}; }}

    /* ── GroupBox ── */
    QGroupBox {{
        border: 1.5px solid {p['glass_border_soft']}; border-radius: 10px;
        margin-top: 36px; padding: 14px 14px 12px 14px;
        background: {p['glass_surface_2']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin; subcontrol-position: top left;
        left: 14px; top: -18px;
        padding: 4px 10px; color: {p['accent_purple']};
        font-weight: 700; font-size: 12px; background: {p['glass_surface_2']};
        border-radius: 4px; border: 1px solid {p['glass_border_soft']};
    }}

    /* ── Table ── */
    QTableWidget {{
        background: {p['glass_surface_2']}; border: 1px solid {p['glass_border_soft']};
        border-radius: 8px; gridline-color: {p['border']};
        color: {p['text_primary']}; font-size: 12px;
    }}
    QTableView {{
        gridline-color: {p['glass_border_soft']};
        alternate-background-color: {p['glass_surface_3']};
    }}
    QTableWidget::item {{ padding: 4px 8px; }}
    QTableWidget::item:selected {{
        background: {p['nav_active_bg']}; color: {p['text_primary']};
    }}
    QHeaderView::section {{
        background: {p['bg_card2']}; color: {p['text_secondary']};
        border: none; border-right: 1px solid {p['border']};
        border-bottom: 1px solid {p['border']};
        padding: 6px 8px; font-weight: 600; font-size: 11px;
    }}

    /* ── StatusBar ── */
    QStatusBar {{
        background-color: {p['bg_panel']}; color: {p['text_secondary']};
        border-top: 1px solid {p['border']}; font-size: 11px;
    }}

    /* ── ToolTip ── */
    QToolTip {{
        background-color: {p['bg_card2']}; color: {p['text_primary']};
        border: 1px solid {p['border']}; border-radius: 4px; padding: 4px 8px;
    }}

    /* ── Frame divider ── */
    QFrame#divider {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
            stop:0 {p['bg_deep']}, stop:0.3 {p['accent_blue']},
            stop:0.7 {p['accent_purple']}, stop:1 {p['bg_deep']});
        min-height: 1px; max-height: 1px; border: none;
    }}

    /* QScrollArea içeriği: viewport altındaki sarmalayıcı QWidget (editor sekmeleri vb.) */
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    /* Bölüm içi yatay satır sarmalayıcıları (layout-only QWidget): global bg_deep şeridi */
    QWidget#sectionRowShell {{
        background-color: transparent;
    }}
    """

def build_glass_panel_qss(radius: int = 14, padding: int = 10) -> str:
    """Reusable glass/acrylic panel style for QWidget/QFrame containers."""
    p = effective_palette_for_stylesheet()
    return (
        f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        f" stop:0 {p['glass_surface_1']}, stop:0.55 {p['glass_surface_2']}, stop:1 {p['glass_surface_3']});"
        f"border: 1.5px solid {p['glass_border_soft']};"
        f"border-radius: {int(radius)}px;"
        f"padding: {int(padding)}px;"
        f"color: {p['glass_text_on_surface']};"
    )

def build_glass_log_qss(radius: int = 12) -> str:
    """Acrylic-like log surface; keeps monospaced readability."""
    p = effective_palette_for_stylesheet()
    return (
        "QTextEdit {"
        f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p['glass_surface_2']}, stop:1 {p['glass_surface_1']});"
        f"border: 1.5px solid {p['glass_border_soft']};"
        f"border-radius: {int(radius)}px;"
        f"color: {p['accent_cyan']};"
        "font-family: \"Cascadia Code\", \"Consolas\", \"Courier New\", monospace;"
        "padding: 8px;"
        "}"
    )

def build_intersect_groupbox_qss(
    *,
    selector: str = "QGroupBox",
    radius: int = 12,
    margin_top: int = 18,
    title_left: int = 14,
    title_font_size: int = 12,
) -> str:
    """
    Shared "intersecting title" style:
    title badge sits on and intersects the group border.
    """
    p = effective_palette_for_stylesheet()
    return (
        f"{selector} {{"
        f"  background-color: {p.get('glass_surface_2', p.get('bg_card', '#1e293b'))};"
        f"  border: 1px solid {p.get('glass_border_soft', p.get('border', '#334155'))};"
        f"  border-radius: {int(radius)}px;"
        f"  margin-top: {int(margin_top)}px;"
        "}"
        f"{selector}::title {{"
        "  subcontrol-origin: margin;"
        "  subcontrol-position: top left;"
        f"  left: {int(title_left)}px;"
        "  margin-top: -10px;"
        "  padding: 2px 8px;"
        f"  color: {p.get('text_primary', '#E8F4FF')};"
        f"  background: {p.get('nav_active_bg', p.get('bg_panel', '#111827'))};"
        f"  border: 1px solid {p.get('nav_active_border', p.get('border', '#334155'))};"
        "  border-radius: 6px;"
        f"  font-weight: 700; font-size: {int(title_font_size)}px;"
        "}"
    )

def build_glass_button_qss(kind: str = "primary") -> str:
    """Glassmorphism-friendly gradient button QSS."""
    p = effective_palette_for_stylesheet()
    variants = {
        "primary": (p["glass_glow_blue"], p["glass_glow_purple"], "#FFFFFF"),
        "secondary": (p["glass_surface_3"], p["glass_surface_2"], p["glass_text_on_surface"]),
        "danger": (p["error"], p["accent_red"], "#FFFFFF"),
        "export": (p["accent_blue"], p["accent_cyan"], "#FFFFFF"),
    }
    c1, c2, txt = variants.get(kind, variants["primary"])
    return (
        "QPushButton {"
        f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c1}, stop:1 {c2});"
        f"color: {txt}; border: 1px solid {p['glass_border_strong']}; border-radius: 10px;"
        "padding: 8px 14px; font-weight: 700;"
        "}"
        "QPushButton:hover {"
        f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c2}, stop:1 {c1});"
        f"border: 1px solid {p.get('accent_blue', c1)};"
        "}"
    )

# ─────────────────────────────────────────────────────────────────────────────
# SHARED UTILITY WIDGETS
# ─────────────────────────────────────────────────────────────────────────────

class StyledButton(QPushButton):
    """Gradient button with animated hover/press states."""

    VARIANTS = {
        "primary": {
            "normal":  ("#4F46E5", "#7C3AED"),
            "hover":   ("#6366F1", "#8B5CF6"),
            "pressed": ("#3730A3", "#5B21B6"),
            "text":    "#FFFFFF",
        },
        "orange": {
            "normal":  ("#F97316", "#EA580C"),
            "hover":   ("#FB923C", "#F97316"),
            "pressed": ("#C2410C", "#9A3412"),
            "text":    "#FFFFFF",
        },
        "warning": {
            "normal":  ("#F97316", "#EA580C"),
            "hover":   ("#FB923C", "#F97316"),
            "pressed": ("#C2410C", "#9A3412"),
            "text":    "#FFFFFF",
        },
        "blue": {
            "normal":  ("#3B82F6", "#2563EB"),
            "hover":   ("#60A5FA", "#3B82F6"),
            "pressed": ("#1D4ED8", "#1E40AF"),
            "text":    "#FFFFFF",
        },
        "info": {
            "normal":  ("#3B82F6", "#2563EB"),
            "hover":   ("#60A5FA", "#3B82F6"),
            "pressed": ("#1D4ED8", "#1E40AF"),
            "text":    "#FFFFFF",
        },
        "success": {
            "normal":  ("#16A34A", "#15803D"),
            "hover":   ("#22C55E", "#16A34A"),
            "pressed": ("#14532D", "#166534"),
            "text":    "#FFFFFF",
        },
        "danger": {
            "normal":  ("#DC2626", "#B91C1C"),
            "hover":   ("#EF4444", "#DC2626"),
            "pressed": ("#991B1B", "#7F1D1D"),
            "text":    "#FFFFFF",
        },
        "ghost": {
            "normal":  ("#1C1C30", "#1C1C30"),
            "hover":   ("#252540", "#252540"),
            "pressed": ("#0F0F1A", "#0F0F1A"),
            "text":    "#94A3B8",
        },
        "disabled": {
            "normal":  ("#1C1C30", "#1C1C30"),
            "hover":   ("#1C1C30", "#1C1C30"),
            "pressed": ("#1C1C30", "#1C1C30"),
            "text":    "#334155",
        },
    }

    # size → (min_height, min_width, font_pt, pad_x, border_radius)
    _SIZE_MAP = {
        "xs": (24, 60,  8, 10, 6),
        "sm": (32, 80,  9, 14, 7),
        "md": (40, 100, 10, 18, 8),
        "lg": (48, 120, 11, 24, 9),
    }

    def __init__(self, text: str, variant: str = "primary", size: str = "md", parent=None):
        super().__init__(text, parent)
        self._variant = variant
        self._size = size if size in self._SIZE_MAP else "md"
        self._hover = False
        self._pressed_flag = False
        self._updating = False
        h, w, _fpt, _px, _r = self._SIZE_MAP[self._size]
        self.setMinimumHeight(h)
        self.setMinimumWidth(w)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(QFont("Segoe UI", max(1, int(_fpt)), QFont.Weight.Bold))
        self.setFlat(True)
        self._update_style()
        register_theme_refresh_callback(self._update_style)

    def setText(self, text: str):
        super().setText(text)
        self.adjustSize()

    @staticmethod
    def _safe_color(value, fallback: str) -> str:
        """Return a valid CSS color token, falling back when empty/malformed.

        Prevents 'Could not parse stylesheet' when a PALETTE entry is missing,
        empty, or not a usable color string inside a qlineargradient stop.
        """
        s = str(value or "").strip()
        if not s:
            return fallback
        low = s.lower()
        if s.startswith("#") and len(s) in (4, 5, 7, 9):
            return s
        if low.startswith(("rgb(", "rgba(", "hsl(", "hsla(", "qlineargradient")):
            return s
        # Bare named colors (e.g. "white") are accepted by Qt; allow simple words.
        if low.isalpha():
            return s
        return fallback

    def _update_style(self):
        if self._updating:
            return
        self._updating = True
        try:
            variants = dict(self.VARIANTS)
            variants["primary"] = {
                "normal": (
                    PALETTE.get("accent_blue", "#4F46E5"),
                    PALETTE.get("accent_purple", "#7C3AED"),
                ),
                "hover": (
                    PALETTE.get("accent_purple", "#6366F1"),
                    PALETTE.get("accent_magenta", "#8B5CF6"),
                ),
                "pressed": (
                    PALETTE.get("accent_blue", "#3730A3"),
                    PALETTE.get("accent_purple", "#5B21B6"),
                ),
                "text": "#FFFFFF",
            }
            variants["blue"] = {
                "normal": (
                    PALETTE.get("accent_blue", "#3B82F6"),
                    PALETTE.get("accent_purple", "#2563EB"),
                ),
                "hover": (
                    PALETTE.get("accent_cyan", "#60A5FA"),
                    PALETTE.get("accent_blue", "#3B82F6"),
                ),
                "pressed": (
                    PALETTE.get("accent_blue", "#1D4ED8"),
                    PALETTE.get("accent_purple", "#1E40AF"),
                ),
                "text": "#FFFFFF",
            }
            variants["ghost"] = {
                "normal": (
                    PALETTE.get("bg_card", "#1C1C30"),
                    PALETTE.get("bg_card", "#1C1C30"),
                ),
                "hover": (
                    PALETTE.get("bg_card2", "#252540"),
                    PALETTE.get("bg_card2", "#252540"),
                ),
                "pressed": (
                    PALETTE.get("bg_deep", "#0F0F1A"),
                    PALETTE.get("bg_deep", "#0F0F1A"),
                ),
                "text": PALETTE.get("text_secondary", "#94A3B8"),
            }
            variants["warning"] = {
                "normal": (
                    PALETTE.get("accent_orange", "#F97316"),
                    PALETTE.get("accent_orange", "#EA580C"),
                ),
                "hover": (
                    PALETTE.get("accent_orange", "#FB923C"),
                    PALETTE.get("accent_orange", "#F97316"),
                ),
                "pressed": (
                    PALETTE.get("accent_orange", "#C2410C"),
                    PALETTE.get("accent_orange", "#9A3412"),
                ),
                "text": "#FFFFFF",
            }
            variants["info"] = {
                "normal": (
                    PALETTE.get("accent_blue", "#3B82F6"),
                    PALETTE.get("accent_blue", "#2563EB"),
                ),
                "hover": (
                    PALETTE.get("accent_cyan", "#60A5FA"),
                    PALETTE.get("accent_blue", "#3B82F6"),
                ),
                "pressed": (
                    PALETTE.get("accent_blue", "#1D4ED8"),
                    PALETTE.get("accent_blue", "#1E40AF"),
                ),
                "text": "#FFFFFF",
            }
            variants["success"] = {
                "normal": (
                    PALETTE.get("accent_green", "#16A34A"),
                    PALETTE.get("accent_green", "#15803D"),
                ),
                "hover": (
                    PALETTE.get("accent_green", "#22C55E"),
                    PALETTE.get("accent_green", "#16A34A"),
                ),
                "pressed": (
                    PALETTE.get("accent_green", "#14532D"),
                    PALETTE.get("accent_green", "#166534"),
                ),
                "text": "#FFFFFF",
            }
            variants["danger"] = {
                "normal": (
                    PALETTE.get("error", "#DC2626"),
                    PALETTE.get("error", "#B91C1C"),
                ),
                "hover": (
                    PALETTE.get("error", "#EF4444"),
                    PALETTE.get("error", "#DC2626"),
                ),
                "pressed": (
                    PALETTE.get("error", "#991B1B"),
                    PALETTE.get("error", "#7F1D1D"),
                ),
                "text": "#FFFFFF",
            }
            variants["disabled"] = {
                "normal": (
                    PALETTE.get("bg_card", "#1C1C30"),
                    PALETTE.get("bg_card", "#1C1C30"),
                ),
                "hover": (
                    PALETTE.get("bg_card", "#1C1C30"),
                    PALETTE.get("bg_card", "#1C1C30"),
                ),
                "pressed": (
                    PALETTE.get("bg_card", "#1C1C30"),
                    PALETTE.get("bg_card", "#1C1C30"),
                ),
                "text": PALETTE.get("text_dim", "#334155"),
            }
            v = variants.get(self._variant, variants["primary"])
            if not self.isEnabled():
                v = variants["disabled"]
            if self._pressed_flag:
                c1, c2 = v["pressed"]
            elif self._hover:
                c1, c2 = v["hover"]
            else:
                c1, c2 = v["normal"]
            txt = v["text"]
            c1 = self._safe_color(c1, "#4F46E5")
            c2 = self._safe_color(c2, "#7C3AED")
            txt = self._safe_color(txt, "#FFFFFF")
            _h, _w, fpt, px, radius = self._SIZE_MAP.get(self._size, self._SIZE_MAP["md"])
            fpt = max(1, int(fpt))
            self.setStyleSheet(f"""
                QPushButton {{
                    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                        stop:0 {c1}, stop:1 {c2});
                    color: {txt}; border: none; border-radius: {radius}px;
                    padding: 0 {px}px;
                    font-family: "Segoe UI", "Inter", sans-serif;
                    font-size: {fpt}pt; font-weight: bold;
                }}
            """)
        finally:
            self._updating = False

    def enterEvent(self, e):  self._hover = True;  self._update_style(); super().enterEvent(e)
    def leaveEvent(self, e):  self._hover = False; self._update_style(); super().leaveEvent(e)
    def mousePressEvent(self, e):   self._pressed_flag = True;  self._update_style(); super().mousePressEvent(e)
    def mouseReleaseEvent(self, e): self._pressed_flag = False; self._update_style(); super().mouseReleaseEvent(e)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.EnabledChange:
            self._update_style()
        super().changeEvent(event)

    def set_variant(self, variant: str):
        self._variant = variant
        self._update_style()

class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("divider")
        self.setFrameShape(QFrame.Shape.HLine)

class LogPanel(QTextEdit):
    """Read-only styled log panel with color-coded levels."""

    # [AI_AGENT_NOTE]: Master log entegrasyonu için sinyal
    message_sent = Signal(str, str)

    COLORS = {"info": "#94A3B8", "ok": "#4ADE80", "warn": "#FCD34D", "err": "#F87171"}
    PREFIX  = {"ok": "✔", "warn": "⚠", "err": "✘", "info": "›"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMinimumHeight(140)
        self._apply_theme()
        register_theme_refresh_callback(self._apply_theme)

    def _apply_theme(self) -> None:
        self.setStyleSheet(build_glass_log_qss())

    def append_log(self, msg: str, level: str = "info"):
        ts    = datetime.now().strftime("%H:%M:%S")
        color = self.COLORS.get(level, "#94A3B8")
        prefix = self.PREFIX.get(level, "›")
        html = (f'<span style="color:#475569;">[{ts}]</span> '
                f'<span style="color:{color};">{prefix} {msg}</span>')
        self.append(html)
        sb = self.verticalScrollBar()
        sb.setValue(sb.maximum())
        # [AI_AGENT_NOTE]: Master log'a mesaj gönder
        self.message_sent.emit(msg, level)

    def clear_log(self):
        self.clear()

class MetricCard(QFrame):
    def __init__(self, label: str, accent: str, parent=None):
        super().__init__(parent)
        self._accent = accent
        self.setObjectName("card")
        self.setMinimumWidth(110)
        self.setStyleSheet(f"""
            QFrame#card {{
                background: {PALETTE['bg_card']};
                border: 1px solid {PALETTE['border']};
                border-radius: 10px;
            }}
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)

        self._lbl = QLabel(label)
        self._lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:9px;font-weight:700;"
            "letter-spacing:1px;background:transparent;border:none;"
        )
        self._val = QLabel("—")
        self._val.setStyleSheet(
            f"color:{accent};font-size:17px;font-weight:700;"
            "background:transparent;border:none;"
        )
        lay.addWidget(self._lbl)
        lay.addWidget(self._val)

        # D5: Elevation token ile shadow — __init__'te card seviyesi, hover'da yükselir.
        from utils.design_tokens import Elevation, apply_shadow  # lazy: Qt kurulduktan sonra
        apply_shadow(self, Elevation.card)

    def setLabel(self, label: str):
        """MetricCard etiketini güncelle; shadow effect dokunulmaz."""
        self._lbl.setText(label)

    def update_accent(self, accent: str) -> None:
        """Tema değişiminde renk güncelle (effect yeniden yaratılmaz)."""
        self._accent = accent

    def enterEvent(self, event) -> None:
        from utils.design_tokens import Elevation, apply_shadow
        from PySide6.QtGui import QEnterEvent
        apply_shadow(self, Elevation.hover)
        if isinstance(event, QEnterEvent):
            super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        from utils.design_tokens import Elevation, apply_shadow
        apply_shadow(self, Elevation.card)
        super().leaveEvent(event)

    def set_value(self, v: str): self._val.setText(v)
    def reset(self):             self._val.setText("—")

class InputRow(QWidget):
    """
    A self-contained input row: label + QLineEdit + browse button.
    """
    def __init__(self, label: str, placeholder: str,
                 is_folder: bool = True,
                 ext_filter: str = "Tum Dosyalar (*.*)",
                 parent=None):
        super().__init__(parent)
        self._tool_context = "global"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(10)

        _lbl_base = (label or "").rstrip().rstrip(":").strip()
        self._lbl = QLabel(f"{_lbl_base}:")
        self._lbl.setMinimumWidth(118)
        self._lbl.setMaximumWidth(175)
        self._lbl.setAlignment(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self._lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;"
            "background:transparent;border:none;")

        self._edit = QLineEdit()
        self._edit.setPlaceholderText(placeholder)

        self._is_folder = is_folder
        btn_label = "Klasör…" if is_folder else "Dosya…"
        self._btn = StyledButton(btn_label, "ghost")
        self._btn.setMinimumWidth(86)
        self._btn.setMinimumHeight(36)
        stem = "folder" if is_folder else "file-text"
        self._btn.setIcon(qicon_svg(stem, PALETTE["text_primary"], 18))
        self._btn.setIconSize(QSize(18, 18))

        if is_folder:
            self._btn.clicked.connect(lambda: _browse_folder(self._edit))
        else:
            self._btn.clicked.connect(
                lambda: _browse_file(self._edit, ext_filter))

        lay.addWidget(self._lbl)
        lay.addWidget(self._edit, 1)

        self._recent_btn = None
        self._recent_menu = None
        if is_folder:
            self._recent_menu = QMenu(self)
            self._recent_btn = QToolButton(self)
            self._recent_btn.setObjectName("inputRowRecent")
            self._recent_btn.setIcon(qicon_svg("folder-open", PALETTE["text_secondary"], 18))
            self._recent_btn.setIconSize(QSize(18, 18))
            self._recent_btn.setToolTip(tr("folder_recent_tooltip"))
            self._recent_btn.setAccessibleName(tr("folder_recent_tooltip"))
            self._recent_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self._recent_btn.setAutoRaise(True)
            self._recent_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self._recent_btn.setMenu(self._recent_menu)
            self._recent_btn.setMinimumSize(36, 36)
            self._recent_menu.aboutToShow.connect(self._populate_recent_folder_menu)
            self._recent_menu.triggered.connect(self._on_recent_folder_picked)
            lay.addWidget(self._recent_btn)

        lay.addWidget(self._btn)

    def _populate_recent_folder_menu(self) -> None:
        if not self._recent_menu:
            return
        self._recent_menu.clear()
        paths = get_recent_folders_for_context(tool_key=self._tool_context) or get_recent_folders()
        if not paths:
            act = self._recent_menu.addAction(tr("folder_recent_empty"))
            act.setEnabled(False)
            return
        for p in paths:
            act = self._recent_menu.addAction(p)
            act.setData(p)

    def _on_recent_folder_picked(self, act):
        p = act.data()
        if not p or not isinstance(p, str):
            return
        self._edit.setText(p)
        remember_folder_context(p, tool_key=self._tool_context)
        app_config().set_last_folder(p)

    def text(self) -> str:             return self._edit.text()
    def setText(self, t: str):         self._edit.setText(t)
    def setPlaceholderText(self, t):   self._edit.setPlaceholderText(t)
    def placeholderText(self) -> str:  return self._edit.placeholderText()
    def setLabel(self, t: str):
        base = (t or "").rstrip().rstrip(":").strip()
        self._lbl.setText(f"{base}:")

    def line_edit(self) -> QLineEdit:
        """Satır içi `QLineEdit` (sinyal bağlamak için; dışarıdan `_edit` kullanmayın)."""
        return self._edit

    def set_context_tool(self, tool_key: str) -> None:
        self._tool_context = str(tool_key or "global").strip().lower() or "global"

def folder_row(parent_layout, label: str, placeholder: str) -> "InputRow":
    """Add an InputRow (folder browse) to parent_layout; return the InputRow."""
    row = InputRow(label, placeholder, is_folder=True)
    parent_layout.addWidget(row)
    return row

def file_row(parent_layout, label: str, placeholder: str,
             exts: str = None) -> "InputRow":
    """Add an InputRow (file browse) to parent_layout; return the InputRow."""
    if exts is None:
        exts = f"{tr('profile_all_files').split('(')[0].strip()} (*.png *.jpg *.jpeg *.bmp *.tiff *.webp)"
    row = InputRow(label, placeholder, is_folder=False, ext_filter=exts)
    parent_layout.addWidget(row)
    return row

def _browse_folder(edit: QLineEdit):
    """Klasör seçme dialogu - app_config() üzerinden son klasör (QSettings yerine JSON)"""
    config = app_config()
    start_dir = edit.text() or config.get_last_folder()
    d = QFileDialog.getExistingDirectory(None, tr("select_folder"), start_dir)
    if d:
        edit.setText(d)
        config.set_last_folder(d)
        remember_folder_context(d)

def _browse_file(edit: QLineEdit, exts: str):
    """Dosya seçme dialogu - app_config() üzerinden son klasör"""
    config = app_config()
    start_dir = edit.text() or config.get_last_folder()
    f, _ = QFileDialog.getOpenFileName(None, tr("select_file"), start_dir, exts)
    if f:
        edit.setText(f)
        config.set_last_folder(os.path.dirname(f))

class SectionGroup(QGroupBox):
    """
    Drop-in replacement for QGroupBox that renders its title as an overlaid
    QLabel instead of relying on Qt's CSS ::title mechanism.
    """
    _BORDER_Y = 20   # default anchor; overridden from current stylesheet margin-top

    def __init__(self, title: str, parent=None):
        super().__init__("", parent)

        self._title_lbl = QLabel(title, self)
        self._title_lbl.setStyleSheet(
            f"color: {PALETTE.get('text_primary', '#E8F4FF')}; font-weight: 700; font-size: 12px; "
            f"background: {PALETTE.get('nav_active_bg', PALETTE.get('bg_card', '#12122A'))}; "
            f"border: 1px solid {PALETTE.get('nav_active_border', PALETTE.get('border', '#29324A'))}; "
            "border-radius: 6px; padding: 3px 10px;"
        )
        self._title_lbl.adjustSize()
        self._reposition()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition()

    def showEvent(self, event):
        super().showEvent(event)
        self._reposition()

    def _reposition(self):
        self._title_lbl.adjustSize()
        h = self._title_lbl.height()
        border_y = self._border_y_from_stylesheet()
        y = border_y - h // 2 - 1
        self._title_lbl.move(14, max(0, y))
        self._title_lbl.raise_()

    def _border_y_from_stylesheet(self) -> int:
        """
        Try to read ``margin-top`` from current group stylesheet so the title
        badge intersects the border consistently across panels.
        """
        ss = self.styleSheet() or ""
        m = re.search(r"margin-top\s*:\s*(\d+)px", ss, re.IGNORECASE)
        if not m:
            return self._BORDER_Y
        try:
            return max(10, int(m.group(1)))
        except Exception:
            return self._BORDER_Y

    def setTitle(self, title: str):
        """QGroupBox setTitle override - QLabel üzerinden başlığı güncelle"""
        self._title_lbl.setText(title)
        self._reposition()

    def setStyleSheet(self, style: str) -> None:
        """Keep badge position in sync when panel sets groupbox QSS."""
        super().setStyleSheet(style)
        self._reposition()

    def refresh_chrome_palette(self) -> None:
        """Tema / PALETTE değişince başlık rozet stilini güncelle."""
        self._title_lbl.setStyleSheet(
            f"color: {PALETTE.get('text_primary', '#E8F4FF')}; font-weight: 700; font-size: 12px; "
            f"background: {PALETTE.get('nav_active_bg', PALETTE.get('bg_card', '#12122A'))}; "
            f"border: 1px solid {PALETTE.get('nav_active_border', PALETTE.get('border', '#29324A'))}; "
            "border-radius: 6px; padding: 3px 10px;"
        )
        self._reposition()

# ─────────────────────────────────────────────────────────────────────────────
# PRESET BLOCK
# ─────────────────────────────────────────────────────────────────────────────

class PresetBlock(QHBoxLayout):
    """Reusable preset save/load bar for tool panels."""

    def __init__(self, tool_key: str, getter_fn, setter_fn, parent=None):
        super().__init__(parent)
        self._tool   = tool_key
        self._getter = getter_fn
        self._setter = setter_fn
        self.setSpacing(8)

        self._combo = QComboBox()
        self._combo.setMinimumWidth(140)
        self._combo.addItem(tr("preset_new"))
        self.addWidget(self._combo)

        self._btn_save = StyledButton(tr("preset_save"), "primary")
        self._btn_save.setMinimumWidth(90)
        self._btn_save.clicked.connect(self._on_save)
        self.addWidget(self._btn_save)

        self._btn_load = StyledButton(tr("preset_load"), "ghost")
        self._btn_load.setMinimumWidth(90)
        self._btn_load.clicked.connect(self._on_load)
        self.addWidget(self._btn_load)

        self._btn_del = StyledButton(tr("preset_delete"), "danger")
        self._btn_del.setMinimumWidth(70)
        self._btn_del.clicked.connect(self._on_delete)
        self.addWidget(self._btn_del)

        self.addStretch()
        self._refresh_list()
        self._sync_preset_icons()
        register_theme_refresh_callback(self._sync_preset_icons)

    def _sync_preset_icons(self) -> None:
        """SVG ikonlar (Kaydet / Yükle / Sil); tema ile renk güncellenir."""
        self._btn_save.setIcon(qicon_svg("save", "#FFFFFF", 18))
        self._btn_save.setIconSize(QSize(18, 18))
        self._btn_load.setIcon(qicon_svg("folder-open", PALETTE["text_secondary"], 18))
        self._btn_load.setIconSize(QSize(18, 18))
        self._btn_del.setIcon(qicon_svg("trash-2", "#FFFFFF", 18))
        self._btn_del.setIconSize(QSize(18, 18))

    def _refresh_list(self):
        self._combo.clear()
        self._combo.addItem(tr("preset_new"))
        presets = get_presets(self._tool)
        for name in presets.keys():
            self._combo.addItem(name)

    def _on_save(self):
        from PySide6.QtWidgets import QInputDialog
        params = self._getter()
        presets = get_presets(self._tool)
        current = self._combo.currentText()
        blank = tr("preset_new")
        if current and current != blank and current in presets:
            save_preset(self._tool, current, params)
            self._refresh_list()
            idx = self._combo.findText(current)
            if idx >= 0:
                self._combo.setCurrentIndex(idx)
            return
        name, ok = QInputDialog.getText(None, tr("preset_save_dialog_title"), tr("preset_name_label"))
        if not ok or not name.strip():
            return
        save_preset(self._tool, name.strip(), params)
        self._refresh_list()
        self._combo.setCurrentText(name.strip())

    def refresh_labels(self):
        """Dil değişikliğinde etiketleri yenile"""
        # Combo ilk item'ı yenile
        current_text = self._combo.currentText()
        self._combo.blockSignals(True)
        self._combo.clear()
        self._combo.addItem(tr("preset_new"))
        # Mevcut preset listesini yeniden yükle
        presets = get_presets(self._tool)
        for name in presets.keys():
            self._combo.addItem(name)
        # Önceki seçimi geri yükle (eğer listede varsa)
        idx = self._combo.findText(current_text)
        if idx >= 0:
            self._combo.setCurrentIndex(idx)
        self._combo.blockSignals(False)
        # Buton metinlerini yenile
        self._btn_save.setText(tr("preset_save"))
        self._btn_load.setText(tr("preset_load"))
        self._btn_del.setText(tr("preset_delete"))
        self._sync_preset_icons()

    def _on_load(self):
        name = self._combo.currentText()
        if name == tr("preset_new"):
            return
        params = get_presets(self._tool).get(name)
        if params:
            self._setter(params)

    def _on_delete(self):
        name = self._combo.currentText()
        if name == tr("preset_new"):
            return
        delete_preset(self._tool, name)
        self._refresh_list()

# ─────────────────────────────────────────────────────────────────────────────
# MODE TOGGLE (BATCH/SINGLE)
# ─────────────────────────────────────────────────────────────────────────────

class BatchSingleMode:
    """ModeToggle / durum çubuğu için batch (0) vs single (1) — ``workers.file_mode.FileMode`` ile karışmaması için ayrı isim."""

    BATCH = 0
    SINGLE = 1

class ModeToggle(QWidget):
    """Sliding pill toggle: Coklu ↔ Tekli"""
    mode_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        from utils.translations import tr, register_language_change_callback
        
        self._mode = BatchSingleMode.BATCH
        self.setMinimumSize(260, 44)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self._container = QFrame()
        self._container.setMinimumSize(260, 44)
        self._container.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Fixed)
        self._container.setStyleSheet(f"""
            QFrame {{
                background: {PALETTE['bg_card']};
                border: 1.5px solid {PALETTE['border']};
                border-radius: 22px;
            }}
        """)
        c_lay = QHBoxLayout(self._container)
        c_lay.setContentsMargins(4, 4, 4, 4)
        c_lay.setSpacing(0)

        self._batch_btn  = self._make_pill_btn(True)
        self._switch_btn = QPushButton()
        self._switch_btn.setFixedSize(34, 34)
        self._switch_btn.setIcon(qicon_svg("arrow-left-right", "#FFFFFF", 18))
        self._switch_btn.setIconSize(QSize(18, 18))
        self._switch_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #08b6ff, stop:1 #466aff);
                border: none; border-radius: 17px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #3b82f6, stop:1 #60a5fa);
            }}
        """)
        self._switch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._single_btn = self._make_pill_btn(False)

        c_lay.addWidget(self._batch_btn,  1)
        c_lay.addWidget(self._switch_btn)
        c_lay.addWidget(self._single_btn, 1)
        lay.addWidget(self._container)

        self._batch_btn.clicked.connect(lambda: self._set_mode(BatchSingleMode.BATCH))
        self._switch_btn.clicked.connect(self._toggle)
        self._single_btn.clicked.connect(lambda: self._set_mode(BatchSingleMode.SINGLE))
        self._refresh_labels()
        
        # Dil değişikliğinde etiketleri yenile
        register_language_change_callback(self._refresh_texts)

    def _make_pill_btn(self, is_batch: bool) -> QPushButton:
        from utils.translations import tr
        btn = QPushButton(tr("mode_batch") if is_batch else tr("mode_single"))
        btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none;
                color: {PALETTE['text_secondary']};
                font-size: 11px; font-weight: 600;
                border-radius: 17px;
            }}
            QPushButton:hover {{ color: {PALETTE['text_primary']}; }}
        """)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _toggle(self):
        new_mode = (
            BatchSingleMode.SINGLE if self._mode == BatchSingleMode.BATCH else BatchSingleMode.BATCH
        )
        self._set_mode(new_mode)

    def _set_mode(self, mode: int):
        self._mode = mode
        self._refresh_labels()
        self.mode_changed.emit(mode)

    def _refresh_labels(self):
        active_style = f"""
            QPushButton {{
                background: {PALETTE['nav_active_bg']};
                border: none; color: {PALETTE['text_primary']};
                font-size: 11px; font-weight: 700; border-radius: 17px;
            }}
        """
        inactive_style = f"""
            QPushButton {{
                background: transparent; border: none;
                color: {PALETTE['text_secondary']};
                font-size: 11px; font-weight: 600; border-radius: 17px;
            }}
            QPushButton:hover {{ color: {PALETTE['text_primary']}; }}
        """
        if self._mode == BatchSingleMode.BATCH:
            self._batch_btn.setStyleSheet(active_style)
            self._single_btn.setStyleSheet(inactive_style)
        else:
            self._single_btn.setStyleSheet(active_style)
            self._batch_btn.setStyleSheet(inactive_style)
        self._batch_btn.style().polish(self._batch_btn)
        self._single_btn.style().polish(self._single_btn)
        self._batch_btn.update()
        self._single_btn.update()
        self._update_pill_icons()

    def _update_pill_icons(self) -> None:
        b_on = self._mode == BatchSingleMode.BATCH
        col_b = PALETTE["text_primary"] if b_on else PALETTE["text_secondary"]
        col_s = PALETTE["text_secondary"] if b_on else PALETTE["text_primary"]
        self._batch_btn.setIcon(qicon_svg("folder-open", col_b, 18))
        self._batch_btn.setIconSize(QSize(18, 18))
        self._single_btn.setIcon(qicon_svg("file-text", col_s, 18))
        self._single_btn.setIconSize(QSize(18, 18))

    def current_mode(self) -> int:
        return self._mode

    def _refresh_texts(self):
        """Dil değişikliğinde buton metinlerini yenile"""
        from utils.translations import tr
        self._batch_btn.setText(tr("mode_batch"))
        self._single_btn.setText(tr("mode_single"))
        self._update_pill_icons()

    def refresh_theme(self):
        """Tema değişikliğinde stili yenile"""
        # Container stilini güncelle
        self._container.setStyleSheet(f"""
            QFrame {{
                background: {PALETTE['bg_card']};
                border: 1.5px solid {PALETTE['border']};
                border-radius: 22px;
            }}
        """)
        # Switch butonu stilini güncelle
        self._switch_btn.setIcon(qicon_svg("arrow-left-right", "#FFFFFF", 18))
        self._switch_btn.setIconSize(QSize(18, 18))
        self._switch_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #08b6ff, stop:1 #466aff);
                border: none; border-radius: 17px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #3b82f6, stop:1 #60a5fa);
            }}
        """)
        # Pill butonları güncelle
        self._refresh_labels()

# ═════════════════════════════════════════════════════════════════════════════
# THEME REFRESH CALLBACK
# ═════════════════════════════════════════════════════════════════════════════

_theme_refresh_callbacks = []

def register_theme_refresh_callback(callback):
    """Tema değişikliğinde çağrılacak fonksiyon kaydet"""
    _theme_refresh_callbacks.append(callback)

def refresh_all_widget_themes():
    """Tüm kayıtlı widget'ların temasını yenile"""
    for callback in _theme_refresh_callbacks:
        try:
            callback()
        except Exception as e:
            _logger.warning("Theme refresh callback failed: %s", e)

# ═════════════════════════════════════════════════════════════════════════════
# LINKED SLIDER SPINBOX  (Sprint 2 / D6)
# ═════════════════════════════════════════════════════════════════════════════

class LinkedSliderSpinBox(QWidget):
    """Etiket + yatay kaydırıcı + spinbox — iki yönlü senkronize kanonik widget.

    ``create_slider_spinbox_row`` statik yardımcısının bağımsız, yeniden
    kullanılabilir QWidget karşılığıdır.  Panel kodu artık bu sınıfı
    doğrudan örnekleyebilir:

    ::

        slider = LinkedSliderSpinBox(
            label="Luminance",
            slider_range=(0, 200),
            decimals=1,          # float mod: 0.0 – 20.0
            suffix="%",
        )
        slider.set_value(100)
        print(slider.value())    # → 10.0  (slider 100 / 10^1)
        slider.value_changed.connect(self._on_lum_changed)

    Parametreler
    ------------
    label        : Sol taraftaki etiket metni.
    slider_range : (min, max) — kaydırıcı int aralığı.
    decimals     : 0 → QSpinBox (int), >0 → QDoubleSpinBox (float).
                   Dahili çarpan = 10**decimals.
    default      : Başlangıç değeri (spinbox biriminde).
    suffix       : Spinbox son eki (örn. "%", "px").
    label_width  : Etiket minimum genişliği (px, varsayılan 120).
    spinbox_width: SpinBox minimum genişliği (px, varsayılan 72).

    Sinyal
    ------
    value_changed(float) : Her değer değişiminde yayılır.
    """

    value_changed = Signal(float)

    def __init__(
        self,
        label: str = "",
        *,
        slider_range: tuple[int, int] = (0, 100),
        decimals: int = 0,
        default: float = 0.0,
        suffix: str = "",
        label_width: int = 120,
        spinbox_width: int = 72,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._decimals = max(0, int(decimals))
        self._factor = 10 ** self._decimals
        self._blocking = False

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(8)

        self._lbl = QLabel(label)
        self._lbl.setMinimumWidth(label_width)
        self._lbl.setStyleSheet(
            f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;"
            "background:transparent;border:none;"
        )
        row.addWidget(self._lbl)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(slider_range[0], slider_range[1])
        self._slider.setStyleSheet(_slider_stylesheet())
        row.addWidget(self._slider, 1)

        if self._decimals > 0:
            self._spin: QSpinBox | QDoubleSpinBox = QDoubleSpinBox()
            self._spin.setDecimals(self._decimals)
            spin_min = slider_range[0] / self._factor
            spin_max = slider_range[1] / self._factor
            self._spin.setSingleStep(10 ** (-self._decimals))
        else:
            self._spin = QSpinBox()
            spin_min = slider_range[0]
            spin_max = slider_range[1]
            self._spin.setSingleStep(1)

        self._spin.setRange(spin_min, spin_max)
        if suffix:
            self._spin.setSuffix(f" {suffix}")
        self._spin.setMinimumWidth(spinbox_width)
        self._spin.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding,
            QSizePolicy.Policy.Fixed,
        )
        self._spin.setStyleSheet(_spinbox_stylesheet())
        row.addWidget(self._spin)

        self._slider.valueChanged.connect(self._on_slider)
        self._spin.valueChanged.connect(self._on_spin)

        self.set_value(default)

    # ── Sync ────────────────────────────────────────────────────────────────

    def _on_slider(self, slider_val: int) -> None:
        if self._blocking:
            return
        self._blocking = True
        try:
            spin_val = slider_val / self._factor if self._decimals > 0 else slider_val
            self._spin.setValue(spin_val)
            self.value_changed.emit(float(spin_val))
        finally:
            self._blocking = False

    def _on_spin(self, spin_val) -> None:
        if self._blocking:
            return
        self._blocking = True
        try:
            slider_val = int(round(float(spin_val) * self._factor))
            self._slider.setValue(slider_val)
            self.value_changed.emit(float(spin_val))
        finally:
            self._blocking = False

    # ── Public API ──────────────────────────────────────────────────────────

    def value(self) -> float:
        """Geçerli spinbox değerini döndür (float; decimals=0 ise tam sayı)."""
        return float(self._spin.value())

    def set_value(self, v: float) -> None:
        """Kaydırıcı + spinbox'ı programatik olarak ayarla (sinyal tetiklemez)."""
        self._blocking = True
        try:
            spin_val = round(float(v), self._decimals)
            slider_val = int(round(spin_val * self._factor))
            self._spin.setValue(spin_val if self._decimals > 0 else int(spin_val))
            self._slider.setValue(slider_val)
        finally:
            self._blocking = False

    def set_label(self, text: str) -> None:
        """Etiket metnini güncelle (dil değişikliği)."""
        self._lbl.setText(text)

    def set_enabled(self, enabled: bool) -> None:
        """Kaydırıcı + spinbox + etiket erişilebilirliğini toplu ayarla."""
        self._slider.setEnabled(enabled)
        self._spin.setEnabled(enabled)
        self._lbl.setEnabled(enabled)

    def apply_theme(self) -> None:
        """Tema değişiminde QSS yenile."""
        self._lbl.setStyleSheet(
            f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;"
            "background:transparent;border:none;"
        )
        self._slider.setStyleSheet(_slider_stylesheet())
        self._spin.setStyleSheet(_spinbox_stylesheet())

# ═════════════════════════════════════════════════════════════════════════════
# PANEL PROTOCOL + PANEL SHELL  (Sprint 2 / B3 + A4)
# ═════════════════════════════════════════════════════════════════════════════

try:
    from typing import Protocol, runtime_checkable
except ImportError:  # Python < 3.8 (teorik; proje 3.10+)
    Protocol = object  # type: ignore[assignment,misc]
    def runtime_checkable(cls):  # type: ignore[misc]
        return cls

@runtime_checkable
class PanelProtocol(Protocol):
    """Her panel widget'ının uyması gereken sözleşme (Sprint 2 / A4).

    Zorunlu metotlar:
        _apply_theme()  — tema değişiminde renk/QSS yenile.
        _apply_motion() — motion_profile değişimde animasyon sürelerini yenile.
        _setup_a11y()   — accessibleName + description + tab order.

    Varsayılan ``pass`` gövdeler ``PanelShell`` tarafından sağlanır.
    Doğrudan ``QWidget`` alt sınıflarında bu üç metot override edilmelidir.
    """

    def _apply_theme(self) -> None: ...
    def _apply_motion(self) -> None: ...
    def _setup_a11y(self) -> None: ...

class PanelShell(QWidget):
    """B3 / Sprint 2 — Kanonik panel iskeleti.

    Her panel bu sınıfı miras alırsa:
    - Başlık çubuğu (opsiyonel, ``show_title=True``).
    - İç ``QScrollArea`` (opsiyonel, ``scroll=True``).
    - Tema callback otomatik kaydı (``register_theme_refresh_callback``).
    - ``_apply_theme()``, ``_apply_motion()``, ``_setup_a11y()`` varsayılan
      implementasyonlar — alt sınıf override etmezse sessizce geçer.

    Kullanım::

        class MyPanel(PanelShell):
            def __init__(self):
                super().__init__(title="My Panel", scroll=True)
                # self.content_layout'a widget ekle:
                self.content_layout.addWidget(...)

            def _apply_theme(self):
                # Tema değişiminde QSS yenile
                ...

    Notlar:
        - ``scroll=False`` ise ``content_layout`` doğrudan shell layout'tur.
        - ``show_title=False`` ise başlık satırı oluşturulmaz (küçük sub-paneller için).
        - Tema callback bu sınıf içinde otomatik kaydedilir; sınıf yok edilince
          callback listesinden temizlenmez — uzun ömürlü paneller için önemli değil.
    """

    def __init__(
        self,
        *,
        title: str = "",
        scroll: bool = True,
        show_title: bool = True,
        show_log: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._panel_title = title

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._outer_layout = outer

        if show_title and title:
            self._title_lbl = QLabel(title)
            self._title_lbl.setStyleSheet(
                f"font-size:15px;font-weight:700;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};"
                "background:transparent;border:none;"
                "padding:12px 16px 4px 16px;"
            )
            outer.addWidget(self._title_lbl)
        else:
            self._title_lbl = None

        if scroll:
            self._scroll = QScrollArea()
            self._scroll.setWidgetResizable(True)
            self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            self._scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")

            self._scroll_content = QWidget()
            self._scroll_content.setStyleSheet("background:transparent;")
            self.content_layout = QVBoxLayout(self._scroll_content)
            self.content_layout.setContentsMargins(16, 8, 16, 16)
            self.content_layout.setSpacing(12)

            self._scroll.setWidget(self._scroll_content)
            outer.addWidget(self._scroll)
        else:
            self._scroll = None
            self._scroll_content = None
            self.content_layout = QVBoxLayout()
            self.content_layout.setContentsMargins(16, 8, 16, 16)
            self.content_layout.setSpacing(12)
            outer.addLayout(self.content_layout)

        # B5 — Per-panel log (opsiyonel)
        if show_log:
            self.panel_log: LogPanel | None = LogPanel()
            self.panel_log.setMaximumHeight(100)
            self.panel_log.setMinimumHeight(60)
            outer.addWidget(self.panel_log)
        else:
            self.panel_log = None

        register_theme_refresh_callback(self._apply_theme)

    # ── PanelProtocol zorunlu metotlar (varsayılan: pass) ────────────────────

    def _apply_theme(self) -> None:
        """Tema değişiminde QSS/renk yenile. Alt sınıf override etmeli."""
        if self._title_lbl is not None:
            self._title_lbl.setStyleSheet(
                f"font-size:15px;font-weight:700;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};"
                "background:transparent;border:none;"
                "padding:12px 16px 4px 16px;"
            )

    def _apply_motion(self) -> None:
        """motion_profile değişimde animasyon sürelerini yenile. Alt sınıf override edebilir."""

    def _setup_a11y(self) -> None:
        """accessibleName + description + tab order. Alt sınıf override etmeli."""
        if self._panel_title:
            self.setAccessibleName(self._panel_title)

    def set_panel_title(self, title: str) -> None:
        """Başlık metnini güncelle (dil değişikliği için)."""
        self._panel_title = title
        if self._title_lbl is not None:
            self._title_lbl.setText(title)
        self.setAccessibleName(title)

    def toggle_panel_log(self, visible: bool | None = None) -> None:
        """B5 — Panel logu göster/gizle. ``visible=None`` → toggle."""
        created = False
        if self.panel_log is None:
            self.panel_log = LogPanel()
            self.panel_log.setMaximumHeight(100)
            self.panel_log.setMinimumHeight(60)
            self._outer_layout.addWidget(self.panel_log)
            created = True
        if visible is None:
            visible = not self.panel_log.isVisible() if not created else True
        self.panel_log.setVisible(visible)

    def log(self, msg: str, level: str = "info") -> None:
        """B5 — panel_log varsa append_log çağır; yoksa sessiz geç."""
        if self.panel_log is not None:
            self.panel_log.append_log(msg, level)

    def add_widget(self, widget, stretch: int = 0) -> None:
        """content_layout'a widget ekle (stretch'i son olarak korur)."""
        if self.content_layout.count() > 0:
            last = self.content_layout.itemAt(self.content_layout.count() - 1)
            if last and last.spacerItem():
                self.content_layout.removeItem(last)
        self.content_layout.addWidget(widget)
        if stretch:
            self.content_layout.addStretch(stretch)
        else:
            self.content_layout.addStretch(1)

    def add_layout(self, layout) -> None:
        """content_layout'a alt layout ekle."""
        if self.content_layout.count() > 0:
            last = self.content_layout.itemAt(self.content_layout.count() - 1)
            if last and last.spacerItem():
                self.content_layout.removeItem(last)
        self.content_layout.addLayout(layout)
        self.content_layout.addStretch(1)

# ═════════════════════════════════════════════════════════════════════════════
# EXPORTS
# ═════════════════════════════════════════════════════════════════════════════

__all__ = [
    'PALETTE', 'PALETTE_DARK', 'PALETTE_LIGHT', 'set_theme', 'build_stylesheet',
    'set_text_tone', 'set_ui_typography', 'apply_appearance_from_settings',
    'set_glass_mode', 'set_glass_border_mode', 'effective_palette_for_stylesheet',
    'rebuild_and_apply_global_stylesheet',
    'build_glass_panel_qss', 'build_glass_button_qss', 'build_glass_log_qss',
    'build_intersect_groupbox_qss',
    'THEME_IDS', 'THEMES_META',
    'StyledButton', 'Divider', 'LogPanel', 'MetricCard', 'InputRow',
    'folder_row', 'file_row', 'SectionGroup', 'ModeToggle', 'BatchSingleMode',
    'register_theme_refresh_callback', 'refresh_all_widget_themes',
    'PanelProtocol', 'PanelShell',
    'LinkedSliderSpinBox',
]
