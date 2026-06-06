"""
YERB Suite - Image Analyzer Panel
Düzeltmeler:
  - Duplike AnalysisWorker kaldırıldı → workers.py'den import edilir
  - _on_finished() içindeki çift thread.quit() kaldırıldı  (FIX #10)
  - card_total hesabı try/except ile sarıldı                (FIX #11)
  - _start() sinyalleri temizlenmeden önce eski thread güvenli kapatılır
"""

from PySide6.QtCore import Qt, QThread, Signal, QObject, QEvent, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QProgressBar, QComboBox, QCheckBox, QSpinBox,
    QSlider, QMessageBox, QFileDialog, QScrollArea, QFrame,
    QDoubleSpinBox,
    QLineEdit,
    QListWidget,
    QStackedWidget,
)
from utils.segmented_control import SegmentedControl

import sys
import os
import traceback
from pathlib import Path
from datetime import datetime

import numpy as np

from domain.use_cases.analyzer_excel_export import export_analyzer_excel

from utils.ui_components import (
    PALETTE,
    Divider,
    StyledButton,
    LogPanel,
    SectionGroup,
    folder_row,
    file_row,
    BatchSingleMode,
    PresetBlock,
    InputRow,
    register_theme_refresh_callback,
)
from utils.translations import tr, register_language_change_callback
from utils.svg_icon import render_svg_pixmap_raw
from application.services.config_paths_service import (
    check_onnx_classifier_hq,
    check_onnx_model,
    check_segmentation_onnx_path,
)
from domain.use_cases.analyzer_preprocess import normalize_preprocess_config
from domain.use_cases.analyzer_scenario_params import (
    normalize_detection_mode_for_analysis,
)
from domain.use_cases.vision_semantic.siglip_scorer import MAX_SIGLIP_ZERO_SHOT_LABELS
from infrastructure.runtime import WorkerRunner
from infrastructure.events import event_bus
from application.services.graceful_degradation import notify_graceful_degradation
from application.services.profile_service import measure_input_bytes
from application.services.model_cache_service import (
    analyzer_default_detection_mode,
    model_cache_dir_for,
    vision_hf_metric_model_map,
    vision_rtdetr_model_id,
)

# ← FIX #2: Tek, yetkili AnalysisWorker — kendi duplikasyonumuz YOK
from workers import (
    AnalysisWorker,
    FileMode,
    SUPPORTED_EXTS,
    file_mode_to_json,
    parse_file_mode,
)

# ─────────────────────────────────────────────────────────────────────────────
# METRIC CARD
# ─────────────────────────────────────────────────────────────────────────────

class AnalyzerMetricCard(QWidget):
    def __init__(self, title: str, color: str):
        super().__init__()
        self._color = color

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(4)

        self._lbl_title = QLabel(title)
        self._lbl_title.setStyleSheet(
            f"font-size:11px;color:{PALETTE['text_secondary']};"
            f"background:transparent;border:none;")

        self._lbl_value = QLabel("—")
        self._lbl_value.setStyleSheet(
            f"font-size:18px;font-weight:700;color:{color};"
            f"background:transparent;border:none;")

        lay.addWidget(self._lbl_title)
        lay.addWidget(self._lbl_value)

        self.setStyleSheet(
            f"background:{PALETTE['bg_card']};border-radius:8px;"
            f"border:1px solid {PALETTE['border']};")

    def set_value(self, v: str):
        self._lbl_value.setText(v)

    def setLabel(self, text: str):
        self._lbl_title.setText(text)

    def reset(self):
        self._lbl_value.setText("—")

    def apply_theme(self):
        self._lbl_title.setStyleSheet(
            f"font-size:11px;color:{PALETTE['text_secondary']};"
            f"background:transparent;border:none;"
        )
        self._lbl_value.setStyleSheet(
            f"font-size:18px;font-weight:700;color:{self._color};"
            f"background:transparent;border:none;"
        )
        self.setStyleSheet(
            f"background:{PALETTE['bg_card']};border-radius:8px;"
            f"border:1px solid {PALETTE['border']};"
        )

# ─────────────────────────────────────────────────────────────────────────────
# ANALYZER PANEL
# ─────────────────────────────────────────────────────────────────────────────

def _analyzer_metric_tr_base(metric_key: str) -> str:
    """Çeviri anahtarı kökü: çoğu metrik `analyzer_{key}`; istisnalar burada."""
    if metric_key == "semantic_segmentation":
        return "analyzer_semantic_seg"
    return f"analyzer_{metric_key}"

def _analyzer_metrics_group_stylesheet(object_name: str) -> str:
    """Ayarlar sekmesiyle uyumlu QGroupBox görünümü (SectionGroup = QGroupBox)."""
    return (
        f"QGroupBox#{object_name} {{"
        f"border: 1.5px solid {PALETTE['border']};"
        f"border-radius: 10px;"
        f"margin-top: 22px;"
        f"padding-top: 10px;"
        f"padding-bottom: 10px;"
        f"padding-left: 10px;"
        f"padding-right: 10px;"
        f"background: {PALETTE['bg_card']};"
        f"}}"
    )

# Beş yük kademesi (kolay → zor). ONNX tabanlı metriklerde `resources/ui_icons/gpu.svg` rozeti kullanılır.
_TIER_ICONS = {
    "l1": "🟢",
    "l2": "🔵",
    "l3": "🟡",
    "l4": "🟠",
    "l5": "🔴",
}

_ONNX_GPU_PIXMAP = None

def _onnx_gpu_pixmap():
    """HiDPI uyumlu GPU rozeti (gradient metin, vektör kaynak)."""
    global _ONNX_GPU_PIXMAP
    if _ONNX_GPU_PIXMAP is None:
        scr = QGuiApplication.primaryScreen()
        ratio = float(scr.devicePixelRatio()) if scr else 2.0
        w, h = 34, 12
        raw = render_svg_pixmap_raw("gpu", int(w * ratio), int(h * ratio))
        raw.setDevicePixelRatio(ratio)
        _ONNX_GPU_PIXMAP = raw
    return _ONNX_GPU_PIXMAP

class _MetricCheckRow(QWidget):
    """Kademe emojisi + isteğe bağlı GPU rozeti + yalnızca metrik adı (QCheckBox)."""

    def __init__(
        self,
        tier: str,
        label: str,
        tooltip: str,
        *,
        gpu_badge: bool,
        gpu_hint: str = "",
    ):
        super().__init__()
        self.checkbox = QCheckBox(label)
        self.checkbox.setToolTip(tooltip)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self._tier_lbl = QLabel(f"[{_TIER_ICONS.get(tier, '•')}]")
        self._tier_lbl.setStyleSheet(
            f"background:transparent;border:none;color:{PALETTE['text_secondary']};")
        lay.addWidget(self._tier_lbl)
        self._gpu_lbl: QLabel | None = None
        if gpu_badge:
            pm = _onnx_gpu_pixmap()
            self._gpu_lbl = QLabel()
            self._gpu_lbl.setPixmap(pm)
            r = pm.devicePixelRatio() or 1.0
            self._gpu_lbl.setFixedSize(int(pm.width() / r), int(pm.height() / r))
            if gpu_hint:
                self._gpu_lbl.setToolTip(gpu_hint)
            lay.addWidget(self._gpu_lbl)
        lay.addWidget(self.checkbox, 1)
        for w in (self._tier_lbl, self._gpu_lbl):
            if w is not None:
                w.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.MouseButtonPress and obj in (
            self._tier_lbl,
            self._gpu_lbl,
        ):
            self.checkbox.click()
            return True
        return super().eventFilter(obj, ev)

