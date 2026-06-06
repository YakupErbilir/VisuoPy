"""
Calculator Panel — Presentation layer for psychophysics calculations.

All business logic delegated to CalculatorService.
Follows PanelShell pattern with _apply_theme(), _apply_motion(), _setup_a11y().
"""
from __future__ import annotations

import json
from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QTabWidget, QLabel, QLineEdit, QPushButton,
    QDoubleSpinBox, QComboBox, QTextEdit, QFrame,
    QScrollArea, QApplication, QFileDialog, QListWidget,
    QListWidgetItem
)
from PySide6.QtCore import Qt

from utils.ui_components import PanelShell, SectionGroup, StyledButton, Divider
from utils.translations import tr
from application.services.calculator_service import CalculatorService, CalculationResult

class CalculatorPanel(PanelShell):
    """
    Psychophysics calculator panel with three calculation categories.
    
    [AI_AGENT_NOTE]:
    - Inherits PanelShell (scroll=True, title from translations)
    - Implements _apply_theme(), _apply_motion(), _setup_a11y()
    - Uses CalculatorService for all calculations
    - No direct domain math — all through service facade
    """
    
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent=parent,
            title=tr("menu_calculator"),
            scroll=True
        )
        
        # Application service — injected for testability
        self._service = CalculatorService()
        
        # Result history (in-memory)
        self._history: list[CalculationResult] = []
        self._last_result: Optional[CalculationResult] = None
        
        self._build_ui()
        self._apply_theme()
        self._setup_a11y()
        
        # Register for theme changes
        from utils.ui_components import register_theme_refresh_callback
        register_theme_refresh_callback(self._apply_theme)
    
    def _build_ui(self) -> None:
        """Construct panel content — no business logic here."""
        # Content layout comes from PanelShell._scroll_content
        root = self._scroll_content.layout()
        
        # Tab widget for four sections: 3 calculation categories + history
        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_spatial_tab(), tr("calc_spatial_tab"))
        self._tabs.addTab(self._build_timing_tab(), tr("calc_timing_tab"))
        self._tabs.addTab(self._build_lighting_tab(), tr("calc_lighting_tab"))
        self._tabs.addTab(self._build_history_tab(), tr("calc_history_tab"))
        root.addWidget(self._tabs)
        
        root.addStretch()
    
    def _build_spatial_tab(self) -> QWidget:
        """
        Spatial calculations tab:
        - Display info (auto-detect + manual override)
        - Visual angle calculator
        - PPD calculator
        """
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # Display info group
        display_grp = SectionGroup(tr("calc_display_info"))
        display_layout = QGridLayout(display_grp)
        display_layout.setContentsMargins(12, 28, 12, 12)
        
        # Auto-detect button
        self._btn_detect_display = StyledButton(
            tr("calc_detect_display"),
            variant="ghost"
        )
        self._btn_detect_display.clicked.connect(self._on_detect_display)
        display_layout.addWidget(self._btn_detect_display, 0, 0, 1, 2)
        
        # Resolution
        display_layout.addWidget(QLabel(tr("calc_resolution")), 1, 0)
        self._input_width_px = QLineEdit("1920")
        self._input_height_px = QLineEdit("1080")
        display_layout.addWidget(self._input_width_px, 1, 1)
        display_layout.addWidget(QLabel("x"), 1, 2)
        display_layout.addWidget(self._input_height_px, 1, 3)
        
        # Physical size
        display_layout.addWidget(QLabel(tr("calc_physical_width")), 2, 0)
        self._input_width_cm = QDoubleSpinBox()
        self._input_width_cm.setRange(1, 200)
        self._input_width_cm.setValue(52.7)
        self._input_width_cm.setSuffix(" cm")
        display_layout.addWidget(self._input_width_cm, 2, 1)
        
        # Viewing distance
        display_layout.addWidget(QLabel(tr("calc_distance")), 3, 0)
        self._input_distance_cm = QDoubleSpinBox()
        self._input_distance_cm.setRange(10, 500)
        self._input_distance_cm.setValue(57.3)
        self._input_distance_cm.setSuffix(" cm")
        display_layout.addWidget(self._input_distance_cm, 3, 1)
        
        layout.addWidget(display_grp)
        
        # Visual angle calculator
        angle_grp = SectionGroup(tr("calc_visual_angle"))
        angle_layout = QGridLayout(angle_grp)
        angle_layout.setContentsMargins(12, 28, 12, 12)
        
        angle_layout.addWidget(QLabel(tr("calc_stimulus_size")), 0, 0)
        self._input_stimulus_size = QDoubleSpinBox()
        self._input_stimulus_size.setRange(0.1, 100)
        self._input_stimulus_size.setValue(1.0)
        self._input_stimulus_size.setSuffix(" cm")
        angle_layout.addWidget(self._input_stimulus_size, 0, 1)
        
        self._btn_calc_angle = StyledButton(tr("calc_calculate"))
        self._btn_calc_angle.clicked.connect(self._on_calc_visual_angle)
        angle_layout.addWidget(self._btn_calc_angle, 1, 0, 1, 2)
        
        # Result display
        self._result_angle = QLabel("-")
        self._result_angle.setStyleSheet("font-size: 18px; font-weight: bold;")
        angle_layout.addWidget(self._result_angle, 2, 0, 1, 2)
        
        layout.addWidget(angle_grp)
        
        # PPD calculator
        ppd_grp = SectionGroup(tr("calc_pixels_per_degree"))
        ppd_layout = QGridLayout(ppd_grp)
        ppd_layout.setContentsMargins(12, 28, 12, 12)
        
        self._btn_calc_ppd = StyledButton(tr("calc_calculate"))
        self._btn_calc_ppd.clicked.connect(self._on_calc_ppd)
        ppd_layout.addWidget(self._btn_calc_ppd, 0, 0, 1, 2)
        
        self._result_ppd = QLabel("-")
        self._result_ppd.setStyleSheet("font-size: 18px; font-weight: bold;")
        ppd_layout.addWidget(self._result_ppd, 1, 0, 1, 2)
        
        layout.addWidget(ppd_grp)
        
        # Eccentricity calculator
        ecc_grp = SectionGroup(tr("calc_eccentricity"))
        ecc_layout = QGridLayout(ecc_grp)
        ecc_layout.setContentsMargins(12, 28, 12, 12)
        
        ecc_layout.addWidget(QLabel(tr("calc_stimulus_pos")), 0, 0)
        self._input_stim_x = QDoubleSpinBox()
        self._input_stim_x.setRange(0, 10000)
        self._input_stim_x.setValue(960)
        self._input_stim_x.setSuffix(" px")
        ecc_layout.addWidget(self._input_stim_x, 0, 1)
        self._input_stim_y = QDoubleSpinBox()
        self._input_stim_y.setRange(0, 10000)
        self._input_stim_y.setValue(540)
        self._input_stim_y.setSuffix(" px")
        ecc_layout.addWidget(self._input_stim_y, 0, 2)
        
        ecc_layout.addWidget(QLabel(tr("calc_fovea_pos")), 1, 0)
        self._input_fovea_x = QDoubleSpinBox()
        self._input_fovea_x.setRange(0, 10000)
        self._input_fovea_x.setValue(960)
        self._input_fovea_x.setSuffix(" px")
        ecc_layout.addWidget(self._input_fovea_x, 1, 1)
        self._input_fovea_y = QDoubleSpinBox()
        self._input_fovea_y.setRange(0, 10000)
        self._input_fovea_y.setValue(540)
        self._input_fovea_y.setSuffix(" px")
        ecc_layout.addWidget(self._input_fovea_y, 1, 2)
        
        ecc_layout.addWidget(QLabel(tr("calc_ppd_input")), 2, 0)
        self._input_ppd = QDoubleSpinBox()
        self._input_ppd.setRange(1, 200)
        self._input_ppd.setValue(37.0)
        ecc_layout.addWidget(self._input_ppd, 2, 1)
        
        self._btn_calc_ecc = StyledButton(tr("calc_calculate"))
        self._btn_calc_ecc.clicked.connect(self._on_calc_eccentricity)
        ecc_layout.addWidget(self._btn_calc_ecc, 3, 0, 1, 3)
        
        self._result_ecc = QLabel("-")
        self._result_ecc.setStyleSheet("font-size: 16px; font-weight: bold;")
        ecc_layout.addWidget(self._result_ecc, 4, 0, 1, 3)
        
        layout.addWidget(ecc_grp)
        
        layout.addStretch()
        return tab
    
    def _build_timing_tab(self) -> QWidget:
        """
        Timing calculations tab:
        - Frame duration
        - Frame drop detection (live test)
        - System lag estimation
        """
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # Frame info group
        frame_grp = SectionGroup(tr("calc_frame_info"))
        frame_layout = QGridLayout(frame_grp)
        frame_layout.setContentsMargins(12, 28, 12, 12)
        
        frame_layout.addWidget(QLabel(tr("calc_refresh_rate")), 0, 0)
        self._input_refresh_rate = QDoubleSpinBox()
        self._input_refresh_rate.setRange(30, 480)
        self._input_refresh_rate.setValue(60)
        self._input_refresh_rate.setSuffix(" Hz")
        frame_layout.addWidget(self._input_refresh_rate, 0, 1)
        
        frame_layout.addWidget(QLabel(tr("calc_desired_duration")), 1, 0)
        self._input_duration_ms = QDoubleSpinBox()
        self._input_duration_ms.setRange(1, 10000)
        self._input_duration_ms.setValue(50)
        self._input_duration_ms.setSuffix(" ms")
        frame_layout.addWidget(self._input_duration_ms, 1, 1)
        
        self._btn_calc_frame = StyledButton(tr("calc_calculate"))
        self._btn_calc_frame.clicked.connect(self._on_calc_frame_info)
        frame_layout.addWidget(self._btn_calc_frame, 2, 0, 1, 2)
        
        self._result_frame = QLabel("-")
        self._result_frame.setStyleSheet("font-size: 16px; font-weight: bold;")
        frame_layout.addWidget(self._result_frame, 3, 0, 1, 2)
        
        layout.addWidget(frame_grp)
        
        # Frame drop test
        fdrop_grp = SectionGroup(tr("calc_frame_drop_test"))
        fdrop_layout = QGridLayout(fdrop_grp)
        fdrop_layout.setContentsMargins(12, 28, 12, 12)
        
        fdrop_layout.addWidget(QLabel(tr("calc_test_duration")), 0, 0)
        self._input_fdrop_duration = QDoubleSpinBox()
        self._input_fdrop_duration.setRange(1, 60)
        self._input_fdrop_duration.setValue(5)
        self._input_fdrop_duration.setSuffix(" s")
        fdrop_layout.addWidget(self._input_fdrop_duration, 0, 1)
        
        self._btn_start_fdrop = StyledButton(tr("calc_start_test"))
        self._btn_start_fdrop.clicked.connect(self._on_start_frame_drop_test)
        fdrop_layout.addWidget(self._btn_start_fdrop, 1, 0, 1, 2)
        
        self._result_fdrop = QLabel("-")
        self._result_fdrop.setStyleSheet("font-size: 14px; font-weight: bold;")
        self._result_fdrop.setWordWrap(True)
        fdrop_layout.addWidget(self._result_fdrop, 2, 0, 1, 2)
        
        layout.addWidget(fdrop_grp)
        
        # System lag estimation
        lag_grp = SectionGroup(tr("calc_lag_estimation"))
        lag_layout = QGridLayout(lag_grp)
        lag_layout.setContentsMargins(12, 28, 12, 12)
        
        self._btn_calc_lag = StyledButton(tr("calc_estimate_lag"))
        self._btn_calc_lag.clicked.connect(self._on_estimate_lag)
        lag_layout.addWidget(self._btn_calc_lag, 0, 0, 1, 2)
        
        self._result_lag = QLabel("-")
        self._result_lag.setStyleSheet("font-size: 16px; font-weight: bold;")
        lag_layout.addWidget(self._result_lag, 1, 0, 1, 2)
        
        layout.addWidget(lag_grp)
        
        layout.addStretch()
        return tab
    
    def _build_lighting_tab(self) -> QWidget:
        """
        Lighting calculations tab:
        - Contrast (Michelson/Weber)
        - Gamma LUT
        - Ambient light assessment
        """
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # Contrast calculator
        contrast_grp = SectionGroup(tr("calc_contrast"))
        contrast_layout = QGridLayout(contrast_grp)
        contrast_layout.setContentsMargins(12, 28, 12, 12)
        
        contrast_layout.addWidget(QLabel(tr("calc_contrast_type")), 0, 0)
        self._combo_contrast_type = QComboBox()
        self._combo_contrast_type.addItems(["Michelson", "Weber"])
        contrast_layout.addWidget(self._combo_contrast_type, 0, 1)
        
        contrast_layout.addWidget(QLabel(tr("calc_lum_max")), 1, 0)
        self._input_lum_max = QDoubleSpinBox()
        self._input_lum_max.setRange(0, 1000)
        self._input_lum_max.setValue(100)
        contrast_layout.addWidget(self._input_lum_max, 1, 1)
        
        contrast_layout.addWidget(QLabel(tr("calc_lum_min")), 2, 0)
        self._input_lum_min = QDoubleSpinBox()
        self._input_lum_min.setRange(0, 1000)
        self._input_lum_min.setValue(0)
        contrast_layout.addWidget(self._input_lum_min, 2, 1)
        
        self._btn_calc_contrast = StyledButton(tr("calc_calculate"))
        self._btn_calc_contrast.clicked.connect(self._on_calc_contrast)
        contrast_layout.addWidget(self._btn_calc_contrast, 3, 0, 1, 2)
        
        self._result_contrast = QLabel("-")
        self._result_contrast.setStyleSheet("font-size: 18px; font-weight: bold;")
        contrast_layout.addWidget(self._result_contrast, 4, 0, 1, 2)
        
        layout.addWidget(contrast_grp)
        
        # Gamma LUT generator
        gamma_grp = SectionGroup(tr("calc_gamma_lut"))
        gamma_layout = QGridLayout(gamma_grp)
        gamma_layout.setContentsMargins(12, 28, 12, 12)
        
        gamma_layout.addWidget(QLabel(tr("calc_gamma_value")), 0, 0)
        self._input_gamma = QDoubleSpinBox()
        self._input_gamma.setRange(0.5, 4.0)
        self._input_gamma.setValue(2.2)
        self._input_gamma.setSingleStep(0.1)
        gamma_layout.addWidget(self._input_gamma, 0, 1)
        
        gamma_layout.addWidget(QLabel(tr("calc_bit_depth")), 1, 0)
        self._combo_bit_depth = QComboBox()
        self._combo_bit_depth.addItems(["8", "10"])
        gamma_layout.addWidget(self._combo_bit_depth, 1, 1)
        
        gamma_layout.addWidget(QLabel(tr("calc_lut_levels")), 2, 0)
        self._input_lut_levels = QDoubleSpinBox()
        self._input_lut_levels.setRange(2, 1024)
        self._input_lut_levels.setValue(256)
        self._input_lut_levels.setDecimals(0)
        gamma_layout.addWidget(self._input_lut_levels, 2, 1)
        
        self._btn_calc_gamma = StyledButton(tr("calc_generate_lut"))
        self._btn_calc_gamma.clicked.connect(self._on_calc_gamma_lut)
        gamma_layout.addWidget(self._btn_calc_gamma, 3, 0, 1, 2)
        
        self._result_gamma = QLabel("-")
        self._result_gamma.setStyleSheet("font-size: 14px; font-weight: bold;")
        self._result_gamma.setWordWrap(True)
        gamma_layout.addWidget(self._result_gamma, 4, 0, 1, 2)
        
        layout.addWidget(gamma_grp)
        
        # Ambient assessment
        ambient_grp = SectionGroup(tr("calc_ambient"))
        ambient_layout = QGridLayout(ambient_grp)
        ambient_layout.setContentsMargins(12, 28, 12, 12)
        
        ambient_layout.addWidget(QLabel(tr("calc_ambient_lux")), 0, 0)
        self._input_ambient_lux = QDoubleSpinBox()
        self._input_ambient_lux.setRange(0, 1000)
        self._input_ambient_lux.setValue(10)
        ambient_layout.addWidget(self._input_ambient_lux, 0, 1)
        
        ambient_layout.addWidget(QLabel(tr("calc_screen_max_nits")), 1, 0)
        self._input_screen_nits = QDoubleSpinBox()
        self._input_screen_nits.setRange(50, 1000)
        self._input_screen_nits.setValue(200)
        ambient_layout.addWidget(self._input_screen_nits, 1, 1)
        
        self._btn_calc_ambient = StyledButton(tr("calc_assess"))
        self._btn_calc_ambient.clicked.connect(self._on_calc_ambient)
        ambient_layout.addWidget(self._btn_calc_ambient, 2, 0, 1, 2)
        
        self._result_ambient = QLabel("-")
        self._result_ambient.setStyleSheet("font-size: 16px; font-weight: bold;")
        ambient_layout.addWidget(self._result_ambient, 3, 0, 1, 2)
        
        layout.addWidget(ambient_grp)
        
        layout.addStretch()
        return tab
    
    def _apply_theme(self) -> None:
        """
        Apply panel-wide stylesheet.
        Called on init and theme change.
        """
        from utils.ui_components import (
            build_intersect_groupbox_qss, PALETTE, effective_palette_for_stylesheet
        )

        p = effective_palette_for_stylesheet()

        group_qss = build_intersect_groupbox_qss(
            selector="QGroupBox", radius=12, margin_top=18
        )
        input_qss = (
            f"QLineEdit, QComboBox, QDoubleSpinBox {{"
            f"  background-color: {p.get('glass_surface_3', p.get('bg_deep', '#08080F'))};"
            f"  color: {p.get('text_primary', '#e5e7eb')};"
            f"  border: 1px solid {p.get('glass_border_soft', p.get('border', '#252540'))};"
            f"  border-radius: 6px;"
            f"  padding: 6px 10px;"
            f"}}"
        )
        tab_qss = (
            f"QTabWidget::pane {{"
            f"  background: {p.get('glass_surface_2', p.get('bg_card', '#1e293b'))};"
            f"  border: 1.5px solid {p.get('glass_border_soft', p.get('border', '#334155'))};"
            f"  border-radius: 0 8px 8px 8px;"
            f"  padding: 8px;"
            f"}}"
            f"QTabBar::tab {{"
            f"  background: {p.get('glass_surface_3', p.get('bg_card2', '#334155'))};"
            f"  color: {p.get('text_secondary', '#94a3b8')};"
            f"  border: 1px solid {p.get('glass_border_soft', p.get('border', '#334155'))};"
            f"  border-bottom: none;"
            f"  border-radius: 6px 6px 0 0;"
            f"  padding: 7px 18px;"
            f"  font-size: 12px; font-weight: 600; margin-right: 2px;"
            f"}}"
            f"QTabBar::tab:selected {{"
            f"  background: {p.get('glass_surface_2', p.get('bg_card', '#1e293b'))};"
            f"  color: {p.get('accent_blue', '#38bdf8')};"
            f"  border-bottom: 2px solid {p.get('accent_blue', '#38bdf8')};"
            f"}}"
            f"QTabBar::tab:hover:!selected {{"
            f"  background: {p.get('glass_surface_1', p.get('bg_panel', '#0f172a'))};"
            f"  color: {p.get('text_primary', '#e2e8f0')};"
            f"}}"
        )

        target = self._scroll_content if self._scroll_content else self
        target.setStyleSheet(group_qss + input_qss + tab_qss)

        # Apply to all SectionGroups
        for sg in self.findChildren(SectionGroup):
            sg.setStyleSheet(group_qss)
            sg.refresh_chrome_palette()
    
    def _apply_motion(self) -> None:
        """
        Motion profile awareness (optional).
        Fast/normal/slow durations per motion_profile settings.
        """
        pass
    
    def _setup_a11y(self) -> None:
        """Accessibility setup — tab order, screen reader labels."""
        self.setAccessibleName(tr("calc_accessible_name"))
        self._tabs.setAccessibleName(tr("calc_tabs_accessible"))
    
    # ── Calculation Handlers ─────────────────────────
    
    def _on_detect_display(self) -> None:
        """Auto-detect display and populate fields."""
        info = self._service._display.get_primary_display()
        
        self._input_width_px.setText(str(info.width_px))
        self._input_height_px.setText(str(info.height_px))
        if info.width_cm:
            self._input_width_cm.setValue(info.width_cm)
        self._input_refresh_rate.setValue(info.refresh_rate_hz)
    
    def _on_calc_visual_angle(self) -> None:
        """Calculate visual angle from inputs."""
        size_cm = self._input_stimulus_size.value()
        distance_cm = self._input_distance_cm.value()
        
        result = self._service.calculate_visual_angle(
            size_cm=size_cm,
            distance_cm=distance_cm,
            use_57cm_rule=True
        )
        
        self._display_result(self._result_angle, result)
    
    def _on_calc_ppd(self) -> None:
        """Calculate PPD from inputs."""
        try:
            width_px = int(self._input_width_px.text())
        except ValueError:
            width_px = 1920
        
        width_cm = self._input_width_cm.value()
        distance_cm = self._input_distance_cm.value()
        
        result = self._service.calculate_ppd(
            screen_width_px=width_px,
            screen_width_cm=width_cm,
            distance_cm=distance_cm
        )
        
        ppd = result.outputs.get("ppd", 0)
        self._result_ppd.setText(f"{ppd:.1f} pixels/°")
        
        if result.warnings:
            self._result_ppd.setToolTip("\n".join(result.warnings))
        self._record_result(result)
    
    def _on_calc_frame_info(self) -> None:
        """Calculate frame duration and aligned duration."""
        refresh_rate = self._input_refresh_rate.value()
        duration_ms = self._input_duration_ms.value()
        
        result = self._service.calculate_frame_info(
            refresh_rate_hz=refresh_rate,
            desired_duration_ms=duration_ms
        )
        
        frame_dur = result.outputs.get("frame_duration_ms", 0)
        frames = result.outputs.get("nearest_frames", 0)
        actual = result.outputs.get("actual_duration_ms", 0)
        
        text = f"{frame_dur:.2f}ms/frame → {frames} frames = {actual:.2f}ms"
        self._result_frame.setText(text)
        
        if result.warnings:
            self._result_frame.setToolTip("\n".join(result.warnings))
        self._record_result(result)
    
    def _on_estimate_lag(self) -> None:
        """Estimate system input lag."""
        result = self._service.estimate_system_lag(
            vsync=True,
            dual_monitor=False
        )
        
        lag_ms = result.outputs.get("estimated_lag_ms", 0)
        suitable = result.outputs.get("suitable_for_research", False)
        
        status = "✓" if suitable else "⚠"
        self._result_lag.setText(f"{status} {lag_ms:.1f}ms estimated lag")
        self._record_result(result)
    
    def _on_calc_eccentricity(self) -> None:
        """Calculate eccentricity from fovea."""
        result = self._service.calculate_eccentricity(
            stimulus_x_px=self._input_stim_x.value(),
            stimulus_y_px=self._input_stim_y.value(),
            fovea_x_px=self._input_fovea_x.value(),
            fovea_y_px=self._input_fovea_y.value(),
            ppd=self._input_ppd.value(),
        )
        
        ecc_deg = result.outputs.get("eccentricity_deg", 0)
        category = result.outputs.get("category", "—")
        self._result_ecc.setText(f"{ecc_deg:.2f}° ({category})")
        
        if result.warnings:
            self._result_ecc.setToolTip("\n".join(result.warnings))
        self._record_result(result)
    
    def _on_start_frame_drop_test(self) -> None:
        """
        Run a live frame-drop test by recording vsync timestamps.
        Uses QTimer with ~0ms interval to capture event-loop drift.
        """
        from PySide6.QtCore import QTimer, QElapsedTimer
        
        duration_s = self._input_fdrop_duration.value()
        refresh_rate = self._input_refresh_rate.value()
        
        self._btn_start_fdrop.setEnabled(False)
        self._result_fdrop.setText(tr("calc_test_running"))
        
        self._fdrop_timestamps: list[float] = []
        self._fdrop_elapsed = QElapsedTimer()
        self._fdrop_elapsed.start()
        
        frame_dur_ms = 1000.0 / refresh_rate
        total_ms = duration_s * 1000.0
        
        timer = QTimer(self)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.setInterval(max(1, int(frame_dur_ms)))
        
        def _tick():
            ts = self._fdrop_elapsed.elapsed()
            self._fdrop_timestamps.append(float(ts))
            if ts >= total_ms:
                timer.stop()
                self._finish_frame_drop_test(refresh_rate)
        
        timer.timeout.connect(_tick)
        self._fdrop_timer = timer
        timer.start()
    
    def _finish_frame_drop_test(self, refresh_rate: float) -> None:
        """Analyze recorded timestamps after frame drop test completes."""
        result = self._service.analyze_frame_drops(
            self._fdrop_timestamps, refresh_rate
        )
        
        out = result.outputs
        text = (
            f"{tr('calc_quality')}: {out.get('quality', '—')} | "
            f"{out.get('total_frames', 0)} {tr('calc_frames_word')}, "
            f"{out.get('dropped_count', 0)} {tr('calc_dropped_word')} "
            f"({out.get('drop_rate', 0)*100:.2f}%)\n"
            f"{tr('calc_avg_interval')}: {out.get('mean_interval_ms', 0):.2f}ms "
            f"(±{out.get('std_interval_ms', 0):.2f}ms), "
            f"max={out.get('max_interval_ms', 0):.2f}ms"
        )
        self._result_fdrop.setText(text)
        
        if result.warnings:
            self._result_fdrop.setToolTip("\n".join(result.warnings))
        
        self._btn_start_fdrop.setEnabled(True)
        self._record_result(result)
    
    def _on_calc_gamma_lut(self) -> None:
        """Generate gamma-corrected LUT."""
        gamma = self._input_gamma.value()
        bit_depth = int(self._combo_bit_depth.currentText())
        levels = int(self._input_lut_levels.value())
        
        # Pass list of normalized target luminances (only length matters)
        target_lums = [i / (levels - 1) for i in range(levels)] if levels > 1 else [0.0]
        
        result = self._service.calculate_gamma_lut(
            target_luminance=target_lums,
            display_gamma=gamma,
            bit_depth=bit_depth,
        )
        
        lut = result.outputs.get("lut_values", [])
        lut_min = result.outputs.get("min", 0)
        lut_max = result.outputs.get("max", 0)
        
        # Show sample of LUT
        sample = ", ".join(str(v) for v in lut[:5])
        if len(lut) > 5:
            sample += ", ..."
        
        text = (
            f"γ={gamma}, {bit_depth}-bit, {len(lut)} {tr('calc_lut_levels_word')}\n"
            f"{tr('calc_range')}: [{lut_min}, {lut_max}]\n"
            f"{tr('calc_sample')}: [{sample}]"
        )
        self._result_gamma.setText(text)
        self._record_result(result)
    
    def _on_calc_contrast(self) -> None:
        """Calculate contrast (Michelson or Weber)."""
        contrast_type = self._combo_contrast_type.currentText().lower()
        lum_max = self._input_lum_max.value()
        lum_min = self._input_lum_min.value()
        
        result = self._service.calculate_contrast(
            lum_max=lum_max,
            lum_min=lum_min,
            contrast_type=contrast_type
        )
        
        self._display_result(self._result_contrast, result)
    
    def _on_calc_ambient(self) -> None:
        """Assess ambient light suitability."""
        ambient_lux = self._input_ambient_lux.value()
        screen_nits = self._input_screen_nits.value()
        
        # Assume 90% desired contrast for assessment
        result = self._service.assess_ambient_suitability(
            ambient_lux=ambient_lux,
            screen_max_nits=screen_nits,
            desired_contrast=0.90
        )
        
        achievable = result.outputs.get("achievable_contrast", 0)
        suitable = result.outputs.get("suitable", False)
        
        status = "✓" if suitable else "✗"
        self._result_ambient.setText(
            f"{status} Achievable: {achievable:.1%}"
        )
        
        if result.warnings:
            self._result_ambient.setToolTip("\n".join(result.warnings))
        self._record_result(result)
    
    def _display_result(self, label: QLabel, result: CalculationResult) -> None:
        """Update a result label with calculation output and record in history."""
        # Build display text from outputs
        parts = []
        for key, value in result.outputs.items():
            if isinstance(value, float):
                parts.append(f"{key}: {value:.3f}")
            else:
                parts.append(f"{key}: {value}")
        
        label.setText(" | ".join(parts[:2]))  # Show first 2 outputs
        
        if result.warnings:
            label.setToolTip("\n".join(result.warnings))
        
        # Record in history
        self._record_result(result)
    
    # ── History & Export ─────────────────────────────
    
    def _record_result(self, result: CalculationResult) -> None:
        """Append result to in-memory history (max 100 entries)."""
        self._last_result = result
        self._history.append(result)
        # Cap history at 100 entries
        if len(self._history) > 100:
            self._history = self._history[-100:]
        # Refresh history list if tab exists
        if hasattr(self, "_history_list"):
            self._refresh_history_list()
    
    def _build_history_tab(self) -> QWidget:
        """
        Result history tab:
        - List of past calculations
        - Copy / Export / Clear buttons
        """
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # Action buttons
        btn_row = QHBoxLayout()
        
        self._btn_copy_last = StyledButton(tr("calc_copy_last"), variant="ghost")
        self._btn_copy_last.clicked.connect(self._on_copy_last_result)
        btn_row.addWidget(self._btn_copy_last)
        
        self._btn_export_history = StyledButton(tr("calc_export_history"), variant="ghost")
        self._btn_export_history.clicked.connect(self._on_export_history)
        btn_row.addWidget(self._btn_export_history)
        
        self._btn_clear_history = StyledButton(tr("calc_clear_history"), variant="ghost")
        self._btn_clear_history.clicked.connect(self._on_clear_history)
        btn_row.addWidget(self._btn_clear_history)
        
        btn_row.addStretch()
        layout.addLayout(btn_row)
        
        # History list
        self._history_list = QListWidget()
        self._history_list.setAlternatingRowColors(True)
        self._history_list.itemDoubleClicked.connect(self._on_history_item_double_clicked)
        layout.addWidget(self._history_list)
        
        # Status label
        self._history_status = QLabel(tr("calc_history_empty"))
        self._history_status.setStyleSheet("color: #888; font-style: italic;")
        layout.addWidget(self._history_status)
        
        return tab
    
    def _refresh_history_list(self) -> None:
        """Refresh history list widget from internal history."""
        if not hasattr(self, "_history_list"):
            return
        
        self._history_list.clear()
        
        if not self._history:
            self._history_status.setText(tr("calc_history_empty"))
            return
        
        # Show most recent first
        for result in reversed(self._history):
            # Format: [timestamp] category/operation -> key: value
            time_part = result.timestamp.split("T")[1][:8] if "T" in result.timestamp else result.timestamp
            
            # Get first meaningful output
            output_str = ""
            for key, value in result.outputs.items():
                if isinstance(value, float):
                    output_str = f"{key}={value:.3f}"
                    break
                elif isinstance(value, (int, bool, str)):
                    output_str = f"{key}={value}"
                    break
            
            warning_marker = " ⚠" if result.warnings else ""
            text = f"[{time_part}] {result.category}/{result.operation} → {output_str}{warning_marker}"
            
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, result)
            if result.warnings:
                item.setToolTip("\n".join(result.warnings))
            self._history_list.addItem(item)
        
        self._history_status.setText(
            tr("calc_history_count").replace("{n}", str(len(self._history)))
        )
    
    def _format_result_as_text(self, result: CalculationResult) -> str:
        """Format a single result as human-readable text."""
        lines = [
            f"[{result.category}/{result.operation}] {result.timestamp}",
            "Inputs:",
        ]
        for k, v in result.inputs.items():
            lines.append(f"  {k}: {v}")
        lines.append("Outputs:")
        for k, v in result.outputs.items():
            if isinstance(v, float):
                lines.append(f"  {k}: {v:.6f}")
            elif isinstance(v, list) and len(v) > 10:
                lines.append(f"  {k}: [{len(v)} values: {v[0]}, {v[1]}, ..., {v[-1]}]")
            else:
                lines.append(f"  {k}: {v}")
        if result.warnings:
            lines.append("Warnings:")
            for w in result.warnings:
                lines.append(f"  ⚠ {w}")
        return "\n".join(lines)
    
    def _on_copy_last_result(self) -> None:
        """Copy last calculation result to clipboard."""
        if self._last_result is None:
            return
        text = self._format_result_as_text(self._last_result)
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.setText(text)
            self._history_status.setText(tr("calc_copied_to_clipboard"))
    
    def _on_history_item_double_clicked(self, item: QListWidgetItem) -> None:
        """Copy selected history entry to clipboard on double-click."""
        result = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(result, CalculationResult):
            text = self._format_result_as_text(result)
            clipboard = QApplication.clipboard()
            if clipboard:
                clipboard.setText(text)
                self._history_status.setText(tr("calc_copied_to_clipboard"))
    
    def _on_export_history(self) -> None:
        """Export full history to JSON file."""
        if not self._history:
            return
        
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("calc_export_history"),
            "calculator_history.json",
            "JSON (*.json);;CSV (*.csv);;Text (*.txt)"
        )
        if not path:
            return
        
        try:
            if path.endswith(".csv"):
                self._export_csv(path)
            elif path.endswith(".txt"):
                self._export_txt(path)
            else:
                self._export_json(path)
            self._history_status.setText(
                tr("calc_export_success").replace("{path}", path)
            )
        except Exception as e:
            self._history_status.setText(f"Export error: {e}")
    
    def _export_json(self, path: str) -> None:
        """Export history as JSON."""
        data = [
            {
                "category": r.category,
                "operation": r.operation,
                "inputs": r.inputs,
                "outputs": {
                    k: v if not isinstance(v, list) or len(v) <= 50 else f"[{len(v)} values]"
                    for k, v in r.outputs.items()
                },
                "warnings": r.warnings,
                "timestamp": r.timestamp,
            }
            for r in self._history
        ]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def _export_csv(self, path: str) -> None:
        """Export history as CSV (flattened)."""
        import csv
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "category", "operation", "inputs", "outputs", "warnings"])
            for r in self._history:
                writer.writerow([
                    r.timestamp,
                    r.category,
                    r.operation,
                    json.dumps(r.inputs, ensure_ascii=False),
                    json.dumps({
                        k: v if not isinstance(v, list) or len(v) <= 50 else f"[{len(v)} values]"
                        for k, v in r.outputs.items()
                    }, ensure_ascii=False),
                    "; ".join(r.warnings),
                ])
    
    def _export_txt(self, path: str) -> None:
        """Export history as human-readable text."""
        with open(path, "w", encoding="utf-8") as f:
            for i, r in enumerate(self._history, 1):
                f.write(f"=== Calculation {i} ===\n")
                f.write(self._format_result_as_text(r))
                f.write("\n\n")
    
    def _on_clear_history(self) -> None:
        """Clear all history entries."""
        self._history.clear()
        self._last_result = None
        self._refresh_history_list()

__all__ = ["CalculatorPanel"]
