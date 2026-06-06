"""
YERB Suite - Stimulus Editor Panel (Görsel Düzenleyici)
[AI_AGENT_NOTE]: 
This module handles neuro-vision and psychological visual stimulus standardization.
It separates the heavy OpenCV image processing (EditorWorker) from the PySide6 UI thread (EditorPanel).
Do NOT block the main UI thread. All heavy computations MUST run in EditorWorker.
"""
from PySide6.QtCore import (
    Qt,
    QThread,
    Signal,
    QObject,
    Property,
    QPropertyAnimation,
    QEasingCurve,
    QRect,
)
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QSlider,
    QMessageBox,
    QFileDialog,
    QScrollArea,
    QFrame,
    QDoubleSpinBox,
    QTabWidget,
    QSizePolicy,
    QListWidget,
    QGroupBox,
)
from PySide6.QtGui import QImage, QPixmap

import sys
import traceback
import math
from pathlib import Path

_SRC_ROOT = Path(__file__).resolve().parents[1]

import cv2
import numpy as np

from utils.ui_components import (
    PALETTE, Divider, PanelShell, StyledButton, LogPanel,
    SectionGroup, folder_row, file_row, BatchSingleMode, PresetBlock,
    register_theme_refresh_callback,
)
from utils.translations import tr, register_language_change_callback
from application.services.profile_service import measure_input_bytes
from infrastructure.runtime import WorkerRunner
from infrastructure.events import event_bus

SUPPORTED_EXTS = ('.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')

from workers.workers import EditorWorker, FileMode, file_mode_to_json, parse_file_mode

# [AI_AGENT_NOTE]: EditorWorker moved to workers.py as EditorWorker (DRY principle)
# class EditorWorker is now EditorWorker in workers.workers