def _metric_tooltip_with_gpu(base_tooltip: str, metric_key: str, *, onnx_keys: frozenset, tr_fn) -> str:
    if metric_key not in onnx_keys:
        return base_tooltip
    return f"{base_tooltip}\n{tr_fn('analyzer_metric_onnx_gpu_note')}"

def _metric_tooltip_model_notes(
    base_tooltip: str,
    metric_key: str,
    *,
    onnx_keys: frozenset,
    torch_keys: frozenset,
    tr_fn,
) -> str:
    t = base_tooltip
    if metric_key in onnx_keys:
        t = f"{t}\n{tr_fn('analyzer_metric_onnx_gpu_note')}"
    if metric_key in torch_keys:
        t = f"{t}\n{tr_fn('analyzer_metric_torch_gpu_note')}"
    return t

class AnalyzerPanel(QWidget):
    ALL_METRICS = [
        # l1 — çok hafif
        ("mean_luminance",       tr("analyzer_mean_luminance"),       tr("analyzer_mean_luminance_tt"),       "l1"),
        ("rms_contrast",         tr("analyzer_rms_contrast"),         tr("analyzer_rms_contrast_tt"),         "l1"),
        ("color_means",          tr("analyzer_color_means"),          tr("analyzer_color_means_tt"),          "l1"),
        ("entropy",              tr("analyzer_entropy"),              tr("analyzer_entropy_tt"),              "l1"),
        ("aspect_ratio",         tr("analyzer_aspect_ratio"),         tr("analyzer_aspect_ratio_tt"),         "l1"),
        ("exif",                 tr("analyzer_exif"),                 tr("analyzer_exif_tt"),                 "l1"),
        # l2 — hafif
        ("laplacian_var",        tr("analyzer_laplacian_var"),        tr("analyzer_laplacian_var_tt"),        "l2"),
        ("brightness_uniformity",tr("analyzer_brightness_uniformity"),tr("analyzer_brightness_uniformity_tt"),"l2"),
        ("noise_estimate",       tr("analyzer_noise_estimate"),       tr("analyzer_noise_estimate_tt"),       "l2"),
        # l3 — orta
        ("sf_slope",             tr("analyzer_sf_slope"),             tr("analyzer_sf_slope_tt"),             "l3"),
        ("hue_sat",              tr("analyzer_hue_sat"),              tr("analyzer_hue_sat_tt"),              "l3"),
        ("color_variance",       tr("analyzer_color_variance"),       tr("analyzer_color_variance_tt"),       "l3"),
        ("edge_density",         tr("analyzer_edge_density"),         tr("analyzer_edge_density_tt"),         "l3"),
        ("symmetry",             tr("analyzer_symmetry"),             tr("analyzer_symmetry_tt"),             "l3"),
        # l4 — ağır (saf numpy / klasik CV)
        ("quality_score",        tr("analyzer_quality_score"),        tr("analyzer_quality_score_tt"),        "l4"),
        ("dominant_colors",      tr("analyzer_dominant_colors"),      tr("analyzer_dominant_colors_tt"),      "l4"),
        ("color_harmony",        tr("analyzer_color_harmony"),        tr("analyzer_color_harmony_tt"),        "l4"),
        ("chroma_dist",          tr("analyzer_chroma_dist"),          tr("analyzer_chroma_dist_tt"),          "l4"),
        ("psnr",                 tr("analyzer_psnr"),                 tr("analyzer_psnr_tt"),                 "l4"),
        ("fft_spectrum",         tr("analyzer_fft_spectrum"),         tr("analyzer_fft_spectrum_tt"),         "l4"),
        ("texture_analysis",     tr("analyzer_texture_analysis"),     tr("analyzer_texture_analysis_tt"),     "l4"),
        ("gradient_magnitude",   tr("analyzer_gradient_magnitude"),   tr("analyzer_gradient_magnitude_tt"),   "l4"),
        # l5 — çok ağır (AI / ONNX)
        ("face_count",           tr("analyzer_face_count"),           tr("analyzer_face_count_tt"),           "l5"),
        ("saliency",             tr("analyzer_saliency"),             tr("analyzer_saliency_tt"),             "l5"),
        ("emotion_emotic",       tr("analyzer_emotion_emotic"),       tr("analyzer_emotion_emotic_tt"),       "l5"),
        ("emotion_perceptclip",  tr("analyzer_emotion_perceptclip"), tr("analyzer_emotion_perceptclip_tt"), "l5"),
        ("scene_siglip",         tr("analyzer_scene_siglip"),         tr("analyzer_scene_siglip_tt"),         "l5"),
        ("caption_blip",         tr("analyzer_caption_blip"),         tr("analyzer_caption_blip_tt"),         "l5"),
        ("object_detection",     tr("analyzer_object_detection"),     tr("analyzer_object_detection_tt"),     "l5"),
    ]

    # ONNX dosyası gerektiren metrikler (bu panelde ayrı ONNX satırı yok)
    ONNX_METRIC_KEYS: frozenset[str] = frozenset()

    TORCH_VISION_METRIC_KEYS = frozenset({
        "emotion_emotic",
        "emotion_perceptclip",
        "scene_siglip",
        "caption_blip",
        "object_detection",
    })

    HEAVY_MODEL_METRIC_KEYS = frozenset(ONNX_METRIC_KEYS | TORCH_VISION_METRIC_KEYS)
    TORCH_METRIC_TO_MODEL_ID: dict[str, str] = vision_hf_metric_model_map()

    def _analyzer_metrics_tab_stylesheet(self) -> str:
        """Ayarlar paneli (`SettingsPanel`) ile aynı sekme çerçeve ve vurgu stili."""
        return f"""
            QTabWidget::pane {{
                border: 1px solid {PALETTE['border']};
                border-radius: 10px;
                background: {PALETTE['bg_panel']};
                top: -1px;
            }}
            QTabBar::tab {{
                background: {PALETTE['bg_card']};
                color: {PALETTE['text_secondary']};
                padding: 10px 16px;
                margin-right: 6px;
                border: 1px solid {PALETTE['border']};
                border-bottom: none;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                font-weight: 700;
                font-size: 12px;
            }}
            QTabBar::tab:selected {{
                background: {PALETTE.get('nav_active_bg', PALETTE['bg_card2'])};
                color: {PALETTE['text_primary']};
                border-color: {PALETTE['accent_blue']};
                border-bottom: 2px solid {PALETTE['accent_blue']};
            }}
            QTabBar::tab:hover:!selected {{
                background: {PALETTE['bg_card2']};
                color: {PALETTE['text_primary']};
            }}
        """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode         = FileMode.BATCH
        self._thread: QThread | None        = None
        self._worker: AnalysisWorker | None = None
        self._runner = WorkerRunner(self)
        self._awaiting_first_progress = False
        self._loading_stage_text = ""
        self._loading_target_pct = 0
        self._loading_display_pct = 0
        self._loading_anim_idx = 0
        self._loading_anim_frames = ("·", "··", "···")
        self._loading_anim_timer = QTimer(self)
        self._loading_anim_timer.setInterval(260)
        self._loading_anim_timer.timeout.connect(self._tick_loading_animation)
        self._results: list[dict]           = []
        self._done_count  = 0
        self._error_count = 0

        # ── Scroll wrapper ──────────────────────────────────────────────────
        _outer  = QVBoxLayout(self)
        _outer.setContentsMargins(0, 0, 0, 0)
        _outer.setSpacing(0)
        _scroll = QScrollArea()
        _scroll.setWidgetResizable(True)
        _scroll.setFrameShape(QFrame.Shape.NoFrame)
        _inner  = QWidget()
        root    = QVBoxLayout(_inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        _scroll.setWidget(_inner)
        _outer.addWidget(_scroll)

        # ── Header ─────────────────────────────────────────────────────────
        self._hdr = QLabel(tr("analyzer_title"))
        self._hdr.setWordWrap(True)
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;"
            f"color:{PALETTE['text_primary']};background:transparent;border:none;")
        root.addWidget(self._hdr)
        root.addWidget(Divider())

        # ── Profil / Preset ─────────────────────────────────────────────────
        self._preset_block = PresetBlock("analyzer", self.get_params, self.set_params)
        root.addLayout(self._preset_block)
        root.addWidget(Divider())

        register_language_change_callback(self._refresh_labels)

        # ── İki sütun ───────────────────────────────────────────────────────
        main_row = QHBoxLayout()
        main_row.setSpacing(16)
        left_col  = QVBoxLayout()
        left_col.setSpacing(12)

        # Girdi
        self._input_group  = SectionGroup(tr("hash_input_group"))
        input_lay          = QVBoxLayout(self._input_group)
        self._input_batch  = folder_row(input_lay, tr("analyzer_folder_label"),
                                        tr("hash_folder_placeholder"))
        self._input_single = file_row(input_lay, tr("analyzer_file_label"),
                                      tr("hash_file_placeholder"))
        self._input_single.setVisible(False)

        self._output_edit  = InputRow(tr("scenario_output"),
                                      tr("analyzer_output_placeholder"),
                                      is_folder=True)
        input_lay.addWidget(self._output_edit)
        left_col.addWidget(self._input_group)

        self._preprocess_group = SectionGroup(tr("analyzer_preprocess_section"))
        pre_lay = QVBoxLayout(self._preprocess_group)
        pre_lay.setSpacing(8)
        self._pre_exif_chk = QCheckBox(tr("analyzer_preprocess_exif"))
        self._pre_exif_chk.setChecked(True)
        self._pre_exif_chk.setToolTip(tr("analyzer_preprocess_exif_tt"))
        pre_lay.addWidget(self._pre_exif_chk)
        edge_row = QHBoxLayout()
        self._pre_max_edge_lbl = QLabel(tr("analyzer_preprocess_max_edge"))
        self._pre_max_edge_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._pre_max_edge_spin = QSpinBox()
        self._pre_max_edge_spin.setRange(0, 65535)
        self._pre_max_edge_spin.setValue(0)
        self._pre_max_edge_spin.setSpecialValueText(tr("analyzer_preprocess_unlimited"))
        self._pre_max_edge_spin.setToolTip(tr("analyzer_preprocess_max_edge_tt"))
        self._pre_max_edge_spin.setMinimumWidth(100)
        edge_row.addWidget(self._pre_max_edge_lbl)
        edge_row.addWidget(self._pre_max_edge_spin)
        edge_row.addStretch()
        pre_lay.addLayout(edge_row)
        left_col.addWidget(self._preprocess_group)

        # Metrik seçimi — yan yana: temel analiz / model tabanlı (ONNX)
        self._metrics_block = QWidget()
        mb_lay = QVBoxLayout(self._metrics_block)
        mb_lay.setContentsMargins(0, 0, 0, 0)
        mb_lay.setSpacing(8)

        sel_row = QHBoxLayout()
        self._sel_all_btn  = StyledButton(tr("analyzer_select_all"),  "ghost")
        self._sel_none_btn = StyledButton(tr("analyzer_select_none"), "ghost")
        self._sel_all_btn.setFixedHeight(28)
        self._sel_none_btn.setFixedHeight(28)
        self._sel_all_btn.clicked.connect(lambda: self._set_all_metrics(True))
        self._sel_none_btn.clicked.connect(lambda: self._set_all_metrics(False))

        self._metric_search = QLineEdit()
        self._metric_search.setPlaceholderText(tr("analyzer_metric_search_placeholder"))
        self._metric_search.setFixedHeight(28)
        self._metric_search.setMaximumWidth(180)
        self._metric_search.setStyleSheet(
            f"background:{PALETTE.get('bg_card2', PALETTE['bg_card'])};"
            f"border:1px solid {PALETTE['border']};border-radius:6px;"
            f"padding:2px 8px;color:{PALETTE['text_primary']};font-size:12px;"
        )
        self._metric_search.textChanged.connect(self._apply_metric_filter)

        sel_row.addWidget(self._sel_all_btn)
        sel_row.addWidget(self._sel_none_btn)
        sel_row.addStretch()
        sel_row.addWidget(self._metric_search)
        mb_lay.addLayout(sel_row)

        self._metric_group_basic = SectionGroup(tr("analyzer_metrics_basic"))
        self._metric_group_basic.setObjectName("analyzer_metrics_basic")
        self._metric_group_basic.setStyleSheet(
            _analyzer_metrics_group_stylesheet("analyzer_metrics_basic")
        )
        basic_inner = QVBoxLayout(self._metric_group_basic)
        scroll_basic = QScrollArea()
        scroll_basic.setWidgetResizable(True)
        scroll_basic.setMaximumHeight(280)
        scroll_basic.setFrameShape(QFrame.Shape.NoFrame)
        sw_b = QWidget()
        lay_b = QVBoxLayout(sw_b)
        lay_b.setSpacing(4)

        self._metric_group_model = SectionGroup(tr("analyzer_metrics_model"))
        self._metric_group_model.setObjectName("analyzer_metrics_model")
        self._metric_group_model.setStyleSheet(
            _analyzer_metrics_group_stylesheet("analyzer_metrics_model")
        )
        model_inner = QVBoxLayout(self._metric_group_model)
        scroll_model = QScrollArea()
        scroll_model.setWidgetResizable(True)
        scroll_model.setMinimumHeight(200)
        scroll_model.setFrameShape(QFrame.Shape.NoFrame)
        sw_m = QWidget()
        lay_m = QVBoxLayout(sw_m)
        lay_m.setSpacing(4)

        self._metric_checks: dict[str, QCheckBox] = {}
        basic_rows = [
            m for m in self.ALL_METRICS if m[0] not in self.HEAVY_MODEL_METRIC_KEYS
        ]
        model_rows = [
            m for m in self.ALL_METRICS if m[0] in self.HEAVY_MODEL_METRIC_KEYS
        ]
        for key, label, tooltip, tier in basic_rows:
            tt = _metric_tooltip_model_notes(
                tooltip,
                key,
                onnx_keys=self.ONNX_METRIC_KEYS,
                torch_keys=self.TORCH_VISION_METRIC_KEYS,
                tr_fn=tr,
            )
            row = _MetricCheckRow(tier, label, tt, gpu_badge=False)
            row.checkbox.setChecked(True)
            self._metric_checks[key] = row.checkbox
            lay_b.addWidget(row)
        for key, label, tooltip, tier in model_rows:
            tt = _metric_tooltip_model_notes(
                tooltip,
                key,
                onnx_keys=self.ONNX_METRIC_KEYS,
                torch_keys=self.TORCH_VISION_METRIC_KEYS,
                tr_fn=tr,
            )
            in_onnx = key in self.ONNX_METRIC_KEYS
            in_torch = key in self.TORCH_VISION_METRIC_KEYS
            if in_torch and not in_onnx:
                gh = tr("analyzer_metric_torch_gpu_note")
            else:
                gh = tr("analyzer_metric_onnx_gpu_note")
            row = _MetricCheckRow(
                tier,
                label,
                tt,
                gpu_badge=True,
                gpu_hint=gh,
            )
            row.checkbox.setChecked(True)
            self._metric_checks[key] = row.checkbox
            lay_m.addWidget(row)
        lay_b.addStretch()
        lay_m.addStretch()
        scroll_basic.setWidget(sw_b)
        scroll_model.setWidget(sw_m)
        basic_inner.addWidget(scroll_basic)

        self._emotic_scheme_wrap = QWidget()
        eml = QVBoxLayout(self._emotic_scheme_wrap)
        eml.setContentsMargins(0, 6, 0, 0)
        eml.setSpacing(4)
        self._emotic_scheme_title = QLabel(tr("analyzer_emotic_scheme_title"))
        self._emotic_scheme_title.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-weight:600;font-size:12px;"
            f"background:transparent;border:none;"
        )
        eml.addWidget(self._emotic_scheme_title)
        self._emotic_scheme_body = QLabel(tr("analyzer_emotic_scheme_body"))
        self._emotic_scheme_body.setWordWrap(True)
        self._emotic_scheme_body.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;"
            f"background:transparent;border:none;"
        )
        eml.addWidget(self._emotic_scheme_body)

        self._siglip_focus_wrap = QWidget()
        sfl = QVBoxLayout(self._siglip_focus_wrap)
        sfl.setContentsMargins(0, 4, 0, 0)
        sfl.setSpacing(6)
        self._siglip_focus_title = QLabel(tr("analyzer_siglip_focus_title"))
        self._siglip_focus_title.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-weight:600;font-size:12px;"
            f"background:transparent;border:none;"
        )
        sfl.addWidget(self._siglip_focus_title)
        sig_mode_row = QHBoxLayout()
        self._siglip_focus_combo = QComboBox()
        self._siglip_focus_combo.addItem(tr("analyzer_siglip_focus_default"), "default")
        self._siglip_focus_combo.addItem(tr("analyzer_siglip_focus_custom"), "custom")
        self._siglip_focus_combo.setToolTip(tr("analyzer_siglip_focus_tt"))
        sig_mode_row.addWidget(self._siglip_focus_combo, 1)
        sfl.addLayout(sig_mode_row)
        sig_edit_row = QHBoxLayout()
        self._siglip_prompt_edit = QLineEdit()
        self._siglip_prompt_edit.setPlaceholderText(tr("analyzer_siglip_prompt_placeholder"))
        self._siglip_prompt_add = StyledButton(tr("analyzer_siglip_add"), "ghost")
        self._siglip_prompt_rem = StyledButton(tr("analyzer_siglip_remove"), "ghost")
        self._siglip_prompt_add.setFixedHeight(28)
        self._siglip_prompt_rem.setFixedHeight(28)
        sig_edit_row.addWidget(self._siglip_prompt_edit, 1)
        sig_edit_row.addWidget(self._siglip_prompt_add)
        sig_edit_row.addWidget(self._siglip_prompt_rem)
        sfl.addLayout(sig_edit_row)
        self._siglip_prompt_list = QListWidget()
        self._siglip_prompt_list.setMaximumHeight(88)
        sfl.addWidget(self._siglip_prompt_list)

        self._siglip_focus_combo.currentIndexChanged.connect(self._sync_siglip_focus_widgets)
        self._siglip_prompt_add.clicked.connect(self._siglip_prompt_add_row)
        self._siglip_prompt_rem.clicked.connect(self._siglip_prompt_remove_row)

        self._object_detection_options_wrap = QWidget()
        od_opt_lay = QVBoxLayout(self._object_detection_options_wrap)
        od_opt_lay.setContentsMargins(0, 4, 0, 0)
        od_opt_lay.setSpacing(6)

        detection_row = QHBoxLayout()
        self._detection_rtdetr_chk = QCheckBox(tr("analyzer_detection_rtdetr_use"))
        self._detection_rtdetr_chk.setToolTip(tr("analyzer_detection_rtdetr_tt"))
        self._detection_rtdetr_chk.setChecked(
            str(analyzer_default_detection_mode() or "quality") != "off"
        )
        self._detection_rtdetr_chk.toggled.connect(self._sync_detection_option_widgets)
        detection_row.addWidget(self._detection_rtdetr_chk, 1)
        od_opt_lay.addLayout(detection_row)

        thresh_row = QHBoxLayout()
        self._detection_threshold_lbl = QLabel(tr("analyzer_rtdetr_threshold_label"))
        self._detection_threshold_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};background:transparent;border:none;"
        )
        self._detection_threshold_spin = QDoubleSpinBox()
        self._detection_threshold_spin.setRange(0.01, 0.99)
        self._detection_threshold_spin.setSingleStep(0.05)
        self._detection_threshold_spin.setDecimals(2)
        self._detection_threshold_spin.setValue(0.35)
        self._detection_threshold_spin.setToolTip(tr("analyzer_rtdetr_threshold_tt"))
        self._detection_threshold_spin.setMinimumWidth(88)
        thresh_row.addWidget(self._detection_threshold_lbl)
        thresh_row.addWidget(self._detection_threshold_spin, 0)
        thresh_row.addStretch()
        od_opt_lay.addLayout(thresh_row)

        self._rtdetr_threshold_hint = QLabel(tr("analyzer_rtdetr_threshold_hint"))
        self._rtdetr_threshold_hint.setWordWrap(True)
        self._rtdetr_threshold_hint.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;"
            f"background:transparent;border:none;"
        )
        od_opt_lay.addWidget(self._rtdetr_threshold_hint)

        # Model sekmesi: solda metrik listesi + EMOTIC notu, sağda SigLIP + RT-DETR (mockup hizası)
        model_left_col = QVBoxLayout()
        model_left_col.setSpacing(6)
        model_left_col.setContentsMargins(0, 0, 0, 0)
        model_left_col.addWidget(scroll_model, 1)
        model_left_col.addWidget(self._emotic_scheme_wrap, 0)

        model_right_col = QVBoxLayout()
        model_right_col.setSpacing(8)
        model_right_col.setContentsMargins(8, 0, 0, 0)
        model_right_col.addWidget(self._siglip_focus_wrap, 0)
        model_right_col.addWidget(self._object_detection_options_wrap, 0)
        model_right_col.addStretch(1)

        model_split = QHBoxLayout()
        model_split.setSpacing(12)
        model_split.addLayout(model_left_col, 56)
        model_split.addLayout(model_right_col, 44)
        model_inner.addLayout(model_split)

        self._metrics_seg = SegmentedControl(
            [tr("analyzer_metrics_tab_basic"), tr("analyzer_metrics_tab_model")]
        )
        self._metrics_stack = QStackedWidget()

        tab_basic_page = QWidget()
        tab_basic_lay = QVBoxLayout(tab_basic_page)
        tab_basic_lay.setContentsMargins(4, 8, 4, 8)
        tab_basic_lay.setSpacing(0)
        tab_basic_lay.addWidget(self._metric_group_basic)

        tab_model_page = QWidget()
        tab_model_lay = QVBoxLayout(tab_model_page)
        tab_model_lay.setContentsMargins(4, 8, 4, 8)
        tab_model_lay.setSpacing(0)
        tab_model_lay.addWidget(self._metric_group_model)

        self._metrics_stack.addWidget(tab_basic_page)
        self._metrics_stack.addWidget(tab_model_page)
        self._metrics_seg.current_changed.connect(self._metrics_stack.setCurrentIndex)
        mb_lay.addWidget(self._metrics_seg)
        mb_lay.addWidget(self._metrics_stack)
        left_col.addWidget(self._metrics_block)

        # Özet kartlar
        cards_row = QHBoxLayout()
        self.card_total   = AnalyzerMetricCard(tr("analyzer_card_total"),   PALETTE["accent_blue"])
        self.card_done    = AnalyzerMetricCard(tr("analyzer_card_done"),    PALETTE["accent_purple"])
        self.card_errors  = AnalyzerMetricCard(tr("analyzer_card_errors"),  PALETTE["error"])
        self.card_lum     = AnalyzerMetricCard(tr("analyzer_card_lum"),     PALETTE["accent_cyan"])
        self.card_entropy = AnalyzerMetricCard(tr("analyzer_card_entropy"), PALETTE["accent_green"])
        for card in (self.card_total, self.card_done, self.card_errors,
                     self.card_lum, self.card_entropy):
            cards_row.addWidget(card)
        left_col.addLayout(cards_row)

        # Butonlar
        btn_row = QHBoxLayout()
        self._start_btn  = StyledButton(tr("analyzer_start"),  "primary")
        self._cancel_btn = StyledButton(tr("hash_cancel"),     "danger")
        self._export_btn = StyledButton(tr("analyzer_export"), "success")
        self._cancel_btn.setEnabled(False)
        self._export_btn.setEnabled(False)
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._cancel_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._export_btn)
        left_col.addLayout(btn_row)

        prog_row = QHBoxLayout()
        self._progress   = QProgressBar()
        self._progress.setRange(0, 100)
        self._prog_label = QLabel("0%")
        self._prog_label.setFixedWidth(52)
        self._prog_label.setStyleSheet(
            f"color:{PALETTE['accent_blue']};font-weight:700;"
            f"background:transparent;border:none;")
        prog_row.addWidget(self._progress, 1)
        prog_row.addWidget(self._prog_label)
        left_col.addLayout(prog_row)
        self._status_label = QLabel("")
        self._status_label.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;"
            "background:transparent;border:none;"
        )
        left_col.addWidget(self._status_label)

        # Sağ sütun — log
        right_col = QVBoxLayout()
        self._log_lbl = QLabel(tr("analyzer_log_title"))
        self._log_lbl.setStyleSheet(
            f"font-size:12px;font-weight:600;"
            f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        right_col.addWidget(self._log_lbl)
        self._log_empty_hint = QLabel(tr("analyzer_log_empty_hint"))
        self._log_empty_hint.setWordWrap(True)
        self._log_empty_hint.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:12px;padding:0 0 8px 0;"
            "background:transparent;border:none;"
        )
        right_col.addWidget(self._log_empty_hint)
        self._log = LogPanel()
        right_col.addWidget(self._log, 1)

        main_row.addLayout(left_col, 1)
        main_row.addLayout(right_col, 1)
        root.addLayout(main_row, 1)

        # Bağlantılar
        self._start_btn.clicked.connect(self._start)
        self._cancel_btn.clicked.connect(self._cancel)
        self._export_btn.clicked.connect(self._export)

        register_theme_refresh_callback(self._refresh_analyzer_chrome)
        self._sync_log_empty_hint()
        self._refresh_torch_metric_availability()
        scb = self._metric_checks.get("scene_siglip")
        if scb is not None:
            scb.toggled.connect(self._sync_siglip_focus_widgets)
        ecb = self._metric_checks.get("emotion_emotic")
        if ecb is not None:
            ecb.toggled.connect(self._sync_emotic_scheme_widgets)
        odcb = self._metric_checks.get("object_detection")
        if odcb is not None:
            odcb.toggled.connect(self._sync_detection_option_widgets)
        self._sync_siglip_focus_widgets()
        self._sync_emotic_scheme_widgets()
        self._sync_detection_option_widgets()

    def _sync_log_empty_hint(self) -> None:
        if not hasattr(self, "_log_empty_hint"):
            return
        running = self._runner.is_running()
        has_rows = len(self._results) > 0
        self._log_empty_hint.setVisible(not has_rows and not running)

    def _refresh_analyzer_chrome(self):
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;"
            f"color:{PALETTE['text_primary']};background:transparent;border:none;"
        )
        card_colors = (
            (self.card_total, "accent_blue"),
            (self.card_done, "accent_purple"),
            (self.card_errors, "error"),
            (self.card_lum, "accent_cyan"),
            (self.card_entropy, "accent_green"),
        )
        for card, key in card_colors:
            card._color = PALETTE[key]
            card.apply_theme()
        self._prog_label.setStyleSheet(
            f"color:{PALETTE['accent_blue']};font-weight:700;"
            f"background:transparent;border:none;"
        )
        self._log_lbl.setStyleSheet(
            f"font-size:13px;font-weight:700;"
            f"color:{PALETTE['text_primary']};background:transparent;border:none;"
        )
        if hasattr(self, "_log_empty_hint"):
            self._log_empty_hint.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:12px;padding:0 0 8px 0;"
                "background:transparent;border:none;"
            )
        if hasattr(self, "_status_label"):
            self._status_label.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:12px;"
                "background:transparent;border:none;"
            )
        if hasattr(self, "_metric_group_basic"):
            self._metric_group_basic.setStyleSheet(
                _analyzer_metrics_group_stylesheet("analyzer_metrics_basic")
            )
            self._metric_group_basic.refresh_chrome_palette()
        if hasattr(self, "_metric_group_model"):
            self._metric_group_model.setStyleSheet(
                _analyzer_metrics_group_stylesheet("analyzer_metrics_model")
            )
            self._metric_group_model.refresh_chrome_palette()
        if hasattr(self, "_siglip_focus_title"):
            self._siglip_focus_title.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-weight:600;font-size:12px;"
                f"background:transparent;border:none;"
            )
        if hasattr(self, "_metrics_seg"):
            self._metrics_seg.apply_theme()
        if hasattr(self, "_metric_search"):
            self._metric_search.setStyleSheet(
                f"background:{PALETTE.get('bg_card2', PALETTE['bg_card'])};"
                f"border:1px solid {PALETTE['border']};border-radius:6px;"
                f"padding:2px 8px;color:{PALETTE['text_primary']};font-size:12px;"
            )
        if hasattr(self, "_emotic_scheme_title"):
            self._emotic_scheme_title.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-weight:600;font-size:12px;"
                f"background:transparent;border:none;"
            )
        if hasattr(self, "_emotic_scheme_body"):
            self._emotic_scheme_body.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;"
                f"background:transparent;border:none;"
            )
        if hasattr(self, "_rtdetr_threshold_hint"):
            self._rtdetr_threshold_hint.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;"
                f"background:transparent;border:none;"
            )

    # ── Public API ────────────────────────────────────────────────────────────

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            mode = FileMode.BATCH if mode == BatchSingleMode.BATCH else FileMode.SINGLE
        self._mode = mode
        self._input_batch.setVisible(mode == FileMode.BATCH)
        self._input_single.setVisible(mode == FileMode.SINGLE)

    def get_params(self) -> dict:
        detection_mode = (
            "quality" if self._detection_rtdetr_chk.isChecked() else "off"
        )
        prompts = self._siglip_custom_prompts_from_ui()
        sig_prof = str(self._siglip_focus_combo.currentData() or "default")
        if sig_prof not in ("default", "custom"):
            sig_prof = "default"
        return {
            "mode": file_mode_to_json(self._mode),
            "metrics": list(self._selected_metrics()),
            "detection_mode": detection_mode
            if detection_mode in {"quality", "off"}
            else "quality",
            "detection_threshold": float(self._detection_threshold_spin.value()),
            "siglip_focus_profile": sig_prof,
            "siglip_custom_prompts": prompts,
            "preprocess": {
                "apply_exif_orientation": self._pre_exif_chk.isChecked(),
                "max_long_edge_px": int(self._pre_max_edge_spin.value()),
            },
        }

    def set_params(self, p: dict):
        if "mode" in p:
            self.set_mode(parse_file_mode(p["mode"]))
        if "metrics" in p:
            for k, cb in self._metric_checks.items():
                cb.setChecked(k in p["metrics"])
            if hasattr(self, "_emotic_scheme_wrap"):
                self._sync_emotic_scheme_widgets()
        if "detection_mode" in p and hasattr(self, "_detection_rtdetr_chk"):
            mode = str(p.get("detection_mode") or "quality").strip().lower()
            if mode == "fast":
                mode = "quality"
            self._detection_rtdetr_chk.setChecked(mode != "off")
        if "detection_threshold" in p and hasattr(self, "_detection_threshold_spin"):
            try:
                v = float(p.get("detection_threshold", 0.35))
            except (TypeError, ValueError):
                v = 0.35
            sp = self._detection_threshold_spin
            sp.setValue(max(sp.minimum(), min(sp.maximum(), v)))
        pp = p.get("preprocess")
        if isinstance(pp, dict):
            if "apply_exif_orientation" in pp:
                self._pre_exif_chk.setChecked(bool(pp["apply_exif_orientation"]))
            if "max_long_edge_px" in pp:
                self._pre_max_edge_spin.setValue(int(pp["max_long_edge_px"]))
        if "siglip_focus_profile" in p and hasattr(self, "_siglip_focus_combo"):
            prof = str(p.get("siglip_focus_profile") or "default")
            idx = self._siglip_focus_combo.findData(prof)
            if idx >= 0:
                self._siglip_focus_combo.setCurrentIndex(idx)
        if "siglip_custom_prompts" in p and hasattr(self, "_siglip_prompt_list"):
            self._siglip_prompt_list.clear()
            raw = p.get("siglip_custom_prompts")
            if isinstance(raw, list):
                for line in raw:
                    t = str(line).strip()
                    if t:
                        self._siglip_prompt_list.addItem(t)
        if hasattr(self, "_siglip_focus_combo"):
            self._sync_siglip_focus_widgets()
        if hasattr(self, "_emotic_scheme_wrap"):
            self._sync_emotic_scheme_widgets()
        if hasattr(self, "_detection_rtdetr_chk"):
            self._sync_detection_option_widgets()

    # ── İç yardımcılar ───────────────────────────────────────────────────────

    def _set_all_metrics(self, state: bool):
        for cb in self._metric_checks.values():
            cb.setChecked(state)

    def _apply_metric_filter(self, query: str) -> None:
        """Metrik satırlarını isim/label ile filtrele (D10)."""
        q = query.strip().lower()
        for cb in self._metric_checks.values():
            row = cb.parent()
            if row is None:
                continue
            visible = (not q) or q in cb.text().lower()
            row.setVisible(visible)

    def _selected_metrics(self) -> set:
        return {k for k, cb in self._metric_checks.items() if cb.isChecked()}

    def _metric_tier(self, key: str) -> str:
        for m in self.ALL_METRICS:
            if m[0] == key:
                return m[3]
        return "l1"

    def _sync_siglip_focus_widgets(self, *_args) -> None:
        if not hasattr(self, "_siglip_focus_combo"):
            return
        cb = self._metric_checks.get("scene_siglip")
        enabled = cb is not None and cb.isChecked()
        if hasattr(self, "_siglip_focus_wrap"):
            self._siglip_focus_wrap.setVisible(enabled)
        custom = str(self._siglip_focus_combo.currentData() or "default") == "custom"
        self._siglip_focus_title.setEnabled(enabled)
        self._siglip_focus_combo.setEnabled(enabled)
        edit_on = enabled and custom
        self._siglip_prompt_edit.setEnabled(edit_on)
        self._siglip_prompt_add.setEnabled(edit_on)
        self._siglip_prompt_rem.setEnabled(edit_on)
        self._siglip_prompt_list.setEnabled(edit_on)

    def _sync_emotic_scheme_widgets(self, *_args) -> None:
        if not hasattr(self, "_emotic_scheme_wrap"):
            return
        cb = self._metric_checks.get("emotion_emotic")
        show = cb is not None and cb.isChecked()
        self._emotic_scheme_wrap.setVisible(show)

    def _sync_detection_option_widgets(self, *_args) -> None:
        if not hasattr(self, "_detection_rtdetr_chk"):
            return
        od = self._metric_checks.get("object_detection")
        cache_ok = model_cache_dir_for(vision_rtdetr_model_id()).exists()
        od_on = od is not None and od.isChecked()
        if hasattr(self, "_object_detection_options_wrap"):
            self._object_detection_options_wrap.setVisible(od_on)
        self._detection_rtdetr_chk.setEnabled(od_on and cache_ok)
        use_on = od_on and cache_ok and self._detection_rtdetr_chk.isChecked()
        if hasattr(self, "_detection_threshold_lbl"):
            self._detection_threshold_lbl.setEnabled(use_on)
        if hasattr(self, "_detection_threshold_spin"):
            self._detection_threshold_spin.setEnabled(use_on)
        if hasattr(self, "_rtdetr_threshold_hint"):
            self._rtdetr_threshold_hint.setEnabled(od_on)

    def _siglip_prompt_add_row(self) -> None:
        if not hasattr(self, "_siglip_prompt_edit"):
            return
        t = self._siglip_prompt_edit.text().strip()
        if not t:
            return
        if self._siglip_prompt_list.count() >= MAX_SIGLIP_ZERO_SHOT_LABELS:
            return
        self._siglip_prompt_list.addItem(t)
        self._siglip_prompt_edit.clear()

    def _siglip_prompt_remove_row(self) -> None:
        row = self._siglip_prompt_list.currentRow()
        if row >= 0:
            self._siglip_prompt_list.takeItem(row)

    def _siglip_custom_prompts_from_ui(self) -> list[str]:
        out: list[str] = []
        if not hasattr(self, "_siglip_prompt_list"):
            return out
        for i in range(self._siglip_prompt_list.count()):
            it = self._siglip_prompt_list.item(i)
            if it is not None and it.text().strip():
                out.append(it.text().strip())
        return out[:MAX_SIGLIP_ZERO_SHOT_LABELS]

    def _refresh_labels(self):
        """Dil değişikliğinde tüm etiketleri yenile."""
        if hasattr(self, "_hdr"):
            self._hdr.setText(tr("analyzer_title"))
        if hasattr(self, "_input_group"):
            self._input_group.setTitle(tr("hash_input_group"))
        if hasattr(self, "_metric_group_basic"):
            self._metric_group_basic.setTitle(tr("analyzer_metrics_basic"))
        if hasattr(self, "_metric_group_model"):
            self._metric_group_model.setTitle(tr("analyzer_metrics_model"))
        if hasattr(self, "_metrics_seg"):
            self._metrics_seg.set_labels(
                [tr("analyzer_metrics_tab_basic"), tr("analyzer_metrics_tab_model")]
            )
        if hasattr(self, "_metric_search"):
            self._metric_search.setPlaceholderText(tr("analyzer_metric_search_placeholder"))
        if hasattr(self, "_detection_rtdetr_chk"):
            self._detection_rtdetr_chk.setText(tr("analyzer_detection_rtdetr_use"))
            self._detection_rtdetr_chk.setToolTip(tr("analyzer_detection_rtdetr_tt"))
        if hasattr(self, "_emotic_scheme_title"):
            self._emotic_scheme_title.setText(tr("analyzer_emotic_scheme_title"))
        if hasattr(self, "_emotic_scheme_body"):
            self._emotic_scheme_body.setText(tr("analyzer_emotic_scheme_body"))
        if hasattr(self, "_detection_threshold_lbl"):
            self._detection_threshold_lbl.setText(tr("analyzer_rtdetr_threshold_label"))
        if hasattr(self, "_detection_threshold_spin"):
            self._detection_threshold_spin.setToolTip(tr("analyzer_rtdetr_threshold_tt"))
        if hasattr(self, "_rtdetr_threshold_hint"):
            self._rtdetr_threshold_hint.setText(tr("analyzer_rtdetr_threshold_hint"))
        if hasattr(self, "_preprocess_group"):
            self._preprocess_group.setTitle(tr("analyzer_preprocess_section"))
        if hasattr(self, "_pre_exif_chk"):
            self._pre_exif_chk.setText(tr("analyzer_preprocess_exif"))
            self._pre_exif_chk.setToolTip(tr("analyzer_preprocess_exif_tt"))
        if hasattr(self, "_pre_max_edge_lbl"):
            self._pre_max_edge_lbl.setText(tr("analyzer_preprocess_max_edge"))
        if hasattr(self, "_pre_max_edge_spin"):
            self._pre_max_edge_spin.setSpecialValueText(
                tr("analyzer_preprocess_unlimited"))
            self._pre_max_edge_spin.setToolTip(tr("analyzer_preprocess_max_edge_tt"))
        if hasattr(self, "_preset_block") and hasattr(self._preset_block, "refresh_labels"):
            self._preset_block.refresh_labels()
        if hasattr(self, "_input_batch"):
            self._input_batch.setLabel(tr("analyzer_folder_label"))
            self._input_batch.setPlaceholderText(tr("hash_folder_placeholder"))
        if hasattr(self, "_input_single"):
            self._input_single.setLabel(tr("analyzer_file_label"))
            self._input_single.setPlaceholderText(tr("hash_file_placeholder"))
        if hasattr(self, "_output_edit"):
            self._output_edit.setLabel(tr("scenario_output"))
            self._output_edit.setPlaceholderText(tr("analyzer_output_placeholder"))

        for key, _, _, _tier in self.ALL_METRICS:
            if key in self._metric_checks:
                base = _analyzer_metric_tr_base(key)
                self._metric_checks[key].setText(tr(base))
                base_tt = tr(f"{base}_tt")
                self._metric_checks[key].setToolTip(
                    _metric_tooltip_model_notes(
                        base_tt,
                        key,
                        onnx_keys=self.ONNX_METRIC_KEYS,
                        torch_keys=self.TORCH_VISION_METRIC_KEYS,
                        tr_fn=tr,
                    )
                )

        if hasattr(self, "_siglip_focus_title"):
            self._siglip_focus_title.setText(tr("analyzer_siglip_focus_title"))
        if hasattr(self, "_siglip_focus_combo"):
            self._siglip_focus_combo.setItemText(0, tr("analyzer_siglip_focus_default"))
            self._siglip_focus_combo.setItemText(1, tr("analyzer_siglip_focus_custom"))
            self._siglip_focus_combo.setToolTip(tr("analyzer_siglip_focus_tt"))
        if hasattr(self, "_siglip_prompt_edit"):
            self._siglip_prompt_edit.setPlaceholderText(
                tr("analyzer_siglip_prompt_placeholder"))
        if hasattr(self, "_siglip_prompt_add"):
            self._siglip_prompt_add.setText(tr("analyzer_siglip_add"))
        if hasattr(self, "_siglip_prompt_rem"):
            self._siglip_prompt_rem.setText(tr("analyzer_siglip_remove"))
        self._sync_siglip_focus_widgets()

        for attr, key in [("card_total",   "analyzer_card_total"),
                          ("card_done",    "analyzer_card_done"),
                          ("card_errors",  "analyzer_card_errors"),
                          ("card_lum",     "analyzer_card_lum"),
                          ("card_entropy", "analyzer_card_entropy")]:
            card = getattr(self, attr, None)
            if card and hasattr(card, "setLabel"):
                card.setLabel(tr(key))

        for attr, key in [("_sel_all_btn",  "analyzer_select_all"),
                          ("_sel_none_btn", "analyzer_select_none"),
                          ("_start_btn",    "analyzer_start"),
                          ("_cancel_btn",   "hash_cancel"),
                          ("_export_btn",   "analyzer_export")]:
            btn = getattr(self, attr, None)
            if btn:
                btn.setText(tr(key))

        if hasattr(self, "_log_lbl"):
            self._log_lbl.setText(tr("analyzer_log_title"))
        if hasattr(self, "_log_empty_hint"):
            self._log_empty_hint.setText(tr("analyzer_log_empty_hint"))
        if getattr(self, "_awaiting_first_progress", False) and hasattr(self, "_prog_label"):
            self._loading_stage_text = tr("analyzer_loading_models_short")
            self._render_loading_label()
        self._refresh_torch_metric_availability()

    def _refresh_torch_metric_availability(self) -> None:
        hint = tr("model_not_cached_hint")
        for metric_key, model_id in self.TORCH_METRIC_TO_MODEL_ID.items():
            cb = self._metric_checks.get(metric_key)
            if cb is None:
                continue
            ready = model_cache_dir_for(model_id).exists()
            cb.setEnabled(ready)
            base = tr(f"{_analyzer_metric_tr_base(metric_key)}_tt")
            extra = (
                tr("analyzer_metric_torch_gpu_note")
                if ready
                else tr("model_not_cached_tooltip").format(model=model_id, hint=hint)
            )
            cb.setToolTip(f"{base}\n{extra}")
            if not ready:
                cb.setChecked(False)
        self._sync_detection_option_widgets()

    # ── İş akışı ─────────────────────────────────────────────────────────────

    def _start(self):
        # Çalışan thread varsa tekrar başlatma
        if self._runner.is_running():
            return

        path = (self._input_batch.text().strip()
                if self._mode == FileMode.BATCH
                else self._input_single.text().strip())
        if not path:
            QMessageBox.warning(self, tr("warning_title"),
                                tr("analyzer_select_folder"))
            return

        metrics = self._selected_metrics()
        detection_threshold = float(self._detection_threshold_spin.value())
        if not metrics:
            QMessageBox.warning(self, tr("warning_title"),
                                tr("analyzer_select_metric"))
            return

        # Graceful degradation: ONNX dependent metrics are skipped if model is missing.
        classifier_std = {"classification_mobilenet", "classification_mobilevit"}
        classifier_hq = {"classification_imagenet_hq"}
        requested_std = metrics.intersection(classifier_std)
        requested_hq = metrics.intersection(classifier_hq)
        if requested_std and not check_onnx_model():
            metrics = metrics.difference(classifier_std)
            self._log.append_log(
                tr("onnx_model_not_found"), "warn")
            notify_graceful_degradation(
                "analyzer",
                "onnx_missing",
                skipped_metrics=sorted(requested_std),
            )
        if requested_hq and not check_onnx_classifier_hq():
            metrics = metrics.difference(classifier_hq)
            self._log.append_log(tr("onnx_hq_model_not_found"), "warn")
            notify_graceful_degradation(
                "analyzer",
                "onnx_hq_missing",
                skipped_metrics=sorted(requested_hq),
            )
        requested_seg = metrics.intersection({"semantic_segmentation"})
        if requested_seg and not check_segmentation_onnx_path():
            metrics = metrics.difference({"semantic_segmentation"})
            self._log.append_log(tr("analyzer_seg_onnx_missing"), "warn")
            notify_graceful_degradation(
                "analyzer",
                "segmentation_model_missing",
                skipped_metrics=["semantic_segmentation"],
            )
        if not metrics:
            QMessageBox.warning(
                self,
                tr("warning_title"),
                tr("analyzer_all_metrics_need_models"),
            )
            self._set_running(False)
            return

        stress = [m for m in metrics if self._metric_tier(m) in ("l4", "l5")]
        if len(stress) > 1 or (stress and len(metrics) > 4):
            reply = QMessageBox.question(
                self,
                tr("analyzer_heavy_warning_title"),
                tr("analyzer_heavy_warning_msg"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply == QMessageBox.StandardButton.No:
                return

        if "scene_siglip" in metrics and hasattr(self, "_siglip_focus_combo"):
            if str(self._siglip_focus_combo.currentData() or "default") == "custom":
                if not self._siglip_custom_prompts_from_ui():
                    QMessageBox.warning(
                        self,
                        tr("warning_title"),
                        tr("analyzer_siglip_custom_empty"),
                    )
                    return

        # UI sıfırla
        self._results.clear()
        self._done_count  = 0
        self._error_count = 0
        self.card_done.reset()
        self.card_errors.reset()
        self.card_lum.reset()
        self.card_entropy.reset()
        self._log.clear_log()
        self._awaiting_first_progress = True
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._start_loading_animation(tr("analyzer_loading_models_short"))
        self._export_btn.setEnabled(False)
        self._set_running(True)

        # ← FIX #11: card_total güvenli hesaplama
        try:
            if self._mode == FileMode.SINGLE:
                n = 1
            else:
                n = sum(1 for f in Path(path).iterdir()
                        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS)
            self.card_total.set_value(str(n))
        except Exception:
            self.card_total.set_value("?")

        try:
            gp = self.get_params()
            pp = normalize_preprocess_config(gp.get("preprocess"))
            det_mode = normalize_detection_mode_for_analysis(gp.get("detection_mode"))
            self._last_input_path = path
            self._worker = AnalysisWorker(
                path,
                self._mode,
                metrics,
                preprocess=pp,
                detection_mode=det_mode,
                detection_threshold=detection_threshold,
                siglip_focus_profile=str(gp.get("siglip_focus_profile", "default")),
                siglip_custom_prompts=list(gp.get("siglip_custom_prompts") or []),
            )
            self._runner.start(
                self._worker,
                bind_signals=self._bind_worker_signals,
                on_thread_finished=self._on_thread_finished,
            )
            event_bus.publish("worker.started", {"panel": "analyzer"})

        except Exception as e:
            self._log.append_log(f"Thread başlatma hatası: {e}", "err")
            self._set_running(False)

    def _cancel(self):
        self._runner.cancel_and_wait()
        self._awaiting_first_progress = False
        self._stop_loading_animation()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._status_label.setText("")
        self._set_running(False)
        event_bus.publish("worker.cancelled", {"panel": "analyzer"})

    def _bind_worker_signals(self, worker: AnalysisWorker):
        worker.progress.connect(self._on_progress)
        worker.log_message.connect(self._on_log)
        worker.loading_stage.connect(self._on_loading_stage)
        worker.loading_progress.connect(self._on_loading_progress)
        worker.image_done.connect(self._on_image_done)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_error)

    def _on_thread_finished(self):
        # worker.finished olayı _on_finished içinde metriklerle yayınlanır.
        pass

    # ── Sinyal alıcıları ──────────────────────────────────────────────────────

    def _on_log(self, msg: str, level: str):
        self._log.append_log(msg, level)

    def _on_loading_stage(self, text: str):
        if self._awaiting_first_progress:
            self._loading_stage_text = text
            self._render_loading_label()

    def _on_loading_progress(self, pct: int):
        if self._awaiting_first_progress:
            self._loading_target_pct = max(0, min(100, int(pct)))

    def _on_error(self, err: str):
        self._awaiting_first_progress = False
        self._stop_loading_animation()
        self._progress.setRange(0, 100)
        self._status_label.setText("")
        self._log.append_log(f"Hata: {err}", "err")
        self._error_count += 1
        self.card_errors.set_value(str(self._error_count))

    def _on_progress(self, pct: int):
        if self._awaiting_first_progress:
            self._awaiting_first_progress = False
            self._stop_loading_animation()
            self._progress.setRange(0, 100)
            self._status_label.setText("")
        self._progress.setValue(pct)
        self._prog_label.setText(f"{pct}%")

    def _on_image_done(self, row: dict):
        self._results.append(row)
        self._done_count += 1
        self.card_done.set_value(str(self._done_count))
        lums  = [r.get("Mean_Luminance", 0)
                 for r in self._results if "Mean_Luminance" in r]
        entrs = [r.get("Visual_Complexity_Entropy", 0)
                 for r in self._results if "Visual_Complexity_Entropy" in r]
        if lums:
            self.card_lum.set_value(f"{np.mean(lums):.2f}")
        if entrs:
            self.card_entropy.set_value(f"{np.mean(entrs):.3f}")
        self._sync_log_empty_hint()

    def _on_finished(self, results: list):
        # ← FIX #10: thread.quit() BURADAN KALDIRILDI — sinyal bağlantısı halleder
        self._awaiting_first_progress = False
        self._stop_loading_animation()
        self._progress.setRange(0, 100)
        self._status_label.setText("")
        self._set_running(False)
        event_bus.publish(
            "worker.finished",
            {
                "panel": "analyzer",
                "processed": int(len(results or [])),
                "total": int(len(results or [])),
                "errors": int(self._error_count),
                "error": None if int(self._error_count) <= 0 else "worker_partial_fail",
                "bytes_input": measure_input_bytes(getattr(self, "_last_input_path", None)),
            },
        )
        if results:
            self._export_btn.setEnabled(True)

    def _start_loading_animation(self, stage_text: str) -> None:
        self._loading_stage_text = stage_text
        self._loading_target_pct = 0
        self._loading_display_pct = 0
        self._progress.setValue(0)
        self._prog_label.setText("0%")
        self._loading_anim_idx = 0
        self._render_loading_label()
        if not self._loading_anim_timer.isActive():
            self._loading_anim_timer.start()

    def _stop_loading_animation(self) -> None:
        if self._loading_anim_timer.isActive():
            self._loading_anim_timer.stop()

    def _tick_loading_animation(self) -> None:
        if not self._awaiting_first_progress:
            self._stop_loading_animation()
            return
        if self._loading_display_pct < self._loading_target_pct:
            delta = self._loading_target_pct - self._loading_display_pct
            step = max(1, delta // 4)
            self._loading_display_pct = min(
                self._loading_target_pct, self._loading_display_pct + step
            )
            self._progress.setValue(self._loading_display_pct)
            self._prog_label.setText(f"{self._loading_display_pct}%")
        self._loading_anim_idx = (self._loading_anim_idx + 1) % len(self._loading_anim_frames)
        self._render_loading_label()

    def _render_loading_label(self) -> None:
        frame = self._loading_anim_frames[self._loading_anim_idx]
        text = self._loading_stage_text or tr("analyzer_loading_models_short")
        self._status_label.setText(f"{text} {frame}")

    def _set_running(self, running: bool):
        self._start_btn.setEnabled(not running)
        self._cancel_btn.setEnabled(running)
        self._sync_log_empty_hint()

    # ── Dışa aktarma ─────────────────────────────────────────────────────────

    def _export(self):
        if not self._results:
            return

        default_name = f"image_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        out_dir      = self._output_edit.text().strip()
        initial_path = (os.path.join(out_dir, default_name)
                        if out_dir and os.path.isdir(out_dir)
                        else default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Excel Kaydet", initial_path, "Excel (*.xlsx)")
        if not save_path:
            return

        try:
            export_analyzer_excel(save_path, self._results)
            self._log.append_log(f"Excel kaydedildi → {save_path}", "ok")
        except Exception as e:
            self._log.append_log(f"Dışa aktarma hatası: {e}", "err")