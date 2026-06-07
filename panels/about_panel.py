"""Hakkında (About) paneli — kapsamlı bilgi, teknolojiler, lisanslar."""

from __future__ import annotations

import importlib.metadata as importlib_metadata
import logging
from pathlib import Path
import platform
import sys

_logger = logging.getLogger(__name__)

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from utils.translations import get_language, register_language_change_callback, tr
from utils.ui_components import PALETTE, register_theme_refresh_callback

_APP_VERSION = "1.0"
_COPYRIGHT_YEAR = "2025-2026"
_DEVELOPER = "Yakup Erbilir"
_EMAIL = "yakuperbilir@gmail.com"
_GITHUB = "https://github.com/yakuperbilir"

def _resolve_library_version(dist_name: str, module_name: str) -> str:
    try:
        return importlib_metadata.version(dist_name)
    except Exception:
        pass
    try:
        mod = __import__(module_name)
        return getattr(mod, "__version__", "?")
    except Exception as e:
        _logger.debug("Version lookup failed for %s: %s", module_name, e)
        return "?"

class _GradientTitle(QWidget):
    """Gradient renkli başlık widget'ı."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._text = text
        self._font = QFont()
        self._font.setPixelSize(26)
        self._font.setWeight(QFont.Weight.ExtraBold)
        self._font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        self.setFixedHeight(36)

    def setText(self, text: str) -> None:
        self._text = text
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self._font)
        fm = painter.fontMetrics()
        text_width = fm.horizontalAdvance(self._text)
        gradient = QLinearGradient(0, 0, text_width, 0)
        gradient.setColorAt(0.0, QColor("#08b6ff"))
        gradient.setColorAt(0.5, QColor("#3b82f6"))
        gradient.setColorAt(1.0, QColor("#466aff"))
        pen = QPen()
        pen.setBrush(gradient)
        painter.setPen(pen)
        painter.drawText(0, fm.ascent(), self._text)
        painter.end()

class AboutPanel(QWidget):
    """Uygulama hakkında bilgi, teknolojiler, lisanslar ve iletişim."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        self._root = QVBoxLayout(content)
        self._root.setContentsMargins(28, 24, 28, 24)
        self._root.setSpacing(16)

        # ─── Hero Card ───────────────────────────────────────────────
        self._hero = QFrame()
        self._hero_lay = QHBoxLayout(self._hero)
        self._hero_lay.setContentsMargins(22, 18, 22, 18)
        self._hero_lay.setSpacing(18)

        self._logo = QLabel()
        self._logo.setFixedSize(128, 128)
        self._logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._title_col = QVBoxLayout()
        self._title_col.setSpacing(6)
        self._title = _GradientTitle()
        self._subtitle = QLabel()
        self._subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self._dev = QLabel()
        self._release = QLabel()
        self._release.setTextFormat(Qt.TextFormat.PlainText)

        self._title_col.addWidget(self._title)
        self._title_col.addWidget(self._subtitle)
        self._title_col.addWidget(self._dev)
        self._title_col.addWidget(self._release)
        self._title_col.addStretch()

        self._hero_lay.addWidget(self._logo, 0)
        self._hero_lay.addLayout(self._title_col, 1)
        self._root.addWidget(self._hero)

        # ─── Purpose & Content Card ─────────────────────────────────
        self._purpose_card = QFrame()
        purpose_lay = QVBoxLayout(self._purpose_card)
        purpose_lay.setContentsMargins(16, 14, 16, 14)
        purpose_lay.setSpacing(8)
        self._purpose_title = QLabel()
        self._purpose_desc = QLabel()
        self._purpose_desc.setWordWrap(True)
        self._modules_lbl = QLabel()
        self._modules_lbl.setWordWrap(True)
        purpose_lay.addWidget(self._purpose_title)
        purpose_lay.addWidget(self._purpose_desc)
        purpose_lay.addSpacing(4)
        purpose_lay.addWidget(self._modules_lbl)
        purpose_lay.addStretch()
        self._root.addWidget(self._purpose_card)

        # ─── Tech Stack & Libraries (side by side) ───────────────────
        tech_row = QHBoxLayout()
        tech_row.setSpacing(14)

        self._tech_card = QFrame()
        tech_lay = QVBoxLayout(self._tech_card)
        tech_lay.setContentsMargins(16, 14, 16, 14)
        tech_lay.setSpacing(8)
        self._tech_title = QLabel()
        self._tech_content = QLabel()
        self._tech_content.setWordWrap(True)
        tech_lay.addWidget(self._tech_title)
        tech_lay.addWidget(self._tech_content, 1)

        self._libs_card = QFrame()
        libs_lay = QVBoxLayout(self._libs_card)
        libs_lay.setContentsMargins(16, 14, 16, 14)
        libs_lay.setSpacing(8)
        self._libs_title = QLabel()
        self._libs = QLabel()
        self._libs.setWordWrap(True)
        libs_lay.addWidget(self._libs_title)
        libs_lay.addWidget(self._libs, 1)

        tech_row.addWidget(self._tech_card, 1)
        tech_row.addWidget(self._libs_card, 1)
        self._root.addLayout(tech_row)

        # ─── Licenses Card ───────────────────────────────────────────
        self._license_card = QFrame()
        license_lay = QVBoxLayout(self._license_card)
        license_lay.setContentsMargins(16, 14, 16, 14)
        license_lay.setSpacing(8)
        self._license_title = QLabel()
        self._license_content = QLabel()
        self._license_content.setWordWrap(True)
        license_lay.addWidget(self._license_title)
        license_lay.addWidget(self._license_content, 1)
        self._root.addWidget(self._license_card)

        # ─── Version & Contact Footer ────────────────────────────────
        self._footer = QFrame()
        footer_lay = QVBoxLayout(self._footer)
        footer_lay.setContentsMargins(16, 14, 16, 14)
        footer_lay.setSpacing(8)
        self._version = QLabel()
        self._version.setWordWrap(True)
        self._runtime = QLabel()
        self._runtime.setWordWrap(True)

        contact_row = QHBoxLayout()
        contact_row.setSpacing(10)
        self._contact_btn = QPushButton()
        self._contact_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._contact_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(f"mailto:{_EMAIL}"))
        )
        self._github_btn = QPushButton()
        self._github_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._github_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(_GITHUB))
        )
        contact_row.addWidget(self._contact_btn)
        contact_row.addWidget(self._github_btn)
        contact_row.addStretch()

        footer_lay.addWidget(self._version)
        footer_lay.addWidget(self._runtime)
        footer_lay.addLayout(contact_row)
        self._root.addWidget(self._footer)

        self._root.addStretch()

        self._scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._scroll)

        logo_pixmap = self._load_logo_pixmap()
        if not logo_pixmap.isNull():
            logo_pixmap = logo_pixmap.scaled(
                112, 112,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._logo.setPixmap(logo_pixmap)
        else:
            self._logo.setText("📷")

        register_language_change_callback(self._refresh_labels)
        register_theme_refresh_callback(self._refresh_theme)
        self._refresh_theme()
        self._refresh_labels()

    def _refresh_theme(self) -> None:
        glass_1 = PALETTE.get("glass_surface_1", PALETTE.get("bg_panel", "#111827"))
        glass_2 = PALETTE.get("glass_surface_2", PALETTE.get("bg_card", "#1f2937"))
        border = PALETTE.get("glass_border_soft", PALETTE.get("border", "#334155"))
        text = PALETTE.get("text_primary", "#e2e8f0")
        muted = PALETTE.get("text_secondary", "#94a3b8")
        accent = PALETTE.get("accent_blue", "#3b82f6")

        self._hero.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {glass_1}, stop:1 {glass_2});"
            f"border: 1px solid {border}; border-radius: 14px;"
        )
        card_qss = (
            f"background: {glass_2};"
            f"border: 1px solid {border}; border-radius: 12px;"
        )
        self._purpose_card.setStyleSheet(card_qss)
        self._tech_card.setStyleSheet(card_qss)
        self._libs_card.setStyleSheet(card_qss)
        self._license_card.setStyleSheet(card_qss)
        self._footer.setStyleSheet(card_qss)

        self._subtitle.setStyleSheet(f"color: {muted}; font-size: 13px; font-weight: 600;")
        self._dev.setStyleSheet(f"color: {muted}; font-size: 13px;")
        self._release.setStyleSheet(f"color: {accent}; font-size: 13px; font-weight: 700;")

        section_title_qss = f"color: {text}; font-size: 14px; font-weight: 700;"
        body_qss = f"color: {muted}; font-size: 12px; line-height: 1.5;"

        self._purpose_title.setStyleSheet(section_title_qss)
        self._purpose_desc.setStyleSheet(f"color: {text}; font-size: 13px;")
        self._modules_lbl.setStyleSheet(body_qss)
        self._tech_title.setStyleSheet(section_title_qss)
        self._tech_content.setStyleSheet(body_qss)
        self._libs_title.setStyleSheet(section_title_qss)
        self._libs.setStyleSheet(body_qss)
        self._license_title.setStyleSheet(section_title_qss)
        self._license_content.setStyleSheet(body_qss)
        self._version.setStyleSheet(f"color: {text}; font-size: 12px; font-weight: 600;")
        self._runtime.setStyleSheet(f"color: {muted}; font-size: 11px;")

        btn_qss = f"""
            QPushButton {{
                background: {accent};
                color: white;
                padding: 8px 16px;
                border-radius: 8px;
                font-size: 12px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background: {PALETTE.get('accent_cyan', '#06b6d4')};
            }}
        """
        self._contact_btn.setStyleSheet(btn_qss)
        self._github_btn.setStyleSheet(btn_qss)

        if self._logo.pixmap() is None or self._logo.pixmap().isNull():
            self._logo.setStyleSheet(f"font-size: 48px; color: {muted};")
        else:
            self._logo.setStyleSheet(
                f"background: {glass_1}; border: 1px solid {border}; border-radius: 12px;"
            )

    def _refresh_labels(self) -> None:
        self._title.setText(tr("about_title"))
        self._subtitle.setText(f"Manisa Advanced Image Process Tool {_APP_VERSION}")
        self._dev.setText(f"{tr('about_developer')}: {_DEVELOPER}")
        self._release.setText(f"v{_APP_VERSION}  •  © {_COPYRIGHT_YEAR} {_DEVELOPER}")

        self._purpose_title.setText(tr("about_purpose_title"))
        self._purpose_desc.setText(tr("about_purpose_desc"))
        self._modules_lbl.setText(tr("about_modules_list"))

        self._tech_title.setText(tr("about_tech_title"))
        self._tech_content.setText(tr("about_tech_list"))

        self._libs_title.setText(tr("about_libraries"))
        self._libs.setText(self._build_libraries_text())

        self._license_title.setText(tr("about_licenses_title"))
        self._license_content.setText(self._build_licenses_text())

        version_text = tr("about_version_copyright")
        if get_language() == "ku":
            version_text = f"{version_text}\n{tr('about_easter_ku')}"
        self._version.setText(version_text)
        self._runtime.setText(self._build_runtime_text())

        self._contact_btn.setText(f"📧 {tr('about_contact')}")
        self._github_btn.setText(f"🔗 GitHub")

    @staticmethod
    def _load_logo_pixmap() -> QPixmap:
        src_root = Path(__file__).resolve().parent.parent
        candidates = [
            Path("assets") / "MAİPT.png",
            Path("MAİPT.png"),
            src_root / "assets" / "MAİPT.png",
            src_root / "MAİPT.png",
        ]
        for candidate in candidates:
            pixmap = QPixmap(str(candidate))
            if not pixmap.isNull():
                return pixmap
        return QPixmap()

    @staticmethod
    def _build_libraries_text() -> str:
        libs = [
            ("PySide6", "PySide6", "Qt 6 GUI Framework"),
            ("opencv-python", "cv2", "OpenCV"),
            ("Pillow", "PIL", "Pillow (PIL)"),
            ("numpy", "numpy", "NumPy"),
            ("pandas", "pandas", "Pandas"),
            ("scipy", "scipy", "SciPy"),
            ("onnxruntime", "onnxruntime", "ONNX Runtime"),
            ("torch", "torch", "PyTorch"),
            ("torchvision", "torchvision", "TorchVision"),
            ("transformers", "transformers", "HuggingFace Transformers"),
            ("open-clip-torch", "open_clip", "OpenCLIP / SigLIP"),
            ("openpyxl", "openpyxl", "OpenPyXL"),
        ]
        lines: list[str] = []
        for dist_name, module_name, label in libs:
            version = _resolve_library_version(dist_name, module_name)
            lines.append(f"• {label} — v{version}")
        return "\n".join(lines)

    @staticmethod
    def _build_licenses_text() -> str:
        licenses = [
            ("Manisa Advanced Image Process Tool", f"© {_COPYRIGHT_YEAR} {_DEVELOPER}", "Proprietary"),
            ("PySide6", "© The Qt Company", "LGPL v3"),
            ("OpenCV", "© OpenCV team", "Apache 2.0"),
            ("PyTorch", "© Meta Platforms", "BSD-3"),
            ("ONNX Runtime", "© Microsoft", "MIT"),
            ("HuggingFace Transformers", "© Hugging Face", "Apache 2.0"),
            ("NumPy / SciPy / Pandas", "© NumFOCUS", "BSD-3"),
            ("Pillow", "© Jeffrey A. Clark", "HPND"),
            ("OpenCLIP", "© LAION", "MIT"),
        ]
        lines: list[str] = []
        for name, owner, lic in licenses:
            lines.append(f"• {name} — {lic}\n  {owner}")
        return "\n".join(lines)

    @staticmethod
    def _build_runtime_text() -> str:
        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        os_name = f"{platform.system()} {platform.release()}"
        arch = platform.machine()
        return f"Python {py_ver}  •  {os_name} ({arch})"