class ToggleSwitch(QCheckBox):
    def __init__(self, text="", parent=None, track_color="#1E1E2F", thumb_color="#8B5CF6", active_track_color="#3B82F6", text_color="#94A3B8"):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._position = 1.0 if self.isChecked() else 0.0
        self._track_color = track_color
        self._thumb_color = thumb_color
        self._active_track_color = active_track_color
        self._text_color = text_color
        self.stateChanged.connect(self.start_animation)

    def start_animation(self, state):
        self.anim = QPropertyAnimation(self, b"position")
        self.anim.setDuration(200)
        self.anim.setStartValue(self._position)
        self.anim.setEndValue(1.0 if state else 0.0)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.anim.start()

    def get_position(self):
        return self._position

    def set_position(self, pos):
        self._position = pos
        self.update()

    position = Property(float, get_position, set_position)

    def sizeHint(self):
        hint = super().sizeHint()
        # Add space for the switch (40px) + spacing (10px)
        return hint.expandedTo(QRect(0, 0, 50 + self.fontMetrics().horizontalAdvance(self.text()), 24).size())

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter, QColor, QPainterPath
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw track
        track_rect = QRect(0, self.height() // 2 - 10, 40, 20)
        track_color = QColor(self._track_color)
        active_color = QColor(self._active_track_color)
        
        r = int(track_color.red() + (active_color.red() - track_color.red()) * self._position)
        g = int(track_color.green() + (active_color.green() - track_color.green()) * self._position)
        b = int(track_color.blue() + (active_color.blue() - track_color.blue()) * self._position)
        
        path = QPainterPath()
        path.addRoundedRect(track_rect, 10, 10)
        p.fillPath(path, QColor(r, g, b))
        
        # Draw thumb
        thumb_x = int(2 + 20 * self._position)
        thumb_rect = QRect(thumb_x, self.height() // 2 - 8, 16, 16)
        
        # if unchecked, maybe thumb is greyish, but user design has white/colorful thumb
        p.setBrush(QColor(self._thumb_color) if self.isChecked() else QColor("#94A3B8"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(thumb_rect)
        
        # Draw text
        p.setPen(QColor(self._text_color))
        p.drawText(50, self.height() // 2 + 5, self.text())

class EditorPanel(PanelShell):
    """
    [AI_AGENT_NOTE]: 
    Stimulus Editor Panel - UI Class.
    Categorized via QTabWidget. Heavy operations are routed to EditorWorker via signals.
    - _single_widgets / _batch_widgets lists manage UI visibility based on the selected mode (Single vs Batch).
    - get_params() serializes the entire UI state to pass to the Worker.
    """
    
    # Master Log entegrasyonu için sinyal
    message_logged = Signal(str, str)  # (message, level)
    
    def __init__(self, parent=None):
        super().__init__(scroll=False, show_title=False, parent=parent)
        self._mode = FileMode.BATCH
        self._runner = WorkerRunner(self)

        self.content_layout.setContentsMargins(24, 20, 24, 20)
        self.content_layout.setSpacing(14)
        root = self.content_layout

        self._build_header_inputs(root)

        split_lay = QHBoxLayout()
        root.addLayout(split_lay, stretch=1)
        split_lay.addWidget(self._build_tab_panel(), 45)
        split_lay.addWidget(self._build_preview_panel(), 55)

        self._build_footer(root)

        self.set_mode(FileMode.BATCH)
        register_theme_refresh_callback(self._apply_theme)
        self._refresh_editor_chrome()
        self._refresh_labels()

    def _build_header_inputs(self, root: QVBoxLayout) -> None:
        """Header label, preset block, and folder/file input rows."""
        self._hdr = QLabel(tr("editor_title"))
        self._hdr.setWordWrap(True)
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        root.addWidget(self._hdr)
        root.addWidget(Divider())

        self._preset_block = PresetBlock("editor", self.get_params, self.set_params)
        root.addLayout(self._preset_block)
        root.addWidget(Divider())

        self._folder_row = folder_row(root, tr("editor_input"), tr("editor_input_placeholder"))
        self._file_row   = file_row(root, tr("hash_file_label"), tr("editor_file_placeholder"))
        self._out_row    = folder_row(root, tr("editor_output"), tr("editor_output_placeholder"))
        self._file_row.line_edit().textChanged.connect(self._on_file_selected)
        register_language_change_callback(self._refresh_labels)

    def _build_tab_panel(self) -> QWidget:
        """Left split pane: QTabWidget with 4 processing category tabs."""
        left_pan = QWidget()
        left_lay = QVBoxLayout(left_pan)
        left_lay.setContentsMargins(0, 0, 0, 0)

        # [AI_AGENT_NOTE]: QTabWidget defines the 4 main logical groups to prevent vertical clutter.
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(self._tab_widget_qss())
        left_lay.addWidget(self.tabs)

        self._single_widgets = []
        self._batch_widgets  = []

        tab_light, lay_light = self._make_tab_scroll_area()
        self._create_luminance_ui(lay_light)
        self._create_rms_ui(lay_light)
        self._create_gamma_ui(lay_light)
        self._create_weber_ui(lay_light)
        self._create_michelson_ui(lay_light)
        self._create_simultaneous_ui(lay_light)
        lay_light.addStretch()
        self.tabs.addTab(tab_light, tr("editor_tab_light_contrast"))

        tab_color, lay_color = self._make_tab_scroll_area()
        self._create_saturation_ui(lay_color)
        self._create_rgb_ui(lay_color)
        self._create_chromatic_ui(lay_color)
        self._create_lms_ui(lay_color)
        self._create_grayscale_ui(lay_color)
        lay_color.addStretch()
        self.tabs.addTab(tab_color, tr("editor_tab_color"))

        tab_filters, lay_filters = self._make_tab_scroll_area()
        self._create_spatial_frequency_ui(lay_filters)
        self._create_csf_ui(lay_filters)
        self._create_gabor_ui(lay_filters)
        self._create_dog_ui(lay_filters)
        lay_filters.addStretch()
        self.tabs.addTab(tab_filters, tr("editor_tab_neuro"))

        tab_extras, lay_extras = self._make_tab_scroll_area()
        self._create_noise_ui(lay_extras)
        self._create_padding_ui(lay_extras)
        lay_extras.addStretch()
        self.tabs.addTab(tab_extras, tr("editor_tab_extras"))

        return left_pan

    def _build_preview_panel(self) -> QWidget:
        """Right split pane: live preview image, pipeline list, and action buttons."""
        right_pan = QWidget()
        right_lay = QVBoxLayout(right_pan)
        right_lay.setContentsMargins(12, 0, 0, 0)

        self._btn_preview = StyledButton(tr("editor_preview_refresh"), "success")
        self._btn_preview.clicked.connect(self._request_preview)

        self._btn_save_current = StyledButton(tr("editor_save_current"), "primary")
        self._btn_save_current.clicked.connect(self._save_current_image)
        self._btn_save_current.setVisible(False)

        self._prev_lbl = QLabel(tr("editor_live_preview"))
        self._prev_lbl.setStyleSheet(
            f"color:{PALETTE['text_primary']};font-size:13px;font-weight:700;"
            "background:transparent;border:none;padding:2px 0 2px 0;"
        )
        self._preview_empty_hint = QLabel(tr("editor_preview_empty_hint"))
        self._preview_empty_hint.setWordWrap(True)
        self._preview_empty_hint.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;padding:0 0 8px 0;"
            "background:transparent;border:none;"
        )
        self._preview_image = QLabel(tr("editor_no_image"))
        self._preview_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_image.setMinimumSize(400, 350)
        self._preview_image.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._preview_image.setStyleSheet(
            f"border: 2px dashed {PALETTE['border']}; border-radius: 8px; background: {PALETTE['bg_deep']};"
        )

        self._pipeline_lbl = QLabel(tr("editor_pipeline"))
        self._pipeline_lbl.setStyleSheet(
            f"color:{PALETTE['text_primary']};font-size:13px;font-weight:700;"
            "background:transparent;border:none;padding:2px 0 2px 0;"
        )
        self._pipeline_list = QListWidget()
        self._pipeline_list.setMaximumHeight(120)
        self._pipeline_list.setStyleSheet(f"background: {PALETTE['bg_card']}; border: 1px solid {PALETTE['border']};")

        right_lay.addWidget(self._prev_lbl)
        right_lay.addWidget(self._preview_empty_hint)
        right_lay.addWidget(self._preview_image, 1)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self._btn_preview)
        btn_row.addWidget(self._btn_save_current)
        right_lay.addLayout(btn_row)
        right_lay.addWidget(self._pipeline_lbl)
        right_lay.addWidget(self._pipeline_list)

        return right_pan

    def _build_footer(self, root: QVBoxLayout) -> None:
        """Progress bar, run/cancel buttons, and log panel."""
        bot_lay = QHBoxLayout()
        self._prog = QProgressBar()
        self._prog.setRange(0, 100)
        self._prog.setValue(0)
        self._prog.setTextVisible(False)
        self._prog.setFixedHeight(6)

        self._btn_run = StyledButton(tr("editor_start"), "primary")
        self._btn_run.clicked.connect(self._on_run_clicked)
        self._btn_cancel = StyledButton(tr("editor_cancel"), "danger")
        self._btn_cancel.clicked.connect(self._on_cancel)
        self._btn_cancel.setVisible(False)

        bot_lay.addWidget(self._prog, 1)
        bot_lay.addWidget(self._btn_run)
        bot_lay.addWidget(self._btn_cancel)
        root.addLayout(bot_lay)

        self._log = LogPanel()
        self._log.setFixedHeight(40)
        root.addWidget(self._log, 0)
        self._sync_preview_empty_hint()

    def _sync_preview_empty_hint(self) -> None:
        if not hasattr(self, "_preview_empty_hint"):
            return
        pix = self._preview_image.pixmap()
        has_pix = pix is not None and not pix.isNull()
        self._preview_empty_hint.setVisible(not has_pix)

    def _apply_motion(self) -> None:
        pass

    def _setup_a11y(self) -> None:
        pass

    def _apply_theme(self) -> None:
        self._refresh_editor_chrome()

    def _tab_widget_qss(self) -> str:
        """Single source of truth for QTabWidget stylesheet (used in __init__ and _refresh_editor_chrome)."""
        border = PALETTE.get("border", "#292e42")
        bg_panel = PALETTE.get("bg_panel", "#0D0D18")
        bg_card = PALETTE.get("bg_card", "#12122A")
        bg_card2 = PALETTE.get("bg_card2", bg_card)
        text_secondary = PALETTE.get("text_secondary", "#8BA4C7")
        text_primary = PALETTE.get("text_primary", "#E8F4FF")
        nav_active_bg = PALETTE.get("nav_active_bg", "#1A1A3A")
        nav_active_border = PALETTE.get("nav_active_border", "#00D4FF")
        return f"""
            QTabWidget::pane {{
                border: 1px solid {border};
                border-radius: 10px;
                background: {bg_panel};
                top: -1px;
            }}
            QTabBar::tab {{
                background: {bg_card};
                color: {text_secondary};
                padding: 10px 16px;
                border: 1px solid {border};
                border-bottom: none;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                margin-right: 6px;
                font-weight: 700;
                font-size: 12px;
            }}
            QTabBar::tab:selected {{
                background: {nav_active_bg};
                color: {text_primary};
                border-color: {nav_active_border};
                border-bottom: 2px solid {nav_active_border};
            }}
            QTabBar::tab:hover:!selected {{
                background: {bg_card2};
                color: {text_primary};
            }}
        """

    def _make_tab_scroll_area(self) -> tuple:
        """Return (QScrollArea, QVBoxLayout) — canonical tab content container."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        scroll.setWidget(inner)
        return scroll, layout

    def _refresh_editor_chrome(self):
        """Tema değişince yerel QSS (sekme, önizleme, başlık) PALETTE ile hizalanır."""
        text_primary = PALETTE.get("text_primary", "#E8F4FF")
        text_secondary = PALETTE.get("text_secondary", "#8BA4C7")
        border = PALETTE.get("border", "#292e42")
        bg_deep = PALETTE.get("bg_deep", "#0D0D18")
        bg_card = PALETTE.get("bg_card", "#12122A")

        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{text_primary};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        self.tabs.setStyleSheet(self._tab_widget_qss())
        if hasattr(self, "_prev_lbl"):
            self._prev_lbl.setStyleSheet(
                f"color:{text_primary};font-size:13px;font-weight:700;"
                "background:transparent;border:none;padding:2px 0 2px 0;"
            )
        if hasattr(self, "_pipeline_lbl"):
            self._pipeline_lbl.setStyleSheet(
                f"color:{text_primary};font-size:13px;font-weight:700;"
                "background:transparent;border:none;padding:2px 0 2px 0;"
            )
        self._preview_image.setStyleSheet(
            f"border: 2px dashed {border}; border-radius: 12px; background: {bg_deep};"
        )
        if hasattr(self, "_preview_empty_hint"):
            self._preview_empty_hint.setStyleSheet(
                f"color: {text_secondary}; font-size:12px; padding:0 0 8px 0; background:transparent; border:none;"
            )
        self._pipeline_list.setStyleSheet(
            f"background: {bg_card}; border: 1px solid {border}; border-radius: 6px; color: {text_primary}; padding: 4px;"
        )
        
        # Style all QSliders
        slider_qss = f"""
            QSlider::groove:horizontal {{
                border: none;
                height: 4px;
                background: #1E1E2F;
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #00D4FF);
                border-radius: 2px;
            }}
            QSlider::add-page:horizontal {{
                background: #1E1E2F;
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #E8F4FF;
                border: 2px solid #00D4FF;
                width: 14px;
                height: 14px;
                margin: -6px 0;
                border-radius: 9px;
            }}
            QSlider::handle:horizontal:hover {{
                background: #00D4FF;
            }}
        """
        for s in self.findChildren(QSlider):
            s.setStyleSheet(slider_qss)

        # Style SectionGroups to look like neon cards
        grp_qss = f"""
            QGroupBox {{
                background-color: {PALETTE.get('bg_card', '#12122A')};
                border: 1px solid {PALETTE.get('border', '#1E1E2F')};
                border-left: 3px solid {PALETTE.get('accent_blue', '#00D4FF')};
                border-radius: 10px;
                margin-top: 18px;
                padding-top: 18px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 10px;
                padding: 3px 8px;
                color: {PALETTE.get('text_primary', '#E8F4FF')};
                font-weight: 700;
                font-size: 12px;
                background-color: {PALETTE.get('nav_active_bg', '#1A1A3A')};
                border: 1px solid {PALETTE.get('nav_active_border', '#00D4FF')};
                border-radius: 6px;
            }}
        """
        for g in self.findChildren(QGroupBox):
            g.setStyleSheet(grp_qss)
            
        # Update ToggleSwitch colors
        self._chk_lum._active_track_color = "#3B82F6"
        self._chk_rms._active_track_color = "#8B5CF6"
        self._chk_gamma._active_track_color = "#EAB308"
        self._chk_weber._active_track_color = "#3B82F6"
        self._chk_michelson._active_track_color = "#8B5CF6"
        self._chk_simultaneous._active_track_color = "#22C55E"
        self._chk_sat._active_track_color = "#06B6D4"
        self._chk_rgb._active_track_color = "#EF4444"
        self._chk_chromatic._active_track_color = "#06B6D4"
        self._chk_lms._active_track_color = "#EF4444"
        self._chk_sf._active_track_color = "#F97316"
        self._chk_csf._active_track_color = "#F97316"
        self._chk_gabor._active_track_color = "#F97316"
        self._chk_dog._active_track_color = "#06B6D4"
        self._chk_noise._active_track_color = "#8B5CF6"
        self._chk_pad._active_track_color = "#3B82F6"
        self._chk_gray._active_track_color = "#94A3B8"
        
        for chk in [self._chk_lum, self._chk_rms, self._chk_gamma, self._chk_weber, self._chk_michelson, 
                    self._chk_simultaneous, self._chk_sat, self._chk_rgb, self._chk_chromatic, self._chk_lms,
                    self._chk_sf, self._chk_csf, self._chk_gabor, self._chk_dog, self._chk_noise, self._chk_pad, self._chk_gray]:
            chk._text_color = "#E8F4FF"
            chk._track_color = "#1E1E2F"
            chk.update()

        btn_run_qss = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6D28D9, stop:1 #8B5CF6);
                color: white;
                font-weight: bold;
                font-size: 14px;
                border-radius: 8px;
                padding: 10px 24px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #A78BFA);
            }
            QPushButton:disabled {
                background: #1E1E2F;
                color: #5A6B8C;
            }
        """
        if hasattr(self, "_btn_run"):
            self._btn_run.setStyleSheet(btn_run_qss)
            
        prog_qss = """
            QProgressBar {
                border: none;
                background: #1E1E2F;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #00D4FF);
                border-radius: 3px;
            }
        """
        if hasattr(self, "_prog"):
            self._prog.setStyleSheet(prog_qss)

    # =====================================================================
    # UI OLUŞTURMA YARDIMCI FONKSİYONLARI (KATEGORİLER)
    # [AI_AGENT_NOTE]: Modular UI builders. Each appends specific widgets to _single_widgets or _batch_widgets lists.
    # =====================================================================
    def _create_luminance_ui(self, layout):
        self._chk_lum = ToggleSwitch(tr("editor_luminance"), active_track_color="#3B82F6")
        self._chk_lum.toggled.connect(self._request_preview)
        
        self._lum_single_slider = QSlider(Qt.Orientation.Horizontal)
        self._lum_single_slider.setRange(-50, 50)
        self._lum_single_slider.setValue(0)
        self._lum_single_val = QLabel("0")
        self._lum_single_slider.valueChanged.connect(lambda v: self._lum_single_val.setText(str(v)))
        self._lum_single_slider.sliderReleased.connect(self._request_preview)
        
        lum_single_w = QWidget()
        lum_single_w.setObjectName("sectionRowShell")
        ls_lay = QHBoxLayout(lum_single_w)
        ls_lay.setContentsMargins(0,0,0,0)
        self._lum_dark_lbl = QLabel(tr("editor_dark"))
        self._lum_bright_lbl = QLabel(tr("editor_bright"))
        ls_lay.addWidget(self._lum_dark_lbl)
        ls_lay.addWidget(QLabel("◀"))
        ls_lay.addWidget(self._lum_single_slider, 1)
        ls_lay.addWidget(QLabel("▶"))
        ls_lay.addWidget(self._lum_bright_lbl)
        ls_lay.addWidget(self._lum_single_val)
        
        self._lum_batch_spin = QDoubleSpinBox()
        self._lum_batch_spin.setRange(0, 100)
        self._lum_batch_spin.setValue(50.0)
        self._lum_batch_spin.setSingleStep(1.0)
        self._lum_batch_auto = QCheckBox(tr("editor_lum_auto_equalize"))
        self._lum_batch_auto.toggled.connect(lambda c: self._lum_batch_spin.setDisabled(c))

        lum_batch_w = QWidget()
        lum_batch_w.setObjectName("sectionRowShell")
        lb_lay = QHBoxLayout(lum_batch_w)
        lb_lay.setContentsMargins(0,0,0,0)
        self._lum_target_lbl = QLabel(tr("editor_target_l"))
        lb_lay.addWidget(self._lum_target_lbl)
        lb_lay.addWidget(self._lum_batch_spin)
        lb_lay.addWidget(self._lum_batch_auto)
        lb_lay.addStretch()

        self._lum_grp = SectionGroup(tr("editor_brightness_management"))
        grp_lay = QVBoxLayout(self._lum_grp)
        grp_lay.addWidget(self._chk_lum)
        grp_lay.addWidget(lum_single_w)
        grp_lay.addWidget(lum_batch_w)
        
        self._single_widgets.append(lum_single_w)
        self._batch_widgets.append(lum_batch_w)
        layout.addWidget(self._lum_grp)

    def _create_rms_ui(self, layout):
        self._chk_rms = ToggleSwitch(tr("editor_rms_contrast"), active_track_color="#8B5CF6")
        self._chk_rms.toggled.connect(self._request_preview)
        
        self._rms_single_slider = QSlider(Qt.Orientation.Horizontal)
        self._rms_single_slider.setRange(10, 300)
        self._rms_single_slider.setValue(100)
        self._rms_single_val = QLabel("1.00x")
        self._rms_single_slider.valueChanged.connect(lambda v: self._rms_single_val.setText(f"{v/100.0:.2f}x"))
        self._rms_single_slider.sliderReleased.connect(self._request_preview)
        
        rms_single_w = QWidget()
        rms_single_w.setObjectName("sectionRowShell")
        rs_lay = QHBoxLayout(rms_single_w)
        rs_lay.setContentsMargins(0,0,0,0)
        self._rms_low_lbl = QLabel(tr("editor_rms_low"))
        self._rms_high_lbl = QLabel(tr("editor_rms_high"))
        rs_lay.addWidget(self._rms_low_lbl)
        rs_lay.addWidget(QLabel("◀"))
        rs_lay.addWidget(self._rms_single_slider, 1)
        rs_lay.addWidget(QLabel("▶"))
        rs_lay.addWidget(self._rms_high_lbl)
        rs_lay.addWidget(self._rms_single_val)
        
        self._rms_batch_spin = QDoubleSpinBox()
        self._rms_batch_spin.setRange(0.01, 1.0)
        self._rms_batch_spin.setValue(0.15)
        self._rms_batch_spin.setSingleStep(0.01)
        self._rms_batch_spin.setDecimals(2)
        self._rms_batch_auto = QCheckBox(tr("editor_rms_auto_equalize"))
        self._rms_batch_auto.toggled.connect(lambda c: self._rms_batch_spin.setDisabled(c))

        rms_batch_w = QWidget()
        rms_batch_w.setObjectName("sectionRowShell")
        rb_lay = QHBoxLayout(rms_batch_w)
        rb_lay.setContentsMargins(0,0,0,0)
        self._rms_target_lbl = QLabel(tr("editor_rms_target"))
        rb_lay.addWidget(self._rms_target_lbl)
        rb_lay.addWidget(self._rms_batch_spin)
        rb_lay.addWidget(self._rms_batch_auto)
        rb_lay.addStretch()

        self._rms_grp = SectionGroup(tr("editor_contrast_management"))
        grp_lay = QVBoxLayout(self._rms_grp)
        grp_lay.addWidget(self._chk_rms)
        grp_lay.addWidget(rms_single_w)
        grp_lay.addWidget(rms_batch_w)

        self._single_widgets.append(rms_single_w)
        self._batch_widgets.append(rms_batch_w)
        layout.addWidget(self._rms_grp)

    def _create_gamma_ui(self, layout):
        self._chk_gamma = ToggleSwitch(tr("editor_gamma_correction"), active_track_color="#EAB308")
        self._chk_gamma.toggled.connect(self._request_preview)
        self._gamma_spin = QDoubleSpinBox()
        self._gamma_spin.setRange(0.1, 5.0)
        self._gamma_spin.setValue(1.0)
        self._gamma_spin.setSingleStep(0.1)
        
        gamma_lay = QHBoxLayout()
        self._gamma_lbl = QLabel(tr("editor_gamma_value"))
        gamma_lay.addWidget(self._gamma_lbl)
        gamma_lay.addWidget(self._gamma_spin)
        gamma_lay.addStretch()

        self._gamma_grp = SectionGroup(tr("editor_gamma"))
        grp_lay = QVBoxLayout(self._gamma_grp)
        grp_lay.addWidget(self._chk_gamma)
        grp_lay.addLayout(gamma_lay)
        layout.addWidget(self._gamma_grp)

    def _create_weber_ui(self, layout):
        self._chk_weber = ToggleSwitch(tr("editor_weber"), active_track_color="#3B82F6")
        self._chk_weber.toggled.connect(self._request_preview)
        self._weber_i0 = QSpinBox()
        self._weber_i0.setRange(1, 255)
        self._weber_i0.setValue(128)
        
        weber_lay = QHBoxLayout()
        self._weber_i0_lbl = QLabel(tr("editor_reference_i0"))
        weber_lay.addWidget(self._weber_i0_lbl)
        weber_lay.addWidget(self._weber_i0)
        weber_lay.addStretch()

        self._weber_grp = SectionGroup(tr("editor_weber_group"))
        grp_lay = QVBoxLayout(self._weber_grp)
        grp_lay.addWidget(self._chk_weber)
        grp_lay.addLayout(weber_lay)
        layout.addWidget(self._weber_grp)

    def _create_michelson_ui(self, layout):
        self._chk_michelson = ToggleSwitch(tr("editor_michelson"), active_track_color="#8B5CF6")
        self._chk_michelson.toggled.connect(self._request_preview)
        self._michelson_window = QSpinBox()
        self._michelson_window.setRange(3, 31)
        self._michelson_window.setValue(15)
        self._michelson_window.setSingleStep(2)
        
        michelson_lay = QHBoxLayout()
        self._michelson_window_lbl = QLabel(tr("editor_window_size"))
        michelson_lay.addWidget(self._michelson_window_lbl)
        michelson_lay.addWidget(self._michelson_window)
        michelson_lay.addStretch()

        self._michelson_grp = SectionGroup(tr("editor_michelson_group"))
        grp_lay = QVBoxLayout(self._michelson_grp)
        grp_lay.addWidget(self._chk_michelson)
        grp_lay.addLayout(michelson_lay)
        layout.addWidget(self._michelson_grp)

    def _create_simultaneous_ui(self, layout):
        self._chk_simultaneous = ToggleSwitch(tr("editor_simultaneous"), active_track_color="#22C55E")
        self._chk_simultaneous.toggled.connect(self._request_preview)
        self._sim_radius = QSpinBox()
        self._sim_radius.setRange(1, 50)
        self._sim_radius.setValue(10)
        
        sim_lay = QHBoxLayout()
        self._sim_radius_lbl = QLabel(tr("editor_radius"))
        sim_lay.addWidget(self._sim_radius_lbl)
        sim_lay.addWidget(self._sim_radius)
        sim_lay.addStretch()

        self._sim_grp = SectionGroup(tr("editor_simultaneous_group"))
        grp_lay = QVBoxLayout(self._sim_grp)
        grp_lay.addWidget(self._chk_simultaneous)
        grp_lay.addLayout(sim_lay)
        layout.addWidget(self._sim_grp)

    def _create_saturation_ui(self, layout):
        self._chk_sat = ToggleSwitch(tr("editor_saturation"), active_track_color="#06B6D4")
        self._chk_sat.toggled.connect(self._request_preview)
        
        self._sat_single_slider = QSlider(Qt.Orientation.Horizontal)
        self._sat_single_slider.setRange(0, 200)
        self._sat_single_slider.setValue(100)
        self._sat_single_val = QLabel("1.00x")
        self._sat_single_slider.valueChanged.connect(lambda v: self._sat_single_val.setText(f"{v/100.0:.2f}x"))
        self._sat_single_slider.sliderReleased.connect(self._request_preview)
        
        sat_single_w = QWidget()
        sat_single_w.setObjectName("sectionRowShell")
        ss_lay = QHBoxLayout(sat_single_w)
        ss_lay.setContentsMargins(0,0,0,0)
        self._sat_gray_lbl = QLabel(tr("editor_gray"))
        self._sat_color_lbl = QLabel(tr("editor_colorful"))
        ss_lay.addWidget(self._sat_gray_lbl)
        ss_lay.addWidget(QLabel("◀"))
        ss_lay.addWidget(self._sat_single_slider, 1)
        ss_lay.addWidget(QLabel("▶"))
        ss_lay.addWidget(self._sat_color_lbl)
        ss_lay.addWidget(self._sat_single_val)

        self._sat_grp = SectionGroup(tr("editor_color_management"))
        grp_lay = QVBoxLayout(self._sat_grp)
        grp_lay.addWidget(self._chk_sat)
        grp_lay.addWidget(sat_single_w)
        
        # Saturation slider her iki modda da görünür
        layout.addWidget(self._sat_grp)

    def _create_rgb_ui(self, layout):
        self._chk_rgb = ToggleSwitch(tr("editor_rgb_channels"), active_track_color="#EF4444")
        self._chk_rgb.toggled.connect(self._request_preview)
        
        rgb_sliders_w = QWidget()
        rgb_sliders_w.setObjectName("sectionRowShell")
        rgb_lay = QVBoxLayout(rgb_sliders_w)
        rgb_lay.setContentsMargins(0,0,0,0)
        
        def local_create_slider(label, default):
            row = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};")
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(-100, 100)
            slider.setValue(default)
            val = QLabel(str(default))
            val.setStyleSheet(f"color:{PALETTE['text_primary']};font-weight:600;")
            slider.valueChanged.connect(lambda v: val.setText(str(v)))
            slider.sliderReleased.connect(self._request_preview)
            row.addWidget(lbl, 0)
            row.addWidget(slider, 1)
            row.addWidget(val, 0)
            rgb_lay.addLayout(row)
            return slider, val, lbl

        self._r_slider, self._r_val, self._r_lbl = local_create_slider(tr("editor_red"), 0)
        self._g_slider, self._g_val, self._g_lbl = local_create_slider(tr("editor_green"), 0)
        self._b_slider, self._b_val, self._b_lbl = local_create_slider(tr("editor_blue"), 0)

        self._rgb_grp = SectionGroup(tr("editor_rgb_channels"))
        grp_lay = QVBoxLayout(self._rgb_grp)
        grp_lay.addWidget(self._chk_rgb)
        grp_lay.addWidget(rgb_sliders_w)
        layout.addWidget(self._rgb_grp)

    def _create_chromatic_ui(self, layout):
        self._chk_chromatic = ToggleSwitch(tr("editor_chromatic"), active_track_color="#06B6D4")
        self._chk_chromatic.toggled.connect(self._request_preview)
        self._chrom_temp = QSpinBox()
        self._chrom_temp.setRange(2000, 10000)
        self._chrom_temp.setValue(6500)
        self._chrom_temp.setSuffix(" K")
        
        chrom_lay = QHBoxLayout()
        self._chrom_temp_lbl = QLabel(tr("editor_temperature"))
        chrom_lay.addWidget(self._chrom_temp_lbl)
        chrom_lay.addWidget(self._chrom_temp)
        chrom_lay.addStretch()

        self._chrom_grp = SectionGroup(tr("editor_chromatic_group"))
        grp_lay = QVBoxLayout(self._chrom_grp)
        grp_lay.addWidget(self._chk_chromatic)
        grp_lay.addLayout(chrom_lay)
        layout.addWidget(self._chrom_grp)

    def _create_lms_ui(self, layout):
        self._chk_lms = ToggleSwitch(tr("editor_lms"), active_track_color="#EF4444")
        self._chk_lms.toggled.connect(self._request_preview)
        self._lms_combo = QComboBox()
        self._lms_combo.addItems([tr("editor_lms_red_green"), tr("editor_lms_blue_yellow")])
        
        lms_lay = QHBoxLayout()
        self._lms_channel_lbl = QLabel(tr("editor_channel"))
        lms_lay.addWidget(self._lms_channel_lbl)
        lms_lay.addWidget(self._lms_combo)
        lms_lay.addStretch()

        self._lms_grp = SectionGroup(tr("editor_lms_group"))
        grp_lay = QVBoxLayout(self._lms_grp)
        grp_lay.addWidget(self._chk_lms)
        grp_lay.addLayout(lms_lay)
        layout.addWidget(self._lms_grp)

    def _create_grayscale_ui(self, layout):
        self._chk_gray = ToggleSwitch(tr("editor_grayscale"), active_track_color="#94A3B8")
        self._chk_gray.toggled.connect(self._request_preview)
        self._gray_grp = SectionGroup(tr("editor_grayscale_group"))
        grp_lay = QVBoxLayout(self._gray_grp)
        grp_lay.addWidget(self._chk_gray)
        layout.addWidget(self._gray_grp)

    def _create_spatial_frequency_ui(self, layout):
        self._chk_sf = ToggleSwitch(tr("editor_spatial_frequency"), active_track_color="#F97316")
        self._chk_sf.toggled.connect(self._request_preview)
        
        self._sf_single_slider = QSlider(Qt.Orientation.Horizontal)
        self._sf_single_slider.setRange(-100, 100)
        self._sf_single_slider.setValue(0)
        self._sf_single_val = QLabel("0")
        self._sf_single_slider.valueChanged.connect(lambda v: self._sf_single_val.setText(str(v)))
        self._sf_single_slider.sliderReleased.connect(self._request_preview)

        sf_single_w = QWidget()
        sf_single_w.setObjectName("sectionRowShell")
        sl_lay = QHBoxLayout(sf_single_w)
        sl_lay.setContentsMargins(0,0,0,0)
        self._sf_blur_lbl = QLabel(tr("editor_blur"))
        self._sf_sharp_lbl = QLabel(tr("editor_sharpen"))
        sl_lay.addWidget(self._sf_blur_lbl)
        sl_lay.addWidget(QLabel("◀"))
        sl_lay.addWidget(self._sf_single_slider, 1)
        sl_lay.addWidget(QLabel("▶"))
        sl_lay.addWidget(self._sf_sharp_lbl)
        sl_lay.addWidget(self._sf_single_val)

        # Batch: Fiziksel SF modları
        self._sf_batch_combo = QComboBox()
        self._sf_batch_combo.addItems([tr("editor_sf_control"), tr("editor_sf_lowpass"), tr("editor_sf_highpass"), tr("editor_sf_bandpass")])
        self._sf_batch_combo.currentIndexChanged.connect(self._on_sf_mode_changed)

        # Ekran parametreleri
        self._sf_screen_w_px = QSpinBox()
        self._sf_screen_w_px.setRange(640, 7680)
        self._sf_screen_w_px.setValue(1920)
        self._sf_screen_w_px.setSuffix(" px")
        self._sf_screen_w_px.valueChanged.connect(self._update_sf_ppd_info)

        self._sf_screen_w_cm = QDoubleSpinBox()
        self._sf_screen_w_cm.setRange(10.0, 200.0)
        self._sf_screen_w_cm.setValue(52.7)
        self._sf_screen_w_cm.setDecimals(1)
        self._sf_screen_w_cm.setSuffix(" cm")
        self._sf_screen_w_cm.valueChanged.connect(self._update_sf_ppd_info)

        self._sf_view_dist = QDoubleSpinBox()
        self._sf_view_dist.setRange(10.0, 300.0)
        self._sf_view_dist.setValue(57.0)
        self._sf_view_dist.setDecimals(1)
        self._sf_view_dist.setSuffix(" cm")
        self._sf_view_dist.valueChanged.connect(self._update_sf_ppd_info)

        self._sf_cutoff_cpd = QDoubleSpinBox()
        self._sf_cutoff_cpd.setRange(0.1, 60.0)
        self._sf_cutoff_cpd.setValue(6.0)
        self._sf_cutoff_cpd.setDecimals(1)
        self._sf_cutoff_cpd.setSuffix(" cpd")

        self._sf_cutoff_high_cpd = QDoubleSpinBox()
        self._sf_cutoff_high_cpd.setRange(0.1, 60.0)
        self._sf_cutoff_high_cpd.setValue(18.0)
        self._sf_cutoff_high_cpd.setDecimals(1)
        self._sf_cutoff_high_cpd.setSuffix(" cpd")

        self._sf_order = QSpinBox()
        self._sf_order.setRange(1, 12)
        self._sf_order.setValue(4)

        self._sf_ppd_info = QLabel("PPD: — | CPI: —")
        self._sf_ppd_info.setStyleSheet("color:#9CA3AF;font-size:11px;")
        self._update_sf_ppd_info()

        sf_batch_w = QWidget()
        sf_batch_w.setObjectName("sectionRowShell")
        sfb_lay = QVBoxLayout(sf_batch_w)
        sfb_lay.setContentsMargins(0,0,0,0)
        sfb_lay.setSpacing(6)

        def _mk_label(text: str):
            lbl = QLabel(text)
            lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            return lbl

        def _set_expanding(w):
            w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            return w

        row0 = QHBoxLayout()
        row0.addWidget(_mk_label(tr("editor_sf_mode")))
        row0.addWidget(self._sf_batch_combo, 1)
        sfb_lay.addLayout(row0)

        row1 = QHBoxLayout()
        left1 = QHBoxLayout()
        left1.addWidget(_mk_label(tr("editor_sf_screen_w_px")))
        left1.addWidget(_set_expanding(self._sf_screen_w_px))
        right1 = QHBoxLayout()
        right1.addWidget(_mk_label(tr("editor_sf_screen_w_cm")))
        right1.addWidget(_set_expanding(self._sf_screen_w_cm))
        row1.addLayout(left1, 1)
        row1.addLayout(right1, 1)
        sfb_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(_mk_label(tr("editor_sf_view_dist")))
        row2.addWidget(_set_expanding(self._sf_view_dist), 1)
        sfb_lay.addLayout(row2)

        row3 = QHBoxLayout()
        left3 = QHBoxLayout()
        left3.addWidget(_mk_label(tr("editor_sf_cutoff_cpd")))
        left3.addWidget(_set_expanding(self._sf_cutoff_cpd))
        right3 = QHBoxLayout()
        right3.addWidget(_mk_label(tr("editor_sf_cutoff_high_cpd")))
        right3.addWidget(_set_expanding(self._sf_cutoff_high_cpd))
        row3.addLayout(left3, 1)
        row3.addLayout(right3, 1)
        sfb_lay.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(_mk_label(tr("editor_sf_order")))
        row4.addWidget(_set_expanding(self._sf_order))
        row4.addStretch()
        row4.addWidget(self._sf_ppd_info)
        sfb_lay.addLayout(row4)

        self._sf_grp = SectionGroup(tr("editor_spatial_frequency"))
        grp_lay = QVBoxLayout(self._sf_grp)
        grp_lay.addWidget(self._chk_sf)
        grp_lay.addWidget(sf_single_w)
        grp_lay.addWidget(sf_batch_w)
        
        self._single_widgets.append(sf_single_w)
        self._batch_widgets.append(sf_batch_w)
        layout.addWidget(self._sf_grp)

    def _create_csf_ui(self, layout):
        self._chk_csf = ToggleSwitch(tr("editor_csf"), active_track_color="#F97316")
        self._chk_csf.toggled.connect(self._request_preview)
        self._csf_peak = QSpinBox()
        self._csf_peak.setRange(1, 20)
        self._csf_peak.setValue(6)
        self._csf_peak.setSuffix(" cpd")
        
        csf_lay = QHBoxLayout()
        self._csf_peak_lbl = QLabel(tr("editor_peak_freq"))
        csf_lay.addWidget(self._csf_peak_lbl)
        csf_lay.addWidget(self._csf_peak)
        csf_lay.addStretch()
        
        self._csf_grp = SectionGroup(tr("editor_csf_group"))
        grp_lay = QVBoxLayout(self._csf_grp)
        grp_lay.addWidget(self._chk_csf)
        grp_lay.addLayout(csf_lay)
        layout.addWidget(self._csf_grp)

    def _create_gabor_ui(self, layout):
        self._chk_gabor = ToggleSwitch(tr("editor_gabor_filter"), active_track_color="#F97316")
        self._chk_gabor.toggled.connect(self._request_preview)
        
        self._gabor_theta = QSpinBox()
        self._gabor_theta.setRange(0, 180)
        self._gabor_theta.setValue(0)
        self._gabor_theta.setSuffix("°")
        self._gabor_freq = QDoubleSpinBox()
        self._gabor_freq.setRange(0.05, 0.5)
        self._gabor_freq.setValue(0.15)
        self._gabor_freq.setSingleStep(0.05)
        
        gabor_lay = QHBoxLayout()
        self._gabor_angle_lbl = QLabel(tr("editor_angle"))
        gabor_lay.addWidget(self._gabor_angle_lbl)
        gabor_lay.addWidget(self._gabor_theta)
        self._gabor_freq_lbl = QLabel(tr("editor_frequency"))
        gabor_lay.addWidget(self._gabor_freq_lbl)
        gabor_lay.addWidget(self._gabor_freq)
        gabor_lay.addStretch()

        self._gabor_grp = SectionGroup(tr("editor_gabor_group"))
        grp_lay = QVBoxLayout(self._gabor_grp)
        grp_lay.addWidget(self._chk_gabor)
        grp_lay.addLayout(gabor_lay)
        layout.addWidget(self._gabor_grp)

    def _create_dog_ui(self, layout):
        self._chk_dog = ToggleSwitch(tr("editor_dog"), active_track_color="#06B6D4")
        self._chk_dog.toggled.connect(self._request_preview)
        
        self._dog_sigma1 = QDoubleSpinBox()
        self._dog_sigma1.setRange(0.5, 5.0)
        self._dog_sigma1.setValue(1.0)
        self._dog_sigma1.setSingleStep(0.5)
        self._dog_sigma2 = QDoubleSpinBox()
        self._dog_sigma2.setRange(0.5, 10.0)
        self._dog_sigma2.setValue(2.0)
        self._dog_sigma2.setSingleStep(0.5)

        dog_lay = QHBoxLayout()
        self._dog_sigma1_lbl = QLabel(tr("editor_sigma1"))
        dog_lay.addWidget(self._dog_sigma1_lbl)
        dog_lay.addWidget(self._dog_sigma1)
        self._dog_sigma2_lbl = QLabel(tr("editor_sigma2"))
        dog_lay.addWidget(self._dog_sigma2_lbl)
        dog_lay.addWidget(self._dog_sigma2)
        dog_lay.addStretch()

        self._dog_grp = SectionGroup(tr("editor_dog_group"))
        grp_lay = QVBoxLayout(self._dog_grp)
        grp_lay.addWidget(self._chk_dog)
        grp_lay.addLayout(dog_lay)
        layout.addWidget(self._dog_grp)

    def _create_noise_ui(self, layout):
        self._chk_noise = ToggleSwitch(tr("editor_noise_add"), active_track_color="#8B5CF6")
        self._chk_noise.toggled.connect(self._request_preview)
        self._noise_combo = QComboBox()
        self._noise_combo.addItems([tr("editor_noise_gaussian"), tr("editor_noise_salt_pepper")])
        self._noise_slider = QSlider(Qt.Orientation.Horizontal)
        self._noise_slider.setRange(0, 100)
        self._noise_slider.setValue(10)
        self._noise_val = QLabel("10")
        self._noise_slider.valueChanged.connect(lambda v: self._noise_val.setText(str(v)))

        noise_lay = QHBoxLayout()
        noise_lay.addWidget(self._chk_noise)
        noise_lay.addWidget(self._noise_combo)
        noise_lay.addWidget(self._noise_slider)
        noise_lay.addWidget(self._noise_val)
        noise_lay.addStretch()

        self._noise_grp = SectionGroup(tr("editor_noise"))
        grp_lay = QVBoxLayout(self._noise_grp)
        grp_lay.addLayout(noise_lay)
        layout.addWidget(self._noise_grp)

    def _create_padding_ui(self, layout):
        self._chk_pad = ToggleSwitch(tr("editor_padding"), active_track_color="#3B82F6")
        self._chk_pad.toggled.connect(self._request_preview)
        self._pad_w = QSpinBox()
        self._pad_w.setRange(100, 8000)
        self._pad_w.setValue(1920)
        self._pad_w.setSuffix(" px")
        self._pad_h = QSpinBox()
        self._pad_h.setRange(100, 8000)
        self._pad_h.setValue(1080)
        self._pad_h.setSuffix(" px")
        
        pad_size_w = QWidget()
        pad_size_w.setObjectName("sectionRowShell")
        pad_size_lay = QHBoxLayout(pad_size_w)
        pad_size_lay.setContentsMargins(0,0,0,0)
        self._pad_w_lbl = QLabel(tr("editor_pad_width"))
        self._pad_h_lbl = QLabel(tr("editor_pad_height"))
        pad_size_lay.addWidget(self._pad_w_lbl)
        pad_size_lay.addWidget(self._pad_w)
        pad_size_lay.addWidget(self._pad_h_lbl)
        pad_size_lay.addWidget(self._pad_h)
        pad_size_w.setEnabled(False)
        self._chk_pad.toggled.connect(pad_size_w.setEnabled)

        self._pad_grp = SectionGroup(tr("editor_padding_group"))
        grp_lay = QVBoxLayout(self._pad_grp)
        grp_lay.addWidget(self._chk_pad)
        grp_lay.addWidget(pad_size_w)
        layout.addWidget(self._pad_grp)

    # =====================================================================
    # EVENT HANDLERS VE YARDIMCI FONKSİYONLAR
    # =====================================================================
    def set_mode(self, mode: FileMode | int):
        """
        [AI_AGENT_NOTE]: Toggles visibility of UI elements based on processing mode.
        Single mode shows preview capabilities and sliders. Batch mode shows spinboxes and output folder selection.
        ModeToggle 0/1 değerleri ``FileMode`` enum'a çevrilir.
        """
        if isinstance(mode, int):
            mode = FileMode.BATCH if mode == BatchSingleMode.BATCH else FileMode.SINGLE
        self._mode = mode
        if mode == FileMode.BATCH:
            self._folder_row.setVisible(True)
            self._out_row.setVisible(True)
            self._file_row.setVisible(False)
            
            self._btn_preview.setVisible(False)
            self._btn_run.setVisible(True)
            for w in self._single_widgets: w.setVisible(False)
            for w in self._batch_widgets:  w.setVisible(True)
        else:
            self._folder_row.setVisible(False)
            self._out_row.setVisible(False)
            self._file_row.setVisible(True)
            
            self._btn_preview.setVisible(True)
            self._btn_run.setVisible(False)
            for w in self._single_widgets: w.setVisible(True)
            for w in self._batch_widgets:  w.setVisible(False)
        self._sync_preview_empty_hint()

    def _get_params(self):
        """
        [AI_AGENT NOTE]: Serializes the entire UI state into a flat dictionary.
        Also builds a 'pipeline' list representing active filters in order.
        """
        # Aktif filtrelerden pipeline listesi oluştur
        pipeline = []
        
        if self._chk_sf.isChecked():
            if self._mode == FileMode.SINGLE:
                pipeline.append({"name": "Spatial Frequency", "type": "sf", "params": {"val": float(self._sf_single_slider.value())}})
            else:
                pipeline.append({"name": "Spatial Frequency", "type": "sf", "params": {
                    "mode": self._sf_batch_combo.currentIndex(),
                    "screen_w_px": self._sf_screen_w_px.value(),
                    "screen_w_cm": self._sf_screen_w_cm.value(),
                    "view_dist_cm": self._sf_view_dist.value(),
                    "cutoff_cpd": self._sf_cutoff_cpd.value(),
                    "cutoff_high_cpd": self._sf_cutoff_high_cpd.value(),
                    "order": self._sf_order.value(),
                }})
        if self._chk_lum.isChecked():
            pipeline.append({"name": "Luminance", "type": "lum", "params": {"val": float(self._lum_single_slider.value()) if self._mode == FileMode.SINGLE else self._lum_batch_spin.value(), "auto": self._lum_batch_auto.isChecked()}})
        if self._chk_rms.isChecked():
            pipeline.append({"name": "RMS Contrast", "type": "rms", "params": {"val": self._rms_single_slider.value() / 100.0 if self._mode == FileMode.SINGLE else self._rms_batch_spin.value(), "auto": self._rms_batch_auto.isChecked()}})
        if self._chk_sat.isChecked():
            pipeline.append({"name": "Saturation", "type": "sat", "params": {"val": self._sat_single_slider.value() / 100.0}})
        if self._chk_rgb.isChecked():
            pipeline.append({"name": "RGB Adjust", "type": "rgb", "params": {"r": self._r_slider.value(), "g": self._g_slider.value(), "b": self._b_slider.value()}})
        if self._chk_gamma.isChecked():
            pipeline.append({"name": "Gamma", "type": "gamma", "params": {"val": self._gamma_spin.value()}})
        if self._chk_gray.isChecked():
            pipeline.append({"name": "Grayscale", "type": "grayscale", "params": {}})
        if self._chk_pad.isChecked():
            pipeline.append({"name": "Padding", "type": "padding", "params": {"width": self._pad_w.value(), "height": self._pad_h.value()}})
        if self._chk_noise.isChecked():
            pipeline.append({"name": f"Noise ({self._noise_combo.currentText()})", "type": "noise", "params": {"type": self._noise_combo.currentText(), "intensity": self._noise_slider.value()}})
        if self._chk_gabor.isChecked():
            pipeline.append({"name": "Gabor", "type": "gabor", "params": {"theta": self._gabor_theta.value(), "freq": self._gabor_freq.value()}})
        if self._chk_dog.isChecked():
            pipeline.append({"name": "DoG", "type": "dog", "params": {"sigma1": self._dog_sigma1.value(), "sigma2": self._dog_sigma2.value()}})
        if self._chk_csf.isChecked():
            pipeline.append({"name": "CSF", "type": "csf", "params": {"peak": self._csf_peak.value()}})
        if self._chk_lms.isChecked():
            pipeline.append({"name": "LMS", "type": "lms", "params": {"channel": self._lms_combo.currentIndex()}})
        if self._chk_weber.isChecked():
            pipeline.append({"name": "Weber", "type": "weber", "params": {"i0": self._weber_i0.value()}})
        if self._chk_michelson.isChecked():
            pipeline.append({"name": "Michelson", "type": "michelson", "params": {"window": self._michelson_window.value()}})
        if self._chk_chromatic.isChecked():
            pipeline.append({"name": "Chromatic", "type": "chromatic", "params": {"temp": self._chrom_temp.value()}})
        if self._chk_simultaneous.isChecked():
            pipeline.append({"name": "Simultaneous Contrast", "type": "simultaneous", "params": {"radius": self._sim_radius.value()}})
        
        # Pipeline listesini UI'da güncelle
        self._update_pipeline_list(pipeline)
        
        return {
            "single_path": self._file_row.text(),
            "folder_path": self._folder_row.text(),
            "out_dir":     self._out_row.text(),
            "pipeline":    pipeline,  # Filtre zinciri
            # Mevcut parametreler (geriye uyumluluk)
            "do_sf":            self._chk_sf.isChecked(),
            "sf_val":           float(self._sf_single_slider.value()),
            "sf_batch_mode":    self._sf_batch_combo.currentIndex() + 1,
            "sf_screen_w_px":   self._sf_screen_w_px.value(),
            "sf_screen_w_cm":   self._sf_screen_w_cm.value(),
            "sf_view_dist_cm":  self._sf_view_dist.value(),
            "sf_cutoff_cpd":    self._sf_cutoff_cpd.value(),
            "sf_cutoff_high_cpd": self._sf_cutoff_high_cpd.value(),
            "sf_order":         self._sf_order.value(),
            "do_lum":      self._chk_lum.isChecked(),
            "auto_lum":    self._lum_batch_auto.isChecked(),
            "lum_val":     float(self._lum_single_slider.value()) if self._mode == FileMode.SINGLE else self._lum_batch_spin.value(),
            "do_rms":      self._chk_rms.isChecked(),
            "auto_rms":    self._rms_batch_auto.isChecked(),
            "rms_val":     self._rms_single_slider.value() / 100.0 if self._mode == FileMode.SINGLE else self._rms_batch_spin.value(),
            "do_sat":      self._chk_sat.isChecked(),
            "sat_val":     self._sat_single_slider.value() / 100.0,
            "do_rgb":      self._chk_rgb.isChecked(),
            "r_val":       self._r_slider.value(),
            "g_val":       self._g_slider.value(),
            "b_val":       self._b_slider.value(),
            "do_gamma":    self._chk_gamma.isChecked(),
            "gamma_val":   self._gamma_spin.value(),
            "do_grayscale": self._chk_gray.isChecked(),
            "do_padding":  self._chk_pad.isChecked(),
            "pad_width":   self._pad_w.value(),
            "pad_height":  self._pad_h.value(),
            "pad_color":   [128, 128, 128],
            "do_noise":    self._chk_noise.isChecked(),
            "noise_type":  self._noise_combo.currentText(),
            "noise_intensity": self._noise_slider.value(),
            # Visual Perception Science
            "do_gabor":    self._chk_gabor.isChecked(),
            "gabor_theta": self._gabor_theta.value(),
            "gabor_freq":  self._gabor_freq.value(),
            "do_dog":      self._chk_dog.isChecked(),
            "dog_sigma1":  self._dog_sigma1.value(),
            "dog_sigma2":  self._dog_sigma2.value(),
            "do_csf":      self._chk_csf.isChecked(),
            "csf_peak":    self._csf_peak.value(),
            "do_lms":      self._chk_lms.isChecked(),
            "lms_channel": self._lms_combo.currentIndex(),
            # Kontrast Metrikleri
            "do_weber":    self._chk_weber.isChecked(),
            "weber_i0":    self._weber_i0.value(),
            "do_michelson": self._chk_michelson.isChecked(),
            "michelson_window": self._michelson_window.value(),
            "do_chromatic": self._chk_chromatic.isChecked(),
            "chrom_temp":  self._chrom_temp.value(),
            "do_simultaneous": self._chk_simultaneous.isChecked(),
            "sim_radius":  self._sim_radius.value(),
        }
    
    def _update_pipeline_list(self, pipeline: list):
        """Pipeline listesini UI'da güncelle"""
        self._pipeline_list.clear()
        for i, filt in enumerate(pipeline, 1):
            self._pipeline_list.addItem(f"{i}. {filt['name']}")

    def _on_file_selected(self, text: str):
        """Dosya seçildiğinde otomatik önizleme yap"""
        if self._mode == FileMode.SINGLE and text and Path(text).is_file():
            self._start_worker(is_preview=True)

    def _request_preview(self):
        if self._mode != FileMode.SINGLE: return
        p = self._file_row.text()
        if not p or not Path(p).is_file(): return
        self._start_worker(is_preview=True)

    def _on_run_clicked(self):
        if self._mode == FileMode.BATCH and (not self._folder_row.text() or not self._out_row.text()):
            QMessageBox.warning(self, tr("warning_title"), tr("editor_select_folders"))
            return
        self._start_worker(is_preview=False)

    def _on_cancel(self):
        self._runner.cancel_and_wait()
        self._btn_run.setEnabled(True)
        self._btn_cancel.setVisible(False)
        event_bus.publish("worker.cancelled", {"panel": "editor"})

    def _start_worker(self, is_preview: bool = False):
        """
        [AI_AGENT_NOTE]: Safely starts the QThread.
        Hooks up signals (log_message, progress, preview_ready) to their respective UI slots.
        """
        if self._runner.is_running():
            self._runner.cancel_and_wait()

        params = self._get_params()

        self._editor_last_run_preview = is_preview
        self._last_input_path = (
            params.get("single_path", "")
            if self._mode == FileMode.SINGLE
            else params.get("folder_path", "")
        )

        worker = EditorWorker(self._mode, is_preview, params)
        self._runner.start(
            worker,
            bind_signals=self._bind_worker_signals,
            on_thread_finished=self._on_thread_finished,
        )

        if not is_preview:
            self._btn_run.setEnabled(False)
            self._btn_cancel.setVisible(True)
        event_bus.publish("worker.started", {"panel": "editor", "preview": is_preview})

    def _bind_worker_signals(self, worker: EditorWorker):
        worker.log_message.connect(self._on_log)
        worker.progress.connect(self._on_progress)
        worker.preview_ready.connect(self._on_preview_ready)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_error)

    def _on_thread_finished(self):
        from domain.use_cases.worker_fs import list_supported_image_files
        input_path = getattr(self, "_last_input_path", None)
        processed = 0
        if input_path:
            try:
                p = Path(str(input_path))
                if p.is_file():
                    processed = 1
                elif p.is_dir():
                    processed = len(list_supported_image_files(p))
            except Exception:
                processed = 0
        event_bus.publish(
            "worker.finished",
            {
                "panel": "editor",
                "preview": getattr(self, "_editor_last_run_preview", False),
                "processed": processed,
                "total": processed,
                "errors": 0,
                "error": None,
                "bytes_input": measure_input_bytes(input_path),
            },
        )

    def _on_log(self, msg: str, level: str):
        self._log.append_log(msg, level)
        self.message_logged.emit(msg, level)  # Master log entegrasyonu

    def _on_progress(self, pct: int):
        self._prog.setValue(pct)

    def _on_preview_ready(self, qimg):
        pix = QPixmap.fromImage(qimg)
        w = max(self._preview_image.width(), 400)
        h = max(self._preview_image.height(), 350)
        self._preview_image.setPixmap(
            pix.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self._sync_preview_empty_hint()
        # Kaydet butonunu göster
        self._btn_save_current.setVisible(True)

    def _on_finished(self, success: bool):
        self._btn_run.setEnabled(True)
        self._btn_cancel.setVisible(False)
        self._prog.setValue(100 if success else 0)

    def _on_error(self, err: str):
        self._log.append_log(tr("editor_error").format(error=err), "err")
        self.message_logged.emit(tr("editor_error").format(error=err), "err")  # Master log
        self._btn_run.setEnabled(True)
        self._btn_cancel.setVisible(False)

    def _save_current_image(self):
        """Mevcut önizleme görselini kaydet"""
        pix0 = self._preview_image.pixmap()
        if pix0 is None or pix0.isNull():
            QMessageBox.warning(self, tr("warning_title"), tr("editor_no_preview"))
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("editor_save_dialog_title"),
            "",
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;BMP (*.bmp);;TIFF (*.tiff *.tif);;WebP (*.webp)"
        )
        
        if not file_path:
            return
        
        # Format belirleme
        ext = Path(file_path).suffix.lower()
        if ext in ('.jpg', '.jpeg'):
            fmt = "JPEG"
        elif ext == '.png':
            fmt = "PNG"
        elif ext == '.bmp':
            fmt = "BMP"
        elif ext in ('.tiff', '.tif'):
            fmt = "TIFF"
        elif ext == '.webp':
            fmt = "WEBP"
        else:
            fmt = "PNG"  # Varsayılan
        
        # Kaydet
        if self._preview_image.pixmap().save(file_path, fmt):
            self._log.append_log(tr("editor_saved").format(name=Path(file_path).name), "ok")
            self.message_logged.emit(tr("editor_saved").format(name=Path(file_path).name), "ok")  # Master log
        else:
            self._log.append_log(tr("editor_save_failed").format(name=Path(file_path).name), "err")
            self.message_logged.emit(tr("editor_save_failed").format(name=Path(file_path).name), "err")

    def get_params(self) -> dict:
        params = self._get_params()
        params["mode"] = file_mode_to_json(self._mode)
        return params

    def set_params(self, p: dict):
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p["mode"]))
        if "folder_path" in p:
            self._folder_row.setText(str(p.get("folder_path") or ""))
        if "single_path" in p:
            self._file_row.setText(str(p.get("single_path") or ""))
        if "out_dir" in p:
            self._out_row.setText(str(p.get("out_dir") or ""))
        if "do_sf" in p:          self._chk_sf.setChecked(p["do_sf"])
        if "sf_val" in p:         self._sf_single_slider.setValue(int(p["sf_val"]))
        if "sf_batch_mode" in p:
            bm = p["sf_batch_mode"]
            self._sf_batch_combo.setCurrentIndex(max(0, bm - 1) if isinstance(bm, int) else 0)
        if "sf_batch_val" in p and hasattr(self, "_sf_batch_val"):
            self._sf_batch_val.setValue(p["sf_batch_val"])
        if "sf_screen_w_px" in p:   self._sf_screen_w_px.setValue(int(p["sf_screen_w_px"]))
        if "sf_screen_w_cm" in p:   self._sf_screen_w_cm.setValue(float(p["sf_screen_w_cm"]))
        if "sf_view_dist_cm" in p:  self._sf_view_dist.setValue(float(p["sf_view_dist_cm"]))
        if "sf_cutoff_cpd" in p:    self._sf_cutoff_cpd.setValue(float(p["sf_cutoff_cpd"]))
        if "sf_cutoff_high_cpd" in p: self._sf_cutoff_high_cpd.setValue(float(p["sf_cutoff_high_cpd"]))
        if "sf_order" in p:         self._sf_order.setValue(int(p["sf_order"]))
        if "do_lum" in p:         self._chk_lum.setChecked(p["do_lum"])
        if "auto_lum" in p:       self._lum_batch_auto.setChecked(p["auto_lum"])
        if "lum_val" in p:
            self._lum_single_slider.setValue(int(p["lum_val"]))
            self._lum_batch_spin.setValue(p["lum_val"])
        if "do_rms" in p:         self._chk_rms.setChecked(p["do_rms"])
        if "auto_rms" in p:       self._rms_batch_auto.setChecked(p["auto_rms"])
        if "rms_val" in p:
            self._rms_single_slider.setValue(int(p["rms_val"] * 100))
            self._rms_batch_spin.setValue(p["rms_val"])
        if "do_sat" in p:         self._chk_sat.setChecked(p["do_sat"])
        if "sat_val" in p:        self._sat_single_slider.setValue(int(p["sat_val"] * 100))
        if "do_rgb" in p:         self._chk_rgb.setChecked(p["do_rgb"])
        if "r_val" in p:          self._r_slider.setValue(p["r_val"])
        if "g_val" in p:          self._g_slider.setValue(p["g_val"])
        if "b_val" in p:          self._b_slider.setValue(p["b_val"])
        if "do_gamma" in p:       self._chk_gamma.setChecked(p["do_gamma"])
        if "gamma_val" in p:      self._gamma_spin.setValue(p["gamma_val"])
        if "do_grayscale" in p:   self._chk_gray.setChecked(p["do_grayscale"])
        if "do_padding" in p:     self._chk_pad.setChecked(p["do_padding"])
        if "pad_width" in p:      self._pad_w.setValue(p["pad_width"])
        if "pad_height" in p:     self._pad_h.setValue(p["pad_height"])
        if "do_noise" in p:       self._chk_noise.setChecked(p["do_noise"])
        if "noise_type" in p:     self._noise_combo.setCurrentText(p["noise_type"])
        if "noise_intensity" in p: self._noise_slider.setValue(p["noise_intensity"])
        if "do_gabor" in p:       self._chk_gabor.setChecked(p["do_gabor"])
        if "gabor_theta" in p:    self._gabor_theta.setValue(p["gabor_theta"])
        if "gabor_freq" in p:     self._gabor_freq.setValue(p["gabor_freq"])
        if "do_dog" in p:         self._chk_dog.setChecked(p["do_dog"])
        if "dog_sigma1" in p:     self._dog_sigma1.setValue(p["dog_sigma1"])
        if "dog_sigma2" in p:     self._dog_sigma2.setValue(p["dog_sigma2"])
        if "do_csf" in p:         self._chk_csf.setChecked(p["do_csf"])
        if "csf_peak" in p:       self._csf_peak.setValue(p["csf_peak"])
        if "do_lms" in p:         self._chk_lms.setChecked(p["do_lms"])
        if "lms_channel" in p:    self._lms_combo.setCurrentIndex(p["lms_channel"])
        if "do_weber" in p:       self._chk_weber.setChecked(p["do_weber"])
        if "weber_i0" in p:       self._weber_i0.setValue(p["weber_i0"])
        if "do_michelson" in p:   self._chk_michelson.setChecked(p["do_michelson"])
        if "michelson_window" in p: self._michelson_window.setValue(p["michelson_window"])
        if "do_chromatic" in p:   self._chk_chromatic.setChecked(p["do_chromatic"])
        if "chrom_temp" in p:     self._chrom_temp.setValue(p["chrom_temp"])
        if "do_simultaneous" in p: self._chk_simultaneous.setChecked(p["do_simultaneous"])
        if "sim_radius" in p:     self._sim_radius.setValue(p["sim_radius"])

    def _refresh_labels(self):
        """
        [AI_AGENT_NOTE]: Called by translation system. Avoided using generic hasattr over buttons to prevent translation bugs.
        """
        if hasattr(self, '_hdr'):
            self._hdr.setText(tr("editor_title"))
        if hasattr(self, '_preset_block') and hasattr(self._preset_block, 'refresh_labels'):
            self._preset_block.refresh_labels()
        
        if hasattr(self, '_folder_row'):
            self._folder_row.setLabel(tr("editor_input"))
            self._folder_row.setPlaceholderText(tr("editor_input_placeholder"))
        if hasattr(self, '_file_row'):
            self._file_row.setLabel(tr("hash_file_label"))
            self._file_row.setPlaceholderText(tr("editor_file_placeholder"))
        if hasattr(self, '_out_row'):
            self._out_row.setLabel(tr("editor_output"))
            self._out_row.setPlaceholderText(tr("editor_output_placeholder"))
            
        if hasattr(self, '_chk_sf'): self._chk_sf.setText(tr("editor_spatial_frequency"))
        if hasattr(self, '_chk_lum'): self._chk_lum.setText(tr("editor_luminance"))
        if hasattr(self, '_chk_sat'): self._chk_sat.setText(tr("editor_saturation"))
        if hasattr(self, '_chk_rgb'): self._chk_rgb.setText(tr("editor_rgb_channels"))
        if hasattr(self, '_chk_gamma'): self._chk_gamma.setText(tr("editor_gamma_correction"))
        if hasattr(self, '_chk_gray'): self._chk_gray.setText(tr("editor_grayscale"))
        if hasattr(self, '_chk_pad'): self._chk_pad.setText(tr("editor_padding"))
        if hasattr(self, '_chk_rms'): self._chk_rms.setText(tr("editor_rms_contrast"))
        if hasattr(self, '_chk_gabor'): self._chk_gabor.setText(tr("editor_gabor_filter"))
        if hasattr(self, '_chk_dog'): self._chk_dog.setText(tr("editor_dog"))
        if hasattr(self, '_chk_noise'): self._chk_noise.setText(tr("editor_noise_add"))
        if hasattr(self, '_chk_csf'): self._chk_csf.setText(tr("editor_csf"))
        if hasattr(self, '_chk_weber'): self._chk_weber.setText(tr("editor_weber"))
        if hasattr(self, '_chk_michelson'): self._chk_michelson.setText(tr("editor_michelson"))
        if hasattr(self, '_chk_chromatic'): self._chk_chromatic.setText(tr("editor_chromatic"))
        if hasattr(self, '_chk_simultaneous'): self._chk_simultaneous.setText(tr("editor_simultaneous"))
        if hasattr(self, '_chk_lms'): self._chk_lms.setText(tr("editor_lms"))

        # Sekme (Tab) Başlıkları
        if hasattr(self, 'tabs'):
            self.tabs.setTabText(0, tr("editor_tab_light_contrast"))
            self.tabs.setTabText(1, tr("editor_tab_color"))
            self.tabs.setTabText(2, tr("editor_tab_neuro"))
            self.tabs.setTabText(3, tr("editor_tab_extras"))
        
        # SectionGroup Başlıkları - Tüm gruplar
        if hasattr(self, '_lum_grp'): self._lum_grp.setTitle(tr("editor_brightness_management"))
        if hasattr(self, '_rms_grp'): self._rms_grp.setTitle(tr("editor_contrast_management"))
        if hasattr(self, '_gamma_grp'): self._gamma_grp.setTitle(tr("editor_gamma"))
        if hasattr(self, '_weber_grp'): self._weber_grp.setTitle(tr("editor_weber_group"))
        if hasattr(self, '_michelson_grp'): self._michelson_grp.setTitle(tr("editor_michelson_group"))
        if hasattr(self, '_sim_grp'): self._sim_grp.setTitle(tr("editor_simultaneous_group"))
        if hasattr(self, '_sat_grp'): self._sat_grp.setTitle(tr("editor_color_management"))
        if hasattr(self, '_rgb_grp'): self._rgb_grp.setTitle(tr("editor_rgb_channels"))
        if hasattr(self, '_chrom_grp'): self._chrom_grp.setTitle(tr("editor_chromatic_group"))
        if hasattr(self, '_lms_grp'): self._lms_grp.setTitle(tr("editor_lms_group"))
        if hasattr(self, '_sf_grp'): self._sf_grp.setTitle(tr("editor_spatial_frequency"))
        if hasattr(self, '_csf_grp'): self._csf_grp.setTitle(tr("editor_csf_group"))
        if hasattr(self, '_noise_grp'): self._noise_grp.setTitle(tr("editor_noise"))
        if hasattr(self, '_gray_grp'): self._gray_grp.setTitle(tr("editor_grayscale_group"))
        if hasattr(self, '_gabor_grp'): self._gabor_grp.setTitle(tr("editor_gabor_group"))
        if hasattr(self, '_dog_grp'): self._dog_grp.setTitle(tr("editor_dog_group"))
        if hasattr(self, '_pad_grp'): self._pad_grp.setTitle(tr("editor_padding_group"))

        # Preview metinleri - her zaman çeviriyi uygula
        if hasattr(self, '_prev_lbl'): self._prev_lbl.setText(tr("editor_live_preview"))
        if hasattr(self, '_btn_preview'): self._btn_preview.setText(tr("editor_preview_refresh"))
        if hasattr(self, '_preview_empty_hint'):
            self._preview_empty_hint.setText(tr("editor_preview_empty_hint"))
        # Görsel yüklenmedi metni - pixmap yoksa gösterilecek metin
        if hasattr(self, '_preview_image'):
            pix = self._preview_image.pixmap()
            if pix is None or pix.isNull():
                self._preview_image.setText(tr("editor_no_image"))

        if hasattr(self, '_preview_empty_hint'):
            self._sync_preview_empty_hint()

        if hasattr(self, '_sf_blur_lbl'): self._sf_blur_lbl.setText(tr("editor_blur"))
        if hasattr(self, '_sf_sharp_lbl'): self._sf_sharp_lbl.setText(tr("editor_sharpen"))
        if hasattr(self, '_lum_dark_lbl'): self._lum_dark_lbl.setText(tr("editor_dark"))
        if hasattr(self, '_lum_bright_lbl'): self._lum_bright_lbl.setText(tr("editor_bright"))
        if hasattr(self, '_lum_target_lbl'): self._lum_target_lbl.setText(tr("editor_target_l"))
        if hasattr(self, '_sat_gray_lbl'): self._sat_gray_lbl.setText(tr("editor_gray"))
        if hasattr(self, '_sat_color_lbl'): self._sat_color_lbl.setText(tr("editor_colorful"))
        if hasattr(self, '_gamma_lbl'): self._gamma_lbl.setText(tr("editor_gamma_value"))
        if hasattr(self, '_gabor_angle_lbl'): self._gabor_angle_lbl.setText(tr("editor_angle"))
        if hasattr(self, '_gabor_freq_lbl'): self._gabor_freq_lbl.setText(tr("editor_frequency"))
        if hasattr(self, '_dog_sigma1_lbl'): self._dog_sigma1_lbl.setText(tr("editor_sigma1"))
        if hasattr(self, '_dog_sigma2_lbl'): self._dog_sigma2_lbl.setText(tr("editor_sigma2"))
        if hasattr(self, '_rms_low_lbl'): self._rms_low_lbl.setText(tr("editor_rms_low"))
        if hasattr(self, '_rms_high_lbl'): self._rms_high_lbl.setText(tr("editor_rms_high"))
        if hasattr(self, '_rms_target_lbl'): self._rms_target_lbl.setText(tr("editor_rms_target"))
        if hasattr(self, '_pad_w_lbl'): self._pad_w_lbl.setText(tr("editor_pad_width"))
        if hasattr(self, '_pad_h_lbl'): self._pad_h_lbl.setText(tr("editor_pad_height"))
        if hasattr(self, '_csf_peak_lbl'): self._csf_peak_lbl.setText(tr("editor_peak_freq"))
        if hasattr(self, '_weber_i0_lbl'): self._weber_i0_lbl.setText(tr("editor_reference_i0"))
        if hasattr(self, '_michelson_window_lbl'): self._michelson_window_lbl.setText(tr("editor_window_size"))
        if hasattr(self, '_chrom_temp_lbl'): self._chrom_temp_lbl.setText(tr("editor_temperature"))
        if hasattr(self, '_sim_radius_lbl'): self._sim_radius_lbl.setText(tr("editor_radius"))
        if hasattr(self, '_lms_channel_lbl'): self._lms_channel_lbl.setText(tr("editor_channel"))

        if hasattr(self, '_sf_batch_combo'):
            current = self._sf_batch_combo.currentIndex()
            self._sf_batch_combo.clear()
            self._sf_batch_combo.addItems([
                tr("editor_sf_control"),
                tr("editor_sf_lowpass"),
                tr("editor_sf_highpass"),
                tr("editor_sf_bandpass"),
            ])
            self._sf_batch_combo.setCurrentIndex(current)
        if hasattr(self, "_sf_screen_w_px_lbl"):
            self._sf_screen_w_px_lbl.setText(tr("editor_sf_screen_w_px"))
        if hasattr(self, "_sf_screen_w_cm_lbl"):
            self._sf_screen_w_cm_lbl.setText(tr("editor_sf_screen_w_cm"))
        if hasattr(self, "_sf_view_dist_lbl"):
            self._sf_view_dist_lbl.setText(tr("editor_sf_view_dist"))
        if hasattr(self, "_sf_cutoff_cpd_lbl"):
            self._sf_cutoff_cpd_lbl.setText(tr("editor_sf_cutoff_cpd"))
        if hasattr(self, "_sf_cutoff_high_cpd_lbl"):
            self._sf_cutoff_high_cpd_lbl.setText(tr("editor_sf_cutoff_high_cpd"))
        if hasattr(self, "_sf_order_lbl"):
            self._sf_order_lbl.setText(tr("editor_sf_order"))
        if hasattr(self, "_sf_lossless_lbl"):
            self._sf_lossless_lbl.setText(tr("editor_sf_lossless_note"))

        if hasattr(self, '_noise_combo'):
            curr_noise = self._noise_combo.currentIndex()
            self._noise_combo.clear()
            self._noise_combo.addItems([tr("editor_noise_gaussian"), tr("editor_noise_salt_pepper")])
            self._noise_combo.setCurrentIndex(curr_noise)

        if hasattr(self, '_lms_combo'):
            curr_lms = self._lms_combo.currentIndex()
            self._lms_combo.clear()
            self._lms_combo.addItems([tr("editor_lms_red_green"), tr("editor_lms_blue_yellow")])
            self._lms_combo.setCurrentIndex(curr_lms)

        # Buton Düzeltmeleri
        if hasattr(self, '_btn_run'): self._btn_run.setText(tr("editor_start"))
        if hasattr(self, '_btn_cancel'): self._btn_cancel.setText(tr("editor_cancel"))
        
        # Yeni UI Elemanları - Pipeline ve Kaydet
        if hasattr(self, '_btn_save_current'): self._btn_save_current.setText(tr("editor_save_current"))
        if hasattr(self, '_pipeline_lbl'): self._pipeline_lbl.setText(tr("editor_pipeline"))

    def _on_sf_mode_changed(self, index):
        """Batch SF modu değiştiğinde cutoff_high_cpd görünürlüğünü ayarla."""
        # Band-Pass (index 3) seçildiğinde üst kesme frekansı görünür
        if hasattr(self, '_sf_cutoff_high_cpd'):
            # Şimdilik her zaman görünür; ileride BPF'de özel davranış eklenebilir
            pass

    def _update_sf_ppd_info(self):
        """Ekran parametrelerinden PPD ve CPI hesapla, bilgi etiketini güncelle."""
        if not hasattr(self, '_sf_screen_w_px') or not hasattr(self, '_sf_screen_w_cm'):
            return
        try:
            import math
            w_px = self._sf_screen_w_px.value()
            w_cm = self._sf_screen_w_cm.value()
            d_cm = self._sf_view_dist.value()
            if w_cm > 0 and d_cm > 0:
                ppd = (w_px / w_cm) * d_cm * math.tan(math.pi / 180.0)
                cutoff = self._sf_cutoff_cpd.value()
                cpi = cutoff * (w_px / ppd) if ppd > 0 else 0.0
                self._sf_ppd_info.setText(f"PPD: {ppd:.1f} | CPI: {cpi:.1f}")
            else:
                self._sf_ppd_info.setText("PPD: — | CPI: —")
        except Exception:
            self._sf_ppd_info.setText("PPD: — | CPI: —")