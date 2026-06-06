"""
YERB Suite - Settings Panel
İki sekme: Temel Ayarlar + Arayüz Ayarları
"""
from PySide6.QtCore import QObject, QSize, Signal, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QCheckBox, QDoubleSpinBox, QMessageBox,
    QTabWidget, QPushButton, QFileDialog, QSpinBox,
    QGroupBox, QSlider, QTextEdit, QScrollArea, QFrame, QApplication,
    QFontComboBox, QLineEdit,
)
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtCore import QUrl

import sys
import os
from datetime import datetime
from pathlib import Path

from utils.svg_icon import qicon_svg, render_svg_icon
from utils.ui_components import (
    PALETTE,
    THEME_IDS,
    THEMES_META,
    apply_appearance_from_settings,
    Divider,
    effective_palette_for_stylesheet,
    StyledButton,
    LogPanel,
    SectionGroup,
    set_glass_border_mode,
    register_theme_refresh_callback,
    set_glass_mode,
    set_text_tone,
    set_ui_typography,
)
from utils.translations import (
    get_language,
    get_supported_languages,
    register_language_change_callback,
    set_language,
    tr,
)
from application.services.config_paths_service import (
    get_config_dir,
    get_profiles_dir,
    get_scenarios_dir,
)
from application.services.settings_service import (
    create_backup_archive,
    export_all_config,
    get_settings,
    import_all_config,
    restore_backup_archive,
    save_settings as persist_settings,
)
from application.services.model_cache_service import (
    clear_hf_model_cache,
    clear_hf_cache_dir,
    dir_size_bytes,
    format_bytes,
    hf_model_cache_statuses,
    model_cache_dir_for,
    resolve_hf_cache_dir,
    vision_hf_model_ids,
)
from utils.table_display_limits import DEFAULT_TABLE_DISPLAY_ROW_CAP
from utils.settings_live_feedback import LiveSettingsHelper
from infrastructure.events import event_bus, settings_updated_payload
from infrastructure.runtime import WorkerRunner
from workers.hf_preload_worker import HfModelPreloadWorker

def _theme_combo_display_labels():
    """Geriye uyumluluk için bırakıldı — artık sadece ThemeGrid kullanılıyor."""
    labels = []
    for tid in THEME_IDS:
        if tid == "dark":
            labels.append(tr("settings_theme_dark"))
        elif tid == "light":
            labels.append(tr("settings_theme_light"))
        else:
            labels.append(tr(f"theme_{tid}"))
    return labels

class SettingsPanel(QWidget):
    """Settings Panel - İki sekme: Temel + Arayüz Ayarları"""
    restart_requested = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading_settings = False
        self._dirty_settings = False
        self._live_settings = LiveSettingsHelper(get_settings, persist_settings, self)
        self._hf_preload_runner = WorkerRunner(self)
        self._hf_preload_last_single_id: str | None = None
        self._build_ui()
        self._wire_settings_change_tracking()
        # İlk yüklemede tüm etiketleri ve combo box'ları doldur (AYARLAR YÜKLENMEDEN ÖNCE!)
        self._refresh_labels()
        # Şimdi ayarları yükle (combo box'lar dolu olduğundan seçimler görünecek)
        self._load_settings()
        self._set_dirty_state(False)
        # Dil değişikliğinde etiketleri yenile
        register_language_change_callback(self._refresh_labels)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(16)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self._header_icon = QLabel()
        self._header_icon.setFixedSize(32, 32)
        self._header_icon.setPixmap(
            render_svg_icon("settings", PALETTE["text_primary"], 28, catalog="nav")
        )
        self._header_title = QLabel(tr("menu_settings"))
        self._header_title.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
        )
        self._restart_badge = QLabel(tr("settings_restart_badge"))
        self._restart_badge.setObjectName("settingsRestartBadge")
        self._restart_badge.setStyleSheet(
            f"color:{PALETTE.get('warning','#F59E0B')};font-size:11px;font-weight:700;"
            f"background:{PALETTE.get('bg_card2','#131327')};border:1px solid "
            f"{PALETTE.get('warning','#F59E0B')};border-radius:6px;padding:2px 8px;"
        )
        self._restart_badge.setVisible(False)

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText(tr("settings_search_placeholder"))
        self._search_edit.setFixedHeight(28)
        self._search_edit.setFixedWidth(200)
        self._search_edit.setObjectName("settingsSearch")
        self._search_edit.setStyleSheet(
            f"background:{PALETTE.get('bg_card2','#131327')};border:1px solid "
            f"{PALETTE.get('border','#29324A')};border-radius:6px;"
            f"padding:2px 10px;color:{PALETTE.get('text_primary','#E2E8F0')};font-size:12px;"
        )
        self._search_edit.textChanged.connect(self._apply_search_filter)
        from PySide6.QtGui import QShortcut, QKeySequence
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.activated.connect(self._search_edit.setFocus)

        title_row.addWidget(self._header_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addWidget(self._header_title, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addWidget(self._restart_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch()
        title_row.addWidget(self._search_edit, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(title_row)
        outer.addWidget(Divider())

        # Tab Widget
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet(self._settings_tab_stylesheet())

        # Sekme 1: Temel Ayarlar
        self._basic_tab = self._create_basic_tab()
        self._tabs.addTab(self._basic_tab, tr("settings_basic_tab"))

        # Sekme 2: Arayüz Ayarları
        self._ui_tab = self._create_ui_tab()
        self._tabs.addTab(self._ui_tab, tr("settings_ui_tab"))

        # Sekme 3: Klavye Kısayolları (A7)
        self._kb_tab = self._create_keybinding_tab()
        self._tabs.addTab(self._kb_tab, tr("settings_keybinding_tab"))

        self._tabs.setIconSize(QSize(20, 20))
        self._tabs.currentChanged.connect(self._on_settings_tab_changed)

        outer.addWidget(self._tabs)

        # Alt butonlar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        
        self._restart_btn = StyledButton(tr("settings_restart"), "danger")
        self._restart_btn.setFixedHeight(40)
        self._restart_btn.setFixedWidth(140)
        self._restart_btn.clicked.connect(self._restart_application)
        
        self._save_btn = StyledButton(tr("settings_save"), "success")
        self._save_btn.setFixedHeight(40)
        self._save_btn.setFixedWidth(120)
        self._save_btn.clicked.connect(self._save_settings)
        
        btn_row.addWidget(self._restart_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._save_btn)
        outer.addLayout(btn_row)

        # Log panel
        outer.addSpacing(10)
        self._log = LogPanel()
        self._log.setMaximumHeight(120)
        self._log.setMinimumHeight(100)
        outer.addWidget(self._log)

        self._sync_settings_icons()
        register_theme_refresh_callback(self._sync_settings_icons)

    def _settings_tab_stylesheet(self) -> str:
        p = effective_palette_for_stylesheet()
        return f"""
            QTabWidget::pane {{
                border: 1px solid {p['glass_border_soft']};
                border-radius: 10px;
                background: {p['glass_surface_1']};
                top: -1px;
            }}
            QTabBar::tab {{
                background: {p['glass_surface_2']};
                color: {p['text_secondary']};
                padding: 10px 16px;
                margin-right: 6px;
                border: 1px solid {p['glass_border_soft']};
                border-bottom: none;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                font-weight: 700;
                font-size: 12px;
            }}
            QTabBar::tab:selected {{
                background: {p['glass_surface_3']};
                color: {p['text_primary']};
                border-color: {p['accent_blue']};
                border-bottom: 2px solid {p['accent_blue']};
            }}
            QTabBar::tab:hover:!selected {{
                background: {p['glass_surface_3']};
                color: {p['text_primary']};
            }}
        """

    def _resync_settings_palette_widgets(self) -> None:
        """Tema/metin tonu değişince ayarlar sekmesindeki satır içi PALETTE stillerini güncelle."""
        if hasattr(self, "_header_title"):
            self._header_title.setStyleSheet(
                f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            )
        if hasattr(self, "_tabs"):
            self._tabs.setStyleSheet(self._settings_tab_stylesheet())
        grp_attrs = (
            "_model_grp", "_folder_grp", "_backup_grp", "_export_grp", "_startup_grp",
            "_default_folder_grp", "_proc_grp", "_log_file_grp", "_cache_grp",
            "_hf_cache_grp",
            "_theme_grp", "_lang_grp", "_font_grp", "_scale_grp", "_density_grp", "_toast_grp",
            "_table_cap_grp", "_log_ui_grp",
            "_shortcut_grp",
        )
        for attr in grp_attrs:
            w = getattr(self, attr, None)
            if w is not None:
                w.setStyleSheet(self._groupbox_style())
        st12 = f"color:{PALETTE['text_secondary']};font-size:12px;"
        st11i = f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;"
        st11 = f"color:{PALETTE['text_secondary']};font-size:11px;"
        for attr in (
            "_model_lbl", "_config_path_lbl", "_profiles_path_lbl", "_scenarios_path_lbl",
            "_backup_info", "_export_info", "_default_input_lbl", "_default_output_lbl",
            "_log_path_lbl", "_cache_info",
        ):
            o = getattr(self, attr, None)
            if o is not None:
                o.setStyleSheet(st12)
        if hasattr(self, "_preview_lbl"):
            self._preview_lbl.setStyleSheet(st11i)
        if hasattr(self, "_lang_info"):
            self._lang_info.setStyleSheet(st11i)
        if hasattr(self, "_scale_info"):
            self._scale_info.setStyleSheet(st11)
        for btn_attr in (
            "_open_model_btn", "_open_config_btn", "_open_prof_btn", "_open_scen_btn",
            "_set_in_btn", "_clear_in_btn", "_set_out_btn", "_clear_out_btn", "_log_path_btn",
            "_open_hf_cache_btn", "_refresh_hf_cache_btn",
        ):
            b = getattr(self, btn_attr, None)
            if b is not None:
                b.setStyleSheet(self._link_btn_style())

    def _sync_settings_icons(self) -> None:
        """SVG ikonlar (sekme, başlık, bağlantı ve öne çıkan butonlar)."""
        self._resync_settings_palette_widgets()
        if hasattr(self, "_header_icon"):
            self._header_icon.setPixmap(
                render_svg_icon("settings", PALETTE["text_primary"], 28, catalog="nav")
            )
        if hasattr(self, "_tabs"):
            self._tabs.setTabIcon(0, qicon_svg("folder-open", PALETTE["text_primary"], 20))
            self._tabs.setTabIcon(1, qicon_svg("palette", PALETTE["text_primary"], 20))
        ac = PALETTE["accent_blue"]
        if hasattr(self, "_open_model_btn"):
            self._open_model_btn.setIcon(qicon_svg("folder-open", ac, 18))
            self._open_model_btn.setIconSize(QSize(18, 18))
        for name in ("_open_config_btn", "_open_prof_btn", "_open_scen_btn"):
            if hasattr(self, name):
                getattr(self, name).setIcon(qicon_svg("folder-open", ac, 18))
                getattr(self, name).setIconSize(QSize(18, 18))
        if hasattr(self, "_backup_all_btn"):
            self._backup_all_btn.setIcon(qicon_svg("package", "#FFFFFF", 18))
            self._backup_all_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_restore_btn"):
            self._restore_btn.setIcon(qicon_svg("folder-open", PALETTE["text_secondary"], 18))
            self._restore_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_export_settings_btn"):
            self._export_settings_btn.setIcon(qicon_svg("download", "#FFFFFF", 18))
            self._export_settings_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_import_settings_btn"):
            self._import_settings_btn.setIcon(qicon_svg("upload", "#FFFFFF", 18))
            self._import_settings_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_clear_cache_btn"):
            self._clear_cache_btn.setIcon(qicon_svg("trash-2", "#FFFFFF", 18))
            self._clear_cache_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_preload_hf_models_btn"):
            self._preload_hf_models_btn.setIcon(qicon_svg("download", "#FFFFFF", 18))
            self._preload_hf_models_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_clear_hf_cache_btn"):
            self._clear_hf_cache_btn.setIcon(qicon_svg("trash-2", "#FFFFFF", 18))
            self._clear_hf_cache_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_open_hf_cache_btn"):
            self._open_hf_cache_btn.setIcon(qicon_svg("folder-open", PALETTE["accent_blue"], 18))
            self._open_hf_cache_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_refresh_hf_cache_btn"):
            self._refresh_hf_cache_btn.setIcon(qicon_svg("refresh-cw", PALETTE["accent_blue"], 18))
            self._refresh_hf_cache_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_save_btn"):
            self._save_btn.setIcon(qicon_svg("save", "#FFFFFF", 18))
            self._save_btn.setIconSize(QSize(18, 18))
        if hasattr(self, "_restart_btn"):
            self._restart_btn.setIcon(qicon_svg("refresh-cw", "#FFFFFF", 18))
            self._restart_btn.setIconSize(QSize(18, 18))

    def _create_basic_tab(self):
        """Temel Ayarlar Sekmesi - Dosya yönetimi, config"""
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setSpacing(16)
        lay.setContentsMargins(16, 16, 16, 16)

        # === CONFIG KLASÖR YÖNETİMİ ===
        self._folder_grp = QGroupBox(tr("settings_config_folders"))
        self._folder_grp.setStyleSheet(self._groupbox_style())
        folder_lay = QVBoxLayout(self._folder_grp)
        folder_lay.setSpacing(10)

        # Config klasörü
        self._config_path_lbl = QLabel(f"{tr('settings_config_dir')}: {get_config_dir()}")
        self._config_path_lbl.setWordWrap(True)
        self._config_path_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        folder_lay.addWidget(self._config_path_lbl)

        # Profiller klasörü
        self._profiles_path_lbl = QLabel(f"{tr('settings_profiles_dir')}: {get_profiles_dir()}")
        self._profiles_path_lbl.setWordWrap(True)
        self._profiles_path_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        folder_lay.addWidget(self._profiles_path_lbl)

        # Senaryolar klasörü
        self._scenarios_path_lbl = QLabel(f"{tr('settings_scenarios_dir')}: {get_scenarios_dir()}")
        self._scenarios_path_lbl.setWordWrap(True)
        self._scenarios_path_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        folder_lay.addWidget(self._scenarios_path_lbl)

        # Butonlar
        btn_lay = QHBoxLayout()
        
        self._open_config_btn = QPushButton(tr("settings_open_config"))
        self._open_config_btn.setStyleSheet(self._link_btn_style())
        self._open_config_btn.clicked.connect(lambda: self._open_folder(get_config_dir()))
        
        self._open_prof_btn = QPushButton(tr("settings_open_profiles"))
        self._open_prof_btn.setStyleSheet(self._link_btn_style())
        self._open_prof_btn.clicked.connect(lambda: self._open_folder(get_profiles_dir()))
        
        self._open_scen_btn = QPushButton(tr("settings_open_scenarios"))
        self._open_scen_btn.setStyleSheet(self._link_btn_style())
        self._open_scen_btn.clicked.connect(lambda: self._open_folder(get_scenarios_dir()))

        btn_lay.addWidget(self._open_config_btn)
        btn_lay.addWidget(self._open_prof_btn)
        btn_lay.addWidget(self._open_scen_btn)
        btn_lay.addStretch()
        folder_lay.addLayout(btn_lay)

        lay.addWidget(self._folder_grp)

        # === YEDEKLEME & GERİ YÜKLEME ===
        self._backup_grp = QGroupBox(tr("settings_backup_restore"))
        self._backup_grp.setStyleSheet(self._groupbox_style())
        backup_lay = QVBoxLayout(self._backup_grp)
        backup_lay.setSpacing(10)

        self._backup_info = QLabel(tr("settings_backup_info"))
        self._backup_info.setWordWrap(True)
        self._backup_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        backup_lay.addWidget(self._backup_info)

        backup_btn_lay = QHBoxLayout()
        
        self._backup_all_btn = StyledButton(tr("settings_backup_all"), "primary")
        self._backup_all_btn.clicked.connect(self._backup_all)
        
        self._restore_btn = StyledButton(tr("settings_restore_backup"), "ghost")
        self._restore_btn.clicked.connect(self._restore_backup)

        backup_btn_lay.addWidget(self._backup_all_btn)
        backup_btn_lay.addWidget(self._restore_btn)
        backup_btn_lay.addStretch()
        backup_lay.addLayout(backup_btn_lay)

        lay.addWidget(self._backup_grp)

        # === DIŞA/İÇE AKTARMA ===
        self._export_grp = QGroupBox(tr("settings_import_export"))
        self._export_grp.setStyleSheet(self._groupbox_style())
        export_lay = QVBoxLayout(self._export_grp)
        export_lay.setSpacing(10)

        self._export_info = QLabel(tr("settings_export_info"))
        self._export_info.setWordWrap(True)
        self._export_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        export_lay.addWidget(self._export_info)

        export_btn_lay = QHBoxLayout()
        
        self._export_settings_btn = StyledButton(tr("settings_export_settings"), "info")
        self._export_settings_btn.clicked.connect(self._export_settings)
        
        self._import_settings_btn = StyledButton(tr("settings_import_settings"), "success")
        self._import_settings_btn.clicked.connect(self._import_settings)

        export_btn_lay.addWidget(self._export_settings_btn)
        export_btn_lay.addWidget(self._import_settings_btn)
        export_btn_lay.addStretch()
        export_lay.addLayout(export_btn_lay)

        lay.addWidget(self._export_grp)

        # === BAŞLANGIÇ AYARLARI ===
        self._startup_grp = QGroupBox(tr("settings_startup"))
        self._startup_grp.setStyleSheet(self._groupbox_style())
        startup_lay = QVBoxLayout(self._startup_grp)
        startup_lay.setSpacing(12)

        # Başlangıç paneli
        startup_panel_lay = QHBoxLayout()
        self._startup_panel_lbl = QLabel(tr("settings_startup_panel"))
        startup_panel_lay.addWidget(self._startup_panel_lbl)
        self._startup_combo = QComboBox()
        startup_panel_lay.addWidget(self._startup_combo)
        startup_panel_lay.addStretch()
        startup_lay.addLayout(startup_panel_lay)

        # Auto-save
        self._autosave_check = QCheckBox(tr("settings_autosave"))
        self._autosave_check.setChecked(True)
        startup_lay.addWidget(self._autosave_check)

        lay.addWidget(self._startup_grp)

        # === VARSAYILAN KLASÖR AYARLARI ===
        self._default_folder_grp = QGroupBox(tr("settings_default_folders"))
        self._default_folder_grp.setStyleSheet(self._groupbox_style())
        default_folder_lay = QVBoxLayout(self._default_folder_grp)
        default_folder_lay.setSpacing(10)

        # Varsayılan giriş klasörü
        in_row = QHBoxLayout()
        self._input_folder_lbl = QLabel(tr("settings_input_folder"))
        in_row.addWidget(self._input_folder_lbl)
        self._default_input_lbl = QLabel(tr("settings_not_set"))
        self._default_input_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        in_row.addWidget(self._default_input_lbl, 1)
        self._set_in_btn = QPushButton(tr("settings_set"))
        self._set_in_btn.setStyleSheet(self._link_btn_style())
        self._set_in_btn.clicked.connect(self._set_default_input_folder)
        in_row.addWidget(self._set_in_btn)
        self._clear_in_btn = QPushButton(tr("settings_clear"))
        self._clear_in_btn.setStyleSheet(self._link_btn_style())
        self._clear_in_btn.clicked.connect(self._clear_default_input_folder)
        in_row.addWidget(self._clear_in_btn)
        default_folder_lay.addLayout(in_row)

        # Varsayılan çıkış klasörü
        out_row = QHBoxLayout()
        self._output_folder_lbl = QLabel(tr("settings_output_folder"))
        out_row.addWidget(self._output_folder_lbl)
        self._default_output_lbl = QLabel(tr("settings_not_set"))
        self._default_output_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        out_row.addWidget(self._default_output_lbl, 1)
        self._set_out_btn = QPushButton(tr("settings_set"))
        self._set_out_btn.setStyleSheet(self._link_btn_style())
        self._set_out_btn.clicked.connect(self._set_default_output_folder)
        out_row.addWidget(self._set_out_btn)
        self._clear_out_btn = QPushButton(tr("settings_clear"))
        self._clear_out_btn.setStyleSheet(self._link_btn_style())
        self._clear_out_btn.clicked.connect(self._clear_default_output_folder)
        out_row.addWidget(self._clear_out_btn)
        default_folder_lay.addLayout(out_row)

        lay.addWidget(self._default_folder_grp)

        # === GELİŞMİŞ İŞLEM AYARLARI ===
        self._proc_grp = QGroupBox(tr("settings_advanced_processing"))
        self._proc_grp.setStyleSheet(self._groupbox_style())
        proc_lay = QVBoxLayout(self._proc_grp)
        proc_lay.setSpacing(12)

        # Hata durumunda dur
        self._stop_on_error_check = QCheckBox(tr("settings_stop_on_error"))
        self._stop_on_error_check.setChecked(True)
        proc_lay.addWidget(self._stop_on_error_check)

        # Dosya üzerine yazma
        self._overwrite_check = QCheckBox(tr("settings_overwrite_files"))
        self._overwrite_check.setStyleSheet("color: #EF4444;")
        proc_lay.addWidget(self._overwrite_check)

        lay.addWidget(self._proc_grp)

        # === LOG DOSYASI AYARLARI ===
        self._log_file_grp = QGroupBox(tr("settings_log_file"))
        self._log_file_grp.setStyleSheet(self._groupbox_style())
        log_file_lay = QVBoxLayout(self._log_file_grp)
        log_file_lay.setSpacing(10)

        # Log dosyasına kaydet
        self._log_file_check = QCheckBox(tr("settings_save_log_file"))
        log_file_lay.addWidget(self._log_file_check)

        # Log dosyası konumu
        log_path_row = QHBoxLayout()
        self._log_file_lbl = QLabel(tr("settings_log_file"))
        log_path_row.addWidget(self._log_file_lbl)
        self._log_path_lbl = QLabel("app.log")
        self._log_path_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        log_path_row.addWidget(self._log_path_lbl, 1)
        self._log_path_btn = QPushButton(tr("settings_browse"))
        self._log_path_btn.setStyleSheet(self._link_btn_style())
        self._log_path_btn.clicked.connect(self._select_log_file)
        log_path_row.addWidget(self._log_path_btn)
        log_file_lay.addLayout(log_path_row)

        # Log tutma süresi
        log_keep_row = QHBoxLayout()
        self._log_keep_lbl = QLabel(tr("settings_log_keep"))
        log_keep_row.addWidget(self._log_keep_lbl)
        self._log_keep_spin = QSpinBox()
        self._log_keep_spin.setRange(1, 30)
        self._log_keep_spin.setValue(7)
        log_keep_row.addWidget(self._log_keep_spin)
        log_keep_row.addStretch()
        log_file_lay.addLayout(log_keep_row)

        lay.addWidget(self._log_file_grp)

        # === ÖNBELLEK YÖNETİMİ ===
        self._cache_grp = QGroupBox(tr("settings_cache_management"))
        self._cache_grp.setStyleSheet(self._groupbox_style())
        cache_lay = QVBoxLayout(self._cache_grp)
        cache_lay.setSpacing(10)

        self._cache_info = QLabel(tr("settings_cache_info"))
        self._cache_info.setWordWrap(True)
        self._cache_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        cache_lay.addWidget(self._cache_info)

        cache_btn_row = QHBoxLayout()
        self._clear_cache_btn = StyledButton(tr("settings_clear_cache"), "warning")
        self._clear_cache_btn.clicked.connect(self._clear_cache)
        cache_btn_row.addWidget(self._clear_cache_btn)
        cache_btn_row.addStretch()
        cache_lay.addLayout(cache_btn_row)

        lay.addWidget(self._cache_grp)

        # === AI MODEL CACHE (HF) ===
        self._hf_cache_grp = QGroupBox(tr("settings_hf_cache_management"))
        self._hf_cache_grp.setStyleSheet(self._groupbox_style())
        hf_cache_lay = QVBoxLayout(self._hf_cache_grp)
        hf_cache_lay.setSpacing(10)

        self._hf_cache_info = QLabel(tr("settings_hf_cache_info"))
        self._hf_cache_info.setWordWrap(True)
        self._hf_cache_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        hf_cache_lay.addWidget(self._hf_cache_info)

        self._hf_cache_path_lbl = QLabel("")
        self._hf_cache_path_lbl.setWordWrap(True)
        self._hf_cache_path_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        hf_cache_lay.addWidget(self._hf_cache_path_lbl)

        self._hf_cache_size_lbl = QLabel("")
        self._hf_cache_size_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:12px;")
        hf_cache_lay.addWidget(self._hf_cache_size_lbl)

        model_pick_row = QHBoxLayout()
        self._hf_model_pick_lbl = QLabel(tr("settings_hf_model_pick"))
        model_pick_row.addWidget(self._hf_model_pick_lbl)
        self._hf_model_combo = QComboBox()
        for mid in vision_hf_model_ids():
            self._hf_model_combo.addItem(mid, mid)
        model_pick_row.addWidget(self._hf_model_combo, 1)
        model_pick_row.addStretch()
        hf_cache_lay.addLayout(model_pick_row)

        self._hf_models_status = QTextEdit()
        self._hf_models_status.setReadOnly(True)
        self._hf_models_status.setMinimumHeight(94)
        self._hf_models_status.setMaximumHeight(140)
        hf_cache_lay.addWidget(self._hf_models_status)

        hf_cache_btn_lay = QHBoxLayout()
        self._preload_hf_selected_btn = StyledButton(
            tr("settings_hf_preload_selected"), "success"
        )
        self._preload_hf_selected_btn.clicked.connect(self._preload_hf_selected_model)
        self._preload_hf_models_btn = StyledButton(tr("settings_hf_preload_models"), "primary")
        self._preload_hf_models_btn.clicked.connect(self._preload_hf_models)
        self._clear_hf_cache_btn = StyledButton(tr("settings_hf_clear_cache"), "warning")
        self._clear_hf_cache_btn.clicked.connect(self._clear_hf_cache)
        self._open_hf_cache_btn = QPushButton(tr("settings_hf_open_cache_folder"))
        self._open_hf_cache_btn.setStyleSheet(self._link_btn_style())
        self._open_hf_cache_btn.clicked.connect(self._open_hf_cache_folder)
        self._refresh_hf_cache_btn = QPushButton(tr("settings_hf_refresh_status"))
        self._refresh_hf_cache_btn.setStyleSheet(self._link_btn_style())
        self._refresh_hf_cache_btn.clicked.connect(self._refresh_hf_cache_status)
        self._copy_hf_cache_path_btn = QPushButton(tr("settings_hf_copy_model_path"))
        self._copy_hf_cache_path_btn.setStyleSheet(self._link_btn_style())
        self._copy_hf_cache_path_btn.clicked.connect(self._copy_selected_hf_model_cache_path)
        self._open_selected_hf_cache_btn = QPushButton(tr("settings_hf_open_selected_model"))
        self._open_selected_hf_cache_btn.setStyleSheet(self._link_btn_style())
        self._open_selected_hf_cache_btn.clicked.connect(self._open_selected_hf_model_cache_folder)
        self._clear_selected_hf_cache_btn = StyledButton(tr("settings_hf_clear_selected_model"), "danger")
        self._clear_selected_hf_cache_btn.clicked.connect(self._clear_selected_hf_model_cache)
        hf_cache_btn_lay.addWidget(self._preload_hf_selected_btn)
        hf_cache_btn_lay.addWidget(self._clear_selected_hf_cache_btn)
        hf_cache_btn_lay.addWidget(self._preload_hf_models_btn)
        hf_cache_btn_lay.addWidget(self._clear_hf_cache_btn)
        hf_cache_btn_lay.addWidget(self._open_hf_cache_btn)
        hf_cache_btn_lay.addWidget(self._open_selected_hf_cache_btn)
        hf_cache_btn_lay.addWidget(self._refresh_hf_cache_btn)
        hf_cache_btn_lay.addWidget(self._copy_hf_cache_path_btn)
        hf_cache_btn_lay.addStretch()
        hf_cache_lay.addLayout(hf_cache_btn_lay)

        lay.addWidget(self._hf_cache_grp)
        lay.addStretch()

        scroll.setWidget(content)
        
        # Tab layout
        tab_lay = QVBoxLayout(tab)
        tab_lay.setContentsMargins(0, 0, 0, 0)
        tab_lay.addWidget(scroll)
        
        return tab

    def _create_ui_tab(self):
        """Arayüz Ayarları Sekmesi - Tema, font, görünüm"""
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setSpacing(16)
        lay.setContentsMargins(16, 16, 16, 16)

        # === TEMA SEÇİMİ ===
        self._theme_grp = QGroupBox(tr("settings_theme"))
        self._theme_grp.setStyleSheet(self._groupbox_style())
        theme_lay = QVBoxLayout(self._theme_grp)
        theme_lay.setSpacing(12)

        # Tema seçimi — ThemeGrid (B1)
        from utils.theme_grid import ThemeGrid
        from application.services.settings_service import get_settings as _gs
        _cur_theme = _gs().get("theme", "dark")
        self._theme_grid = ThemeGrid(current_theme_id=_cur_theme)
        self._theme_grid.theme_selected.connect(self._on_theme_grid_changed)
        theme_lay.addWidget(self._theme_grid)

        # Tema önizleme
        self._preview_lbl = QLabel(tr("settings_theme_preview"))
        self._preview_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;")
        theme_lay.addWidget(self._preview_lbl)

        # Glass şiddeti
        glass_row = QHBoxLayout()
        self._glass_mode_lbl = QLabel("Glass Mode:")
        glass_row.addWidget(self._glass_mode_lbl)
        self._glass_mode_combo = QComboBox()
        self._glass_mode_combo.addItems(["Glass Soft", "Glass Strong"])
        self._glass_mode_combo.currentIndexChanged.connect(self._on_glass_mode_changed)
        glass_row.addWidget(self._glass_mode_combo, 1)
        glass_row.addStretch()
        theme_lay.addLayout(glass_row)

        border_row = QHBoxLayout()
        self._glass_border_lbl = QLabel("Glass Border:")
        border_row.addWidget(self._glass_border_lbl)
        self._glass_border_combo = QComboBox()
        self._glass_border_combo.addItems(["Soft", "Normal", "Off"])
        self._glass_border_combo.currentIndexChanged.connect(self._on_glass_border_changed)
        border_row.addWidget(self._glass_border_combo, 1)
        border_row.addStretch()
        theme_lay.addLayout(border_row)

        lay.addWidget(self._theme_grp)

        # === DİL SEÇİMİ ===
        self._lang_grp = QGroupBox(tr("settings_language"))
        self._lang_grp.setStyleSheet(self._groupbox_style())
        lang_lay = QVBoxLayout(self._lang_grp)
        lang_lay.setSpacing(12)

        lang_row = QHBoxLayout()
        self._lang_lbl = QLabel(f"{tr('settings_language')}:")
        lang_row.addWidget(self._lang_lbl)
        self._lang_combo = QComboBox()
        self._lang_combo.currentIndexChanged.connect(self._on_language_changed)
        lang_row.addWidget(self._lang_combo)
        lang_row.addStretch()
        lang_lay.addLayout(lang_row)

        self._lang_info = QLabel(tr("settings_lang_restart"))
        self._lang_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;")
        lang_lay.addWidget(self._lang_info)

        lay.addWidget(self._lang_grp)

        # === FONT AYARLARI ===
        self._font_grp = QGroupBox(tr("settings_font"))
        self._font_grp.setStyleSheet(self._groupbox_style())
        font_lay = QVBoxLayout(self._font_grp)
        font_lay.setSpacing(12)

        # Font seçimi (tüm yüklü yazı tipleri; önizleme ile)
        font_family_row = QHBoxLayout()
        self._font_family_lbl = QLabel(tr("settings_font_family"))
        font_family_row.addWidget(self._font_family_lbl)
        self._font_combo = QFontComboBox()
        self._font_combo.setMaxVisibleItems(24)
        self._font_combo.setCurrentFont(QFont("Inter", 13))
        self._font_combo.activated.connect(self._on_typography_live_changed)
        font_family_row.addWidget(self._font_combo, 1)
        font_family_row.addStretch()
        font_lay.addLayout(font_family_row)

        # Font boyutu
        font_size_row = QHBoxLayout()
        self._font_size_lbl = QLabel(tr("settings_font_size"))
        font_size_row.addWidget(self._font_size_lbl)
        self._font_size_spin = QSpinBox()
        self._font_size_spin.setRange(9, 24)
        self._font_size_spin.setValue(13)
        self._font_size_spin.valueChanged.connect(self._on_typography_live_changed)
        font_size_row.addWidget(self._font_size_spin)
        font_size_row.addStretch()
        font_lay.addLayout(font_size_row)

        # Kalın font
        self._bold_font_check = QCheckBox(tr("settings_bold_font"))
        self._bold_font_check.toggled.connect(self._on_typography_live_changed)
        font_lay.addWidget(self._bold_font_check)

        # Metin kontrastı (yazı renkleri — tema + ince ayar)
        tone_row = QHBoxLayout()
        self._text_tone_lbl = QLabel(tr("settings_text_tone"))
        tone_row.addWidget(self._text_tone_lbl)
        self._text_tone_combo = QComboBox()
        self._text_tone_combo.addItems([
            tr("settings_text_tone_default"),
            tr("settings_text_tone_soft"),
            tr("settings_text_tone_strong"),
        ])
        self._text_tone_combo.currentIndexChanged.connect(self._on_text_tone_changed)
        tone_row.addWidget(self._text_tone_combo, 1)
        tone_row.addStretch()
        font_lay.addLayout(tone_row)

        lay.addWidget(self._font_grp)

        # === UI ÖLÇEKLEME ===
        self._scale_grp = QGroupBox(tr("settings_ui_scale"))
        self._scale_grp.setStyleSheet(self._groupbox_style())
        scale_lay = QVBoxLayout(self._scale_grp)
        scale_lay.setSpacing(12)

        scale_row = QHBoxLayout()
        self._scale_lbl = QLabel(tr("settings_ui_scale_label"))
        scale_row.addWidget(self._scale_lbl)
        self._scale_combo = QComboBox()
        self._scale_combo.currentIndexChanged.connect(self._on_scale_preference_changed)
        scale_row.addWidget(self._scale_combo)
        scale_row.addStretch()
        scale_lay.addLayout(scale_row)

        self._scale_info = QLabel(tr("settings_scale_info"))
        self._scale_info.setWordWrap(True)
        self._scale_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;")
        scale_lay.addWidget(self._scale_info)

        lay.addWidget(self._scale_grp)

        # === YOĞUNLUK & BOŞLUK ===
        self._density_grp = QGroupBox(tr("settings_density"))
        self._density_grp.setStyleSheet(self._groupbox_style())
        density_lay = QVBoxLayout(self._density_grp)
        density_lay.setSpacing(12)

        # Yoğunluk
        density_row = QHBoxLayout()
        self._density_lbl = QLabel(tr("settings_ui_density"))
        density_row.addWidget(self._density_lbl)
        self._density_combo = QComboBox()
        self._density_combo.currentIndexChanged.connect(self._on_density_live_changed)
        density_row.addWidget(self._density_combo)
        density_row.addStretch()
        density_lay.addLayout(density_row)

        # Animasyonlar
        self._animations_check = QCheckBox(tr("settings_animations"))
        self._animations_check.setChecked(True)
        self._animations_check.toggled.connect(self._on_motion_preferences_changed)
        density_lay.addWidget(self._animations_check)

        motion_row = QHBoxLayout()
        self._motion_profile_lbl = QLabel(tr("settings_motion_profile"))
        motion_row.addWidget(self._motion_profile_lbl)
        self._motion_profile_combo = QComboBox()
        self._motion_profile_combo.currentIndexChanged.connect(self._on_motion_preferences_changed)
        motion_row.addWidget(self._motion_profile_combo)
        motion_row.addStretch()
        density_lay.addLayout(motion_row)

        self._motion_profile_hint = QLabel(tr("settings_motion_profile_hint"))
        self._motion_profile_hint.setWordWrap(True)
        self._motion_profile_hint.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;")
        density_lay.addWidget(self._motion_profile_hint)

        lay.addWidget(self._density_grp)

        # === TOAST (tamamlanma bildirimleri) ===
        self._toast_grp = QGroupBox(tr("settings_toast_group"))
        self._toast_grp.setStyleSheet(self._groupbox_style())
        toast_lay = QVBoxLayout(self._toast_grp)
        toast_lay.setSpacing(12)

        self._toast_enable_check = QCheckBox(tr("settings_toast_enable"))
        self._toast_enable_check.setChecked(True)
        toast_lay.addWidget(self._toast_enable_check)

        toast_dur_row = QHBoxLayout()
        self._toast_duration_lbl = QLabel(tr("settings_toast_duration"))
        toast_dur_row.addWidget(self._toast_duration_lbl)
        self._toast_duration_sec_spin = QSpinBox()
        self._toast_duration_sec_spin.setRange(2, 10)
        self._toast_duration_sec_spin.setValue(4)
        self._toast_duration_sec_spin.setSuffix(f" {tr('settings_seconds_suffix')}")
        toast_dur_row.addWidget(self._toast_duration_sec_spin)
        toast_dur_row.addStretch()
        toast_lay.addLayout(toast_dur_row)

        self._toast_hint = QLabel(tr("settings_toast_hint"))
        self._toast_hint.setWordWrap(True)
        self._toast_hint.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;")
        toast_lay.addWidget(self._toast_hint)

        self._toast_enable_check.toggled.connect(self._toast_duration_sec_spin.setEnabled)

        lay.addWidget(self._toast_grp)

        # === TABLO GÖRÜNÜMÜ (Hash / Renamer önizleme) ===
        self._table_cap_grp = QGroupBox(tr("settings_table_row_cap_group"))
        self._table_cap_grp.setStyleSheet(self._groupbox_style())
        table_cap_lay = QVBoxLayout(self._table_cap_grp)
        table_cap_lay.setSpacing(12)

        cap_row = QHBoxLayout()
        self._table_row_cap_lbl = QLabel(tr("settings_table_row_cap_label"))
        cap_row.addWidget(self._table_row_cap_lbl)
        self._table_row_cap_spin = QSpinBox()
        self._table_row_cap_spin.setRange(500, 50_000)
        self._table_row_cap_spin.setSingleStep(500)
        self._table_row_cap_spin.setValue(5000)
        cap_row.addWidget(self._table_row_cap_spin)
        cap_row.addStretch()
        table_cap_lay.addLayout(cap_row)

        self._table_row_cap_hint = QLabel(tr("settings_table_row_cap_hint"))
        self._table_row_cap_hint.setWordWrap(True)
        self._table_row_cap_hint.setStyleSheet(
            f"color:{PALETTE['text_secondary']};font-size:11px;font-style:italic;"
        )
        table_cap_lay.addWidget(self._table_row_cap_hint)

        lay.addWidget(self._table_cap_grp)

        # === LOG AYARLARI ===
        self._log_ui_grp = QGroupBox(tr("settings_log"))
        self._log_ui_grp.setStyleSheet(self._groupbox_style())
        log_lay = QVBoxLayout(self._log_ui_grp)
        log_lay.setSpacing(12)

        # Log seviyesi
        log_row = QHBoxLayout()
        self._log_level_lbl = QLabel(tr("settings_log_level"))
        log_row.addWidget(self._log_level_lbl)
        self._log_combo = QComboBox()
        log_row.addWidget(self._log_combo)
        log_row.addStretch()
        log_lay.addLayout(log_row)

        # Log panel yüksekliği
        log_height_row = QHBoxLayout()
        self._log_height_lbl = QLabel(tr("settings_log_height"))
        log_height_row.addWidget(self._log_height_lbl)
        self._log_height_spin = QSpinBox()
        self._log_height_spin.setRange(80, 200)
        self._log_height_spin.setValue(120)
        log_height_row.addWidget(self._log_height_spin)
        log_height_row.addStretch()
        log_lay.addLayout(log_height_row)

        lay.addWidget(self._log_ui_grp)

        lay.addStretch()

        scroll.setWidget(content)
        
        # Tab layout
        tab_lay = QVBoxLayout(tab)
        tab_lay.setContentsMargins(0, 0, 0, 0)
        tab_lay.addWidget(scroll)
        
        return tab

    def _groupbox_style(self):
        p = effective_palette_for_stylesheet()
        return f"""
            QGroupBox {{
                color: {p['text_primary']};
                font-weight: bold;
                border: 1px solid {p['glass_border_soft']};
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 8px;
                padding-bottom: 8px;
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 {p['glass_surface_1']},
                    stop:1 {p['glass_surface_2']});
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 6px;
                color: {p['accent_blue']};
            }}
        """

    def _link_btn_style(self):
        return f"""
            QPushButton {{
                background: transparent;
                color: {PALETTE['accent_blue']};
                border: none;
                text-decoration: underline;
                font-size: 12px;
            }}
            QPushButton:hover {{ color: {PALETTE['accent_orange']}; }}
        """

    def _open_folder(self, path: str):
        """Klasörü varsayılan dosya yöneticisinde aç"""
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self._log.append_log(tr("settings_folder_opened").format(path=path), "info")

    def _set_default_input_folder(self):
        """Varsayılan giriş klasörü seç"""
        path = QFileDialog.getExistingDirectory(self, tr("settings_select_input_folder"))
        if path:
            self._default_input_lbl.setText(path)
            self._log.append_log(tr("settings_input_folder_set").format(path=path), "ok")

    def _clear_default_input_folder(self):
        """Varsayılan giriş klasörünü temizle"""
        self._default_input_lbl.setText(tr("settings_not_set"))
        self._log.append_log(tr("settings_input_folder_cleared"), "info")

    def _set_default_output_folder(self):
        """Varsayılan çıkış klasörü seç"""
        path = QFileDialog.getExistingDirectory(self, tr("settings_select_output_folder"))
        if path:
            self._default_output_lbl.setText(path)
            self._log.append_log(tr("settings_output_folder_set").format(path=path), "ok")

    def _clear_default_output_folder(self):
        """Varsayılan çıkış klasörünü temizle"""
        self._default_output_lbl.setText(tr("settings_not_set"))
        self._log.append_log(tr("settings_output_folder_cleared"), "info")

    def _select_log_file(self):
        """Log dosyası konumu seç"""
        path, _ = QFileDialog.getSaveFileName(self, tr("settings_select_log_file"), "app.log", "Log Dosyası (*.log);;Tüm Dosyalar (*)")
        if path:
            self._log_path_lbl.setText(path)
            self._log.append_log(tr("settings_log_file_set").format(path=path), "info")

    def _clear_cache(self):
        """Önbelleği temizle"""
        reply = QMessageBox.question(self, tr("settings_cache_confirm_title"), 
            tr("settings_cache_confirm_msg"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply != QMessageBox.StandardButton.Yes:
            return
            
        try:
            import tempfile
            import glob
            
            # Geçici dosyaları temizle
            temp_dirs = [tempfile.gettempdir()]
            cache_patterns = ['*.tmp', '*.cache', '*.preview.*', '*_preview.*']
            
            deleted_count = 0
            for temp_dir in temp_dirs:
                for pattern in cache_patterns:
                    for file in glob.glob(os.path.join(temp_dir, pattern), recursive=True):
                        try:
                            if os.path.isfile(file):
                                os.remove(file)
                                deleted_count += 1
                        except Exception as e:
                            self._log.append_log(f"Cache delete skipped: {e}", "warn")
            
            self._log.append_log(tr("settings_cache_cleared").format(count=deleted_count), "ok")
            QMessageBox.information(self, tr("settings_cache_clear_success"), tr("settings_cache_cleared").format(count=deleted_count))
        except Exception as e:
            self._log.append_log(tr("settings_cache_clear_error").format(error=e), "err")

    def _refresh_hf_cache_status(self):
        cache_dir = resolve_hf_cache_dir()
        size = dir_size_bytes(cache_dir)
        statuses = hf_model_cache_statuses(vision_hf_model_ids(), cache_dir=cache_dir)
        self._hf_cache_path_lbl.setText(
            tr("settings_hf_cache_path").format(path=str(cache_dir))
        )
        self._hf_cache_size_lbl.setText(
            tr("settings_hf_cache_size").format(size=format_bytes(size))
        )
        lines: list[str] = []
        for st in statuses:
            state = tr("settings_hf_status_ready") if st["exists"] else tr("settings_hf_status_missing")
            lines.append(
                tr("settings_hf_model_line").format(
                    model=st["model_id"],
                    status=state,
                    size=st["size_human"],
                    updated=st["updated_at"],
                )
            )
        self._hf_models_status.setPlainText("\n".join(lines))

    def _open_hf_cache_folder(self):
        cache_dir = resolve_hf_cache_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._open_folder(str(cache_dir))

    def _copy_selected_hf_model_cache_path(self):
        selected = str(self._hf_model_combo.currentData() or "").strip()
        picked_path = str(model_cache_dir_for(selected))
        if not picked_path:
            return
        QApplication.clipboard().setText(picked_path)
        self._log.append_log(
            tr("settings_hf_model_path_copied").format(path=picked_path), "ok"
        )

    def _open_selected_hf_model_cache_folder(self):
        selected = str(self._hf_model_combo.currentData() or "").strip()
        if not selected:
            return
        model_dir = model_cache_dir_for(selected)
        model_dir.mkdir(parents=True, exist_ok=True)
        self._open_folder(str(model_dir))

    def _clear_selected_hf_model_cache(self):
        selected = str(self._hf_model_combo.currentData() or "").strip()
        if not selected:
            return
        reply = QMessageBox.question(
            self,
            tr("settings_hf_clear_title"),
            tr("settings_hf_clear_selected_confirm").format(model=selected),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        files, dirs = clear_hf_model_cache(selected)
        self._log.append_log(
            tr("settings_hf_clear_selected_done").format(model=selected, files=files, dirs=dirs),
            "ok",
        )
        self._refresh_hf_cache_status()

    def _set_hf_preload_buttons_enabled(self, enabled: bool) -> None:
        for attr in ("_preload_hf_models_btn", "_preload_hf_selected_btn"):
            w = getattr(self, attr, None)
            if w is not None:
                w.setEnabled(enabled)

    def _bind_hf_preload_worker(self, worker: QObject) -> None:
        worker.progress.connect(self._on_hf_preload_progress)
        worker.finished.connect(self._on_hf_preload_finished)

    def _on_hf_preload_progress(self, model_id: str, current: int, total: int) -> None:
        self._log.append_log(
            tr("settings_hf_preload_progress").format(
                model=model_id, current=current, total=total
            ),
            "info",
        )

    def _on_hf_preload_finished(self, loaded: list, errors: list) -> None:
        self._set_hf_preload_buttons_enabled(True)
        self._refresh_hf_cache_status()
        single_id = self._hf_preload_last_single_id
        self._hf_preload_last_single_id = None
        try:
            if loaded:
                self._log.append_log(
                    tr("settings_hf_preload_ok").format(count=len(loaded)), "ok"
                )
            for err in errors:
                self._log.append_log(err, "err")
            if errors:
                QMessageBox.warning(
                    self,
                    tr("warning_title"),
                    tr("settings_hf_preload_partial").format(
                        ok=len(loaded), err=len(errors)
                    ),
                )
            elif loaded:
                if single_id:
                    QMessageBox.information(
                        self,
                        tr("success_title"),
                        tr("settings_hf_preload_selected_ok").format(model=single_id),
                    )
                else:
                    QMessageBox.information(
                        self,
                        tr("success_title"),
                        tr("settings_hf_preload_ok").format(count=len(loaded)),
                    )
        except Exception as e:
            self._log.append_log(tr("settings_hf_preload_error").format(error=e), "err")
            QMessageBox.critical(
                self, tr("warning_title"), tr("settings_hf_preload_error").format(error=e)
            )

    def _preload_hf_models(self):
        if self._hf_preload_runner.is_running():
            QMessageBox.information(
                self,
                tr("info_title"),
                tr("settings_hf_preload_already_running"),
            )
            return
        model_ids = vision_hf_model_ids()
        msg = tr("settings_hf_preload_confirm").format(count=len(model_ids))
        reply = QMessageBox.question(
            self,
            tr("settings_hf_preload_title"),
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._hf_preload_last_single_id = None
        self._set_hf_preload_buttons_enabled(False)
        self._log.append_log(
            tr("settings_hf_preload_started").format(count=len(model_ids)), "info"
        )
        worker = HfModelPreloadWorker(model_ids)
        self._hf_preload_runner.start(
            worker,
            bind_signals=self._bind_hf_preload_worker,
        )

    def _preload_hf_selected_model(self):
        if self._hf_preload_runner.is_running():
            QMessageBox.information(
                self,
                tr("info_title"),
                tr("settings_hf_preload_already_running"),
            )
            return
        model_id = str(self._hf_model_combo.currentData() or "").strip()
        if not model_id:
            return
        reply = QMessageBox.question(
            self,
            tr("settings_hf_preload_title"),
            tr("settings_hf_preload_selected_confirm").format(model=model_id),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._hf_preload_last_single_id = model_id
        self._set_hf_preload_buttons_enabled(False)
        self._log.append_log(
            tr("settings_hf_preload_started").format(count=1), "info"
        )
        worker = HfModelPreloadWorker([model_id])
        self._hf_preload_runner.start(
            worker,
            bind_signals=self._bind_hf_preload_worker,
        )

    def _clear_hf_cache(self):
        reply = QMessageBox.question(
            self,
            tr("settings_hf_clear_title"),
            tr("settings_hf_clear_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        cache_dir = resolve_hf_cache_dir()
        deleted_files, deleted_dirs = clear_hf_cache_dir(cache_dir)
        self._log.append_log(
            tr("settings_hf_clear_done").format(files=deleted_files, dirs=deleted_dirs),
            "ok",
        )
        self._refresh_hf_cache_status()

    def _backup_all(self):
        """Tüm config dosyalarını yedekle"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"yerb_backup_{timestamp}.zip"
        
        path, _ = QFileDialog.getSaveFileName(self, tr("settings_backup_title"), default_name, "ZIP (*.zip)")
        if not path:
            return
            
        try:
            create_backup_archive(path)
            self._log.append_log(tr("settings_backup_success").format(path=path), "ok")
        except Exception as e:
            self._log.append_log(tr("settings_backup_error").format(error=e), "err")

    def _restore_backup(self):
        """Yedek dosyasından geri yükle"""
        path, _ = QFileDialog.getOpenFileName(self, tr("settings_restore_title"), "", "ZIP (*.zip)")
        if not path:
            return
            
        reply = QMessageBox.question(self, tr("profile_confirm_title"), 
            tr("settings_restore_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply != QMessageBox.StandardButton.Yes:
            return
            
        try:
            restore_backup_archive(path)
            self._log.append_log(tr("settings_restore_success"), "ok")
            QMessageBox.information(self, tr("settings_restore_info"), tr("settings_restore_complete"))
        except Exception as e:
            self._log.append_log(tr("settings_restore_error").format(error=e), "err")

    def _export_settings(self):
        """Ayarları dışa aktar"""
        path, _ = QFileDialog.getSaveFileName(self, tr("settings_export_settings"), "yerb_settings.json", "JSON (*.json)")
        if path:
            try:
                export_all_config(path)
                self._log.append_log(tr("settings_export_success").format(path=path), "ok")
            except Exception as e:
                self._log.append_log(tr("settings_export_error").format(error=e), "err")

    def _import_settings(self):
        """Ayarları içe aktar"""
        path, _ = QFileDialog.getOpenFileName(self, tr("settings_import_settings"), "", "JSON (*.json)")
        if path:
            try:
                import_all_config(path)
                self._load_settings()
                self._set_dirty_state(False)
                self._log.append_log(tr("settings_import_success"), "ok")
                QMessageBox.information(self, tr("settings_restore_info"), tr("settings_import_success"))
            except Exception as e:
                self._log.append_log(tr("settings_import_error").format(error=e), "err")

    def _load_settings(self):
        settings = get_settings()
        
        self._loading_settings = True
        
        # Temel Ayarlar
        panel_map = {"home": 0, "hash": 1, "analyzer": 2, "image_quality_enhancer": 3, "renamer": 4, "resizer": 5, "editor": 6, "morph": 7, "profile": 8}
        self._startup_combo.setCurrentIndex(panel_map.get(settings.get("startup_panel", "home"), 0))
        self._autosave_check.setChecked(settings.get("autosave", True))
        
        # Arayüz Ayarları
        theme_id = settings.get("theme", "dark")
        if hasattr(self, "_theme_grid"):
            self._theme_grid.set_current(theme_id)
        
        lang = settings.get("language", "tr")
        self._set_language_combo_by_code(lang)
        
        ff = settings.get("font_family", "Inter")
        self._font_combo.blockSignals(True)
        self._font_combo.setCurrentFont(QFont(ff, int(settings.get("font_size", 13))))
        self._font_combo.blockSignals(False)
        self._font_size_spin.setValue(settings.get("font_size", 13))
        self._bold_font_check.setChecked(settings.get("font_bold", False))
        gm = settings.get("glass_mode", "soft")
        self._glass_mode_combo.blockSignals(True)
        self._glass_mode_combo.setCurrentIndex(1 if gm == "strong" else 0)
        self._glass_mode_combo.blockSignals(False)
        gbm = settings.get("glass_border_mode", "soft")
        self._glass_border_combo.blockSignals(True)
        self._glass_border_combo.setCurrentIndex({"soft": 0, "normal": 1, "off": 2}.get(gbm, 0))
        self._glass_border_combo.blockSignals(False)
        tt = settings.get("text_tone", "default")
        self._text_tone_combo.blockSignals(True)
        self._text_tone_combo.setCurrentIndex({"default": 0, "soft": 1, "strong": 2}.get(tt, 0))
        self._text_tone_combo.blockSignals(False)
        
        scale_idx = min(settings.get("ui_scale_idx", 2), 4)
        self._scale_combo.setCurrentIndex(scale_idx)
        
        density_idx = min(settings.get("ui_density_idx", 1), 2)
        self._density_combo.setCurrentIndex(density_idx)
        
        self._animations_check.setChecked(settings.get("animations", True))
        mp = str(settings.get("motion_profile", "normal")).lower()
        mp_idx = self._motion_profile_combo.findData(mp)
        fallback_idx = 1 if self._motion_profile_combo.count() > 1 else 0
        self._motion_profile_combo.setCurrentIndex(mp_idx if mp_idx >= 0 else fallback_idx)

        self._toast_enable_check.setChecked(settings.get("toast_enabled", True))
        ms = int(settings.get("toast_duration_ms", 3800))
        self._toast_duration_sec_spin.setValue(max(2, min(10, (ms + 500) // 1000)))
        self._toast_duration_sec_spin.setEnabled(self._toast_enable_check.isChecked())

        trc = int(settings.get("table_display_row_cap", DEFAULT_TABLE_DISPLAY_ROW_CAP))
        self._table_row_cap_spin.setValue(max(500, min(50_000, trc)))
        
        log_map = {"info": 0, "debug": 1, "error": 2}
        self._log_combo.setCurrentIndex(log_map.get(settings.get("log_level", "info"), 0))
        self._log_height_spin.setValue(settings.get("log_height", 120))
        
        self._stop_on_error_check.setChecked(settings.get("stop_on_error", True))
        
        # Yeni işlem ayarları
        self._overwrite_check.setChecked(settings.get("overwrite_files", False))
        
        # Varsayılan klasörler
        input_folder = settings.get("default_input_folder", "")
        self._default_input_lbl.setText(input_folder if input_folder else tr("settings_not_set"))
        output_folder = settings.get("default_output_folder", "")
        self._default_output_lbl.setText(output_folder if output_folder else tr("settings_not_set"))
        
        # Log dosyası ayarları
        self._log_file_check.setChecked(settings.get("log_to_file", False))
        log_path = settings.get("log_file_path", "app.log")
        self._log_path_lbl.setText(log_path)
        self._log_keep_spin.setValue(settings.get("log_keep_days", 7))
        self._refresh_hf_cache_status()
        
        self._loading_settings = False
        self._set_dirty_state(False)

    def _on_language_changed(self, idx: int):
        if self._loading_settings:
            return
        lang = self._lang_combo.itemData(idx)
        if not lang:
            lang = get_language()
        set_language(lang)
        self._log.append_log(f"{tr('settings_language')}: {self._lang_combo.currentText()}", "info")
        QMessageBox.information(self, tr("info"), tr("lang_restart_prompt").format(self._lang_combo.currentText()))

    def _on_typography_live_changed(self, *args):
        if self._loading_settings:
            return
        fam = self._font_combo.currentFont().family()
        set_ui_typography(fam, self._font_size_spin.value(), self._bold_font_check.isChecked())

    def _on_text_tone_changed(self, idx: int):
        if self._loading_settings:
            return
        keys = ("default", "soft", "strong")
        set_text_tone(keys[idx] if 0 <= idx < len(keys) else "default")

    def _on_glass_mode_changed(self, idx: int):
        if self._loading_settings:
            return
        set_glass_mode("strong" if idx == 1 else "soft")
        self._log.append_log("Glass mode changed", "ok")

    def _on_glass_border_changed(self, idx: int):
        if self._loading_settings:
            return
        keys = ("soft", "normal", "off")
        set_glass_border_mode(keys[idx] if 0 <= idx < len(keys) else "soft")
        self._log.append_log("Glass border mode changed", "ok")

    def _on_theme_grid_changed(self, theme_id: str) -> None:
        from utils.ui_components import set_theme
        set_theme(theme_id)
        self._log.append_log(tr("settings_theme_selected").format(theme_id), "ok")

    def _on_density_live_changed(self, *_args) -> None:
        """UI yogunluk degisikligini canli uygula."""
        if self._loading_settings:
            return
        settings = self._live_settings.update({"ui_density_idx": self._density_combo.currentIndex()})
        event_bus.publish(
            "settings.updated",
            settings_updated_payload(
                ["ui_density_idx"],
                {"ui_density_idx": self._density_combo.currentIndex()},
                source="settings_panel",
            ),
        )
        apply_appearance_from_settings(settings)

    def _on_scale_preference_changed(self, *_args) -> None:
        """UI olcek secimini aninda kaydet; tam etki icin yeniden baslatma gerekir."""
        if self._loading_settings:
            return
        self._live_settings.update({"ui_scale_idx": self._scale_combo.currentIndex()})
        event_bus.publish(
            "settings.updated",
            settings_updated_payload(
                ["ui_scale_idx"],
                {"ui_scale_idx": self._scale_combo.currentIndex()},
                source="settings_panel",
            ),
        )
        self._live_settings.debounce("scale_restart_notice", 350, self._emit_scale_restart_notice)

    def _emit_scale_restart_notice(self) -> None:
        self._log.append_log(tr("settings_restart_required"), "info")

    def _restart_application(self):
        reply = QMessageBox.question(self, tr("info"), tr("settings_restart_confirm"),
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self._log.append_log(tr("settings_restart_signal_sent"), "info")
            self.restart_requested.emit()

    def _save_settings(self):
        panel_map = {0: "home", 1: "hash", 2: "analyzer", 3: "image_quality_enhancer", 4: "renamer", 5: "resizer", 6: "editor", 7: "morph", 8: "profile"}
        log_map = {0: "info", 1: "debug", 2: "error"}
        theme_id = self._theme_grid.current_theme() if hasattr(self, "_theme_grid") else "dark"

        settings = {
            "startup_panel": panel_map.get(self._startup_combo.currentIndex(), "home"),
            "autosave": self._autosave_check.isChecked(),
            "theme": theme_id,
            "theme_idx": list(THEME_IDS).index(theme_id) if theme_id in THEME_IDS else 0,
            "language": self._current_language_code(),
            "font_family": self._font_combo.currentFont().family(),
            "font_size": self._font_size_spin.value(),
            "font_bold": self._bold_font_check.isChecked(),
            "glass_mode": ("soft", "strong")[
                min(max(0, self._glass_mode_combo.currentIndex()), 1)
            ],
            "glass_border_mode": ("soft", "normal", "off")[
                min(max(0, self._glass_border_combo.currentIndex()), 2)
            ],
            "text_tone": ("default", "soft", "strong")[
                min(max(0, self._text_tone_combo.currentIndex()), 2)
            ],
            "ui_scale_idx": self._scale_combo.currentIndex(),
            "ui_density_idx": self._density_combo.currentIndex(),
            "animations": self._animations_check.isChecked(),
            "motion_profile": str(self._motion_profile_combo.currentData() or "normal"),
            "toast_enabled": self._toast_enable_check.isChecked(),
            "toast_duration_ms": self._toast_duration_sec_spin.value() * 1000,
            "table_display_row_cap": self._table_row_cap_spin.value(),
            "log_level": log_map.get(self._log_combo.currentIndex(), "info"),
            "log_height": self._log_height_spin.value(),
            "stop_on_error": self._stop_on_error_check.isChecked(),
            "overwrite_files": self._overwrite_check.isChecked(),
            "default_input_folder": self._default_input_lbl.text() if self._default_input_lbl.text() != tr("settings_not_set") else "",
            "default_output_folder": self._default_output_lbl.text() if self._default_output_lbl.text() != tr("settings_not_set") else "",
            "log_to_file": self._log_file_check.isChecked(),
            "log_file_path": self._log_path_lbl.text(),
            "log_keep_days": self._log_keep_spin.value()
        }
        from utils.keybinding_registry import KeybindingRegistry
        kb: dict[str, str] = {}
        for bid, (seq, _label, _default) in KeybindingRegistry.instance().all_bindings().items():
            if seq:
                kb[bid] = seq
        settings["keybindings"] = kb
        persist_settings(settings)
        event_bus.publish(
            "settings.updated",
            settings_updated_payload(
                list(settings.keys()),
                dict(settings),
                source="settings_panel",
            ),
        )
        self._log.append_log(tr("settings_save_success"), "ok")
        QMessageBox.information(self, tr("settings_save_complete"), tr("settings_save_info"))
        self._set_dirty_state(False)

    def _on_motion_preferences_changed(self, *_args) -> None:
        """Animasyon ayarlarini canli uygula: bir sonraki etkileşimde aktif olur."""
        if self._loading_settings:
            return
        self._live_settings.update(
            {
                "animations": self._animations_check.isChecked(),
                "motion_profile": str(self._motion_profile_combo.currentData() or "normal"),
            }
        )
        event_bus.publish(
            "settings.updated",
            settings_updated_payload(
                ["animations", "motion_profile"],
                {
                    "animations": self._animations_check.isChecked(),
                    "motion_profile": str(self._motion_profile_combo.currentData() or "normal"),
                },
                source="settings_panel",
            ),
        )

    def _on_settings_tab_changed(self, index: int) -> None:
        """Klavye Kısayolları sekmesi açıldığında satırları yenile."""
        if index == 2 and hasattr(self, "_kb_grid"):
            self._kb_rebuild_rows()

    def _create_keybinding_tab(self) -> QWidget:
        """Klavye Kısayolları Sekmesi (A7) — canlı çakışma feedback."""
        from utils.keybinding_registry import KeybindingRegistry
        from PySide6.QtWidgets import QKeySequenceEdit, QGridLayout, QFrame

        self._kb_reg = KeybindingRegistry.instance()
        self._kb_row_widgets: dict[str, tuple[QLabel, QKeySequenceEdit, QLabel]] = {}

        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        inner = QWidget()
        self._kb_grid = QGridLayout(inner)
        self._kb_grid.setContentsMargins(16, 16, 16, 16)
        self._kb_grid.setSpacing(8)
        self._kb_grid.setColumnStretch(1, 1)
        scroll.setWidget(inner)

        # Başlık satırı
        hdr_action = QLabel(tr("settings_kb_action"))
        hdr_shortcut = QLabel(tr("settings_kb_shortcut"))
        hdr_status = QLabel(tr("settings_kb_status"))
        for lbl in (hdr_action, hdr_shortcut, hdr_status):
            lbl.setStyleSheet(
                f"color:{PALETTE.get('text_secondary','#94A3B8')};"
                "font-size:11px;font-weight:700;background:transparent;border:none;"
            )
        self._kb_grid.addWidget(hdr_action,   0, 0)
        self._kb_grid.addWidget(hdr_shortcut, 0, 1)
        self._kb_grid.addWidget(hdr_status,   0, 2)

        self._kb_rebuild_rows()

        # Sıfırla butonu
        reset_row = QHBoxLayout()
        reset_row.addStretch()
        self._kb_reset_btn = StyledButton(tr("settings_kb_reset_all"), "secondary", size="sm")
        self._kb_reset_btn.clicked.connect(self._kb_reset_all)
        reset_row.addWidget(self._kb_reset_btn)
        outer.addLayout(reset_row)

        return tab

    def _kb_rebuild_rows(self) -> None:
        """Keybinding satırlarını kaynak üzerinden yeniden oluştur."""
        from utils.keybinding_registry import KeybindingRegistry
        from PySide6.QtWidgets import QKeySequenceEdit

        reg = KeybindingRegistry.instance()
        # Clear all rows except header (row 0): delete widgets at rows 1+
        for row in range(1, self._kb_grid.rowCount()):
            for col in range(self._kb_grid.columnCount()):
                item = self._kb_grid.itemAtPosition(row, col)
                if item and item.widget():
                    w = item.widget()
                    self._kb_grid.removeWidget(w)
                    w.deleteLater()

        self._kb_row_widgets.clear()
        for row_idx, (bid, (seq, label, default)) in enumerate(
            reg.all_bindings().items(), start=1
        ):
            lbl_w = QLabel(label)
            lbl_w.setStyleSheet(
                f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;"
                "background:transparent;border:none;"
            )

            edit_w = QKeySequenceEdit()
            edit_w.setKeySequence(seq)
            edit_w.setStyleSheet(
                f"QKeySequenceEdit {{background:{PALETTE.get('bg_card2','#131327')};"
                f"border:1.5px solid {PALETTE.get('border','#29324A')};"
                "border-radius:6px;padding:4px 8px;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;}}"
            )

            status_w = QLabel()
            status_w.setFixedWidth(160)
            status_w.setWordWrap(True)
            status_w.setStyleSheet(
                "font-size:11px;background:transparent;border:none;"
            )

            edit_w.editingFinished.connect(
                lambda _bid=bid, _edit=edit_w, _status=status_w: 
                    self._kb_on_edited(_bid, _edit, _status)
            )

            self._kb_grid.addWidget(lbl_w,    row_idx, 0)
            self._kb_grid.addWidget(edit_w,   row_idx, 1)
            self._kb_grid.addWidget(status_w, row_idx, 2)
            self._kb_row_widgets[bid] = (lbl_w, edit_w, status_w)

    def _kb_on_edited(
        self, bid: str, edit: "QKeySequenceEdit", status: QLabel
    ) -> None:
        """Kullanıcı kısayol girişini tamamlayınca çakışma kontrol et."""
        from utils.keybinding_registry import KeybindingRegistry
        reg = KeybindingRegistry.instance()
        seq_str = edit.keySequence().toString()

        conflict_id = reg.conflict_for(seq_str, exclude_id=bid)
        if conflict_id:
            conflict_label = reg.label_for(conflict_id)
            ok_color = PALETTE.get("error", "#F87171")
            status.setText(f"⚠ {tr('settings_kb_conflict')}: {conflict_label}")
            status.setStyleSheet(
                f"color:{ok_color};font-size:11px;background:transparent;border:none;"
            )
            edit.setStyleSheet(
                f"QKeySequenceEdit {{background:{PALETTE.get('bg_card2','#131327')};"
                f"border:1.5px solid {ok_color};"
                "border-radius:6px;padding:4px 8px;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;}}"
            )
        else:
            assigned = reg.assign(bid, seq_str)
            ok_color = PALETTE.get("accent_green", "#4ADE80")
            status.setText(f"✓ {tr('settings_kb_saved')}" if assigned else "")
            status.setStyleSheet(
                f"color:{ok_color};font-size:11px;background:transparent;border:none;"
            )
            edit.setStyleSheet(
                f"QKeySequenceEdit {{background:{PALETTE.get('bg_card2','#131327')};"
                f"border:1.5px solid {PALETTE.get('border','#29324A')};"
                "border-radius:6px;padding:4px 8px;"
                f"color:{PALETTE.get('text_primary','#E2E8F0')};font-size:13px;}}"
            )

    def _kb_reset_all(self) -> None:
        from utils.keybinding_registry import KeybindingRegistry
        KeybindingRegistry.instance().reset_all()
        for bid, (_, edit_w, status_w) in self._kb_row_widgets.items():
            seq = KeybindingRegistry.instance().sequence_for(bid)
            edit_w.setKeySequence(seq)
            status_w.setText("")

    def _refresh_labels(self):
        """Dil değişikliğinde tüm etiketleri yenile"""
        self._loading_settings = True
        
        # Sekme başlıkları
        self._tabs.setTabText(0, tr("settings_basic_tab"))
        self._tabs.setTabText(1, tr("settings_ui_tab"))
        self._tabs.setTabText(2, tr("settings_keybinding_tab"))
        if hasattr(self, "_header_title"):
            self._header_title.setText(tr("menu_settings"))
        if hasattr(self, "_restart_badge"):
            self._restart_badge.setText(tr("settings_restart_badge"))
        if hasattr(self, "_search_edit"):
            self._search_edit.setPlaceholderText(tr("settings_search_placeholder"))

        # Buton metinleri
        self._save_btn.setText(tr("settings_save"))
        self._restart_btn.setText(tr("settings_restart"))
        
        # Config Klasörleri
        if hasattr(self, '_folder_grp'):
            self._folder_grp.setTitle(tr("settings_config_folders"))
        if hasattr(self, '_open_config_btn'):
            self._open_config_btn.setText(tr("settings_open_config"))
        if hasattr(self, '_open_prof_btn'):
            self._open_prof_btn.setText(tr("settings_open_profiles"))
        if hasattr(self, '_open_scen_btn'):
            self._open_scen_btn.setText(tr("settings_open_scenarios"))
        if hasattr(self, '_config_path_lbl') or hasattr(self, '_profiles_path_lbl') or hasattr(self, '_scenarios_path_lbl'):
            if hasattr(self, '_config_path_lbl'):
                self._config_path_lbl.setText(f"{tr('settings_config_dir')}: {get_config_dir()}")
            if hasattr(self, '_profiles_path_lbl'):
                self._profiles_path_lbl.setText(f"{tr('settings_profiles_dir')}: {get_profiles_dir()}")
            if hasattr(self, '_scenarios_path_lbl'):
                self._scenarios_path_lbl.setText(f"{tr('settings_scenarios_dir')}: {get_scenarios_dir()}")
        
        # Yedekleme & Geri Yükleme
        if hasattr(self, '_backup_grp'):
            self._backup_grp.setTitle(tr("settings_backup_restore"))
        if hasattr(self, '_backup_info'):
            self._backup_info.setText(tr("settings_backup_info"))
        if hasattr(self, '_backup_all_btn'):
            self._backup_all_btn.setText(tr("settings_backup_all"))
        if hasattr(self, '_restore_btn'):
            self._restore_btn.setText(tr("settings_restore_backup"))
        
        # Dışa/İçe Aktarma
        if hasattr(self, '_export_grp'):
            self._export_grp.setTitle(tr("settings_import_export"))
        if hasattr(self, '_export_info'):
            self._export_info.setText(tr("settings_export_info"))
        if hasattr(self, '_export_settings_btn'):
            self._export_settings_btn.setText(tr("settings_export_settings"))
        if hasattr(self, '_import_settings_btn'):
            self._import_settings_btn.setText(tr("settings_import_settings"))
        
        # Başlangıç Ayarları
        if hasattr(self, '_startup_grp'):
            self._startup_grp.setTitle(tr("settings_startup"))
        if hasattr(self, '_startup_panel_lbl'):
            self._startup_panel_lbl.setText(tr("settings_startup_panel"))
        if hasattr(self, '_autosave_check'):
            self._autosave_check.setText(tr("settings_autosave"))
        # Başlangıç paneli seçeneklerini güncelle
        if hasattr(self, '_startup_combo'):
            current = self._startup_combo.currentIndex()
            self._startup_combo.clear()
            self._startup_combo.addItems([tr("menu_home"), tr("menu_hash"), tr("menu_analyzer"),
                                           tr("menu_image_quality_enhancer"), tr("menu_renamer"),
                                           tr("menu_resizer"), tr("menu_editor"), tr("menu_morph"), tr("menu_profile")])
            self._startup_combo.setCurrentIndex(current)
        
        # Varsayılan Klasörler
        if hasattr(self, '_default_folder_grp'):
            self._default_folder_grp.setTitle(tr("settings_default_folders"))
        if hasattr(self, '_input_folder_lbl'):
            self._input_folder_lbl.setText(tr("settings_input_folder"))
        if hasattr(self, '_output_folder_lbl'):
            self._output_folder_lbl.setText(tr("settings_output_folder"))
        if hasattr(self, '_set_in_btn'):
            self._set_in_btn.setText(tr("settings_set"))
        if hasattr(self, '_clear_in_btn'):
            self._clear_in_btn.setText(tr("settings_clear"))
        if hasattr(self, '_set_out_btn'):
            self._set_out_btn.setText(tr("settings_set"))
        if hasattr(self, '_clear_out_btn'):
            self._clear_out_btn.setText(tr("settings_clear"))
        
        # Gelişmiş İşlem Ayarları
        if hasattr(self, '_proc_grp'):
            self._proc_grp.setTitle(tr("settings_advanced_processing"))
        if hasattr(self, '_overwrite_check'):
            self._overwrite_check.setText(tr("settings_overwrite_files"))
        
        # Log Dosyası Ayarları
        if hasattr(self, '_log_file_grp'):
            self._log_file_grp.setTitle(tr("settings_log_file"))
        if hasattr(self, '_log_file_check'):
            self._log_file_check.setText(tr("settings_save_log_file"))
        if hasattr(self, '_log_file_lbl'):
            self._log_file_lbl.setText(tr("settings_log_file"))
        if hasattr(self, '_log_path_btn'):
            self._log_path_btn.setText(tr("settings_browse"))
        if hasattr(self, '_log_keep_lbl'):
            self._log_keep_lbl.setText(tr("settings_log_keep"))
        
        # Önbellek Yönetimi
        if hasattr(self, '_cache_grp'):
            self._cache_grp.setTitle(tr("settings_cache_management"))
        if hasattr(self, '_cache_info'):
            self._cache_info.setText(tr("settings_cache_info"))
        if hasattr(self, '_clear_cache_btn'):
            self._clear_cache_btn.setText(tr("settings_clear_cache"))
        if hasattr(self, "_hf_cache_grp"):
            self._hf_cache_grp.setTitle(tr("settings_hf_cache_management"))
        if hasattr(self, "_hf_cache_info"):
            self._hf_cache_info.setText(tr("settings_hf_cache_info"))
        if hasattr(self, "_preload_hf_models_btn"):
            self._preload_hf_models_btn.setText(tr("settings_hf_preload_models"))
        if hasattr(self, "_preload_hf_selected_btn"):
            self._preload_hf_selected_btn.setText(tr("settings_hf_preload_selected"))
        if hasattr(self, "_clear_hf_cache_btn"):
            self._clear_hf_cache_btn.setText(tr("settings_hf_clear_cache"))
        if hasattr(self, "_open_hf_cache_btn"):
            self._open_hf_cache_btn.setText(tr("settings_hf_open_cache_folder"))
        if hasattr(self, "_refresh_hf_cache_btn"):
            self._refresh_hf_cache_btn.setText(tr("settings_hf_refresh_status"))
        if hasattr(self, "_copy_hf_cache_path_btn"):
            self._copy_hf_cache_path_btn.setText(tr("settings_hf_copy_model_path"))
        if hasattr(self, "_open_selected_hf_cache_btn"):
            self._open_selected_hf_cache_btn.setText(tr("settings_hf_open_selected_model"))
        if hasattr(self, "_clear_selected_hf_cache_btn"):
            self._clear_selected_hf_cache_btn.setText(tr("settings_hf_clear_selected_model"))
        if hasattr(self, "_hf_model_pick_lbl"):
            self._hf_model_pick_lbl.setText(tr("settings_hf_model_pick"))
        if hasattr(self, "_hf_cache_path_lbl") and hasattr(self, "_hf_cache_size_lbl"):
            self._refresh_hf_cache_status()
        
        # UI Tab - Tema
        if hasattr(self, '_theme_grp'):
            self._theme_grp.setTitle(tr("settings_theme"))
        if hasattr(self, '_theme_lbl'):
            self._theme_lbl.setText(f"{tr('settings_theme')}:")
        if hasattr(self, '_glass_mode_lbl'):
            self._glass_mode_lbl.setText("Glass Mode:")
        if hasattr(self, '_glass_border_lbl'):
            self._glass_border_lbl.setText("Glass Border:")
        if hasattr(self, '_preview_lbl'):
            self._preview_lbl.setText(tr("settings_theme_preview"))
        if hasattr(self, '_theme_grid'):
            self._theme_grid.apply_theme()
        
        # UI Tab - Dil
        if hasattr(self, '_lang_grp'):
            self._lang_grp.setTitle(tr("settings_language"))
        if hasattr(self, '_lang_lbl'):
            self._lang_lbl.setText(f"{tr('settings_language')}:")
        if hasattr(self, '_lang_info'):
            self._lang_info.setText(tr("settings_lang_restart"))
        # Dil combo box'ını doldur
        if hasattr(self, '_lang_combo'):
            self._rebuild_language_combo(keep_current=True)
        
        # UI Tab - Font
        if hasattr(self, '_font_grp'):
            self._font_grp.setTitle(tr("settings_font"))
        if hasattr(self, '_font_family_lbl'):
            self._font_family_lbl.setText(tr("settings_font_family"))
        if hasattr(self, '_font_size_lbl'):
            self._font_size_lbl.setText(tr("settings_font_size"))
        if hasattr(self, '_bold_font_check'):
            self._bold_font_check.setText(tr("settings_bold_font"))
        if hasattr(self, '_text_tone_lbl'):
            self._text_tone_lbl.setText(tr("settings_text_tone"))
        if hasattr(self, '_text_tone_combo'):
            cur = self._text_tone_combo.currentIndex()
            self._text_tone_combo.blockSignals(True)
            self._text_tone_combo.clear()
            self._text_tone_combo.addItems([
                tr("settings_text_tone_default"),
                tr("settings_text_tone_soft"),
                tr("settings_text_tone_strong"),
            ])
            self._text_tone_combo.setCurrentIndex(min(cur, 2))
            self._text_tone_combo.blockSignals(False)
        
        # UI Tab - UI Ölçeği
        if hasattr(self, '_scale_grp'):
            self._scale_grp.setTitle(tr("settings_ui_scale"))
        if hasattr(self, '_scale_lbl'):
            self._scale_lbl.setText(tr("settings_ui_scale_label"))
        if hasattr(self, '_scale_info'):
            self._scale_info.setText(tr("settings_scale_info"))
        # UI ölçeği seçeneklerini güncelle
        if hasattr(self, '_scale_combo'):
            self._scale_combo.blockSignals(True)
            current = self._scale_combo.currentIndex()
            self._scale_combo.clear()
            opts = tr("settings_scale_options")
            self._scale_combo.addItems(opts if isinstance(opts, list) else [opts])
            self._scale_combo.setCurrentIndex(current)
            self._scale_combo.blockSignals(False)
        
        # UI Tab - Yoğunluk
        if hasattr(self, '_density_grp'):
            self._density_grp.setTitle(tr("settings_density"))
        if hasattr(self, '_density_lbl'):
            self._density_lbl.setText(tr("settings_ui_density"))
        if hasattr(self, '_animations_check'):
            self._animations_check.setText(tr("settings_animations"))
        if hasattr(self, "_motion_profile_lbl"):
            self._motion_profile_lbl.setText(tr("settings_motion_profile"))
        if hasattr(self, "_motion_profile_hint"):
            self._motion_profile_hint.setText(tr("settings_motion_profile_hint"))

        if hasattr(self, "_toast_grp"):
            self._toast_grp.setTitle(tr("settings_toast_group"))
        if hasattr(self, "_toast_enable_check"):
            self._toast_enable_check.setText(tr("settings_toast_enable"))
        if hasattr(self, "_toast_duration_lbl"):
            self._toast_duration_lbl.setText(tr("settings_toast_duration"))
        if hasattr(self, "_toast_duration_sec_spin"):
            suf = f" {tr('settings_seconds_suffix')}"
            if self._toast_duration_sec_spin.suffix() != suf:
                self._toast_duration_sec_spin.setSuffix(suf)
        if hasattr(self, "_toast_hint"):
            self._toast_hint.setText(tr("settings_toast_hint"))

        if hasattr(self, "_table_cap_grp"):
            self._table_cap_grp.setTitle(tr("settings_table_row_cap_group"))
        if hasattr(self, "_table_row_cap_lbl"):
            self._table_row_cap_lbl.setText(tr("settings_table_row_cap_label"))
        if hasattr(self, "_table_row_cap_hint"):
            self._table_row_cap_hint.setText(tr("settings_table_row_cap_hint"))

        # Yoğunluk seçeneklerini güncelle
        if hasattr(self, '_density_combo'):
            self._density_combo.blockSignals(True)
            current = self._density_combo.currentIndex()
            self._density_combo.clear()
            opts = tr("settings_density_options")
            self._density_combo.addItems(opts if isinstance(opts, list) else [opts])
            self._density_combo.setCurrentIndex(current)
            self._density_combo.blockSignals(False)
        if hasattr(self, "_motion_profile_combo"):
            current_data = self._motion_profile_combo.currentData()
            if current_data is None:
                current_data = "normal"
            self._motion_profile_combo.blockSignals(True)
            self._motion_profile_combo.clear()
            labels = tr("settings_motion_profile_options")
            options = labels if isinstance(labels, list) else [labels]
            option_ids = ("fast", "normal", "slow", "reduced")
            for idx, label in enumerate(options[: len(option_ids)]):
                self._motion_profile_combo.addItem(str(label), option_ids[idx])
            if self._motion_profile_combo.count() == 0:
                self._motion_profile_combo.addItem("Normal", "normal")
            select_idx = self._motion_profile_combo.findData(current_data)
            fallback_idx = 1 if self._motion_profile_combo.count() > 1 else 0
            self._motion_profile_combo.setCurrentIndex(select_idx if select_idx >= 0 else fallback_idx)
            self._motion_profile_combo.blockSignals(False)
        
        # UI Tab - Log Ayarları
        if hasattr(self, '_log_ui_grp'):
            self._log_ui_grp.setTitle(tr("settings_log"))
        if hasattr(self, '_log_level_lbl'):
            self._log_level_lbl.setText(tr("settings_log_level"))
        if hasattr(self, '_log_height_lbl'):
            self._log_height_lbl.setText(tr("settings_log_height"))
        # Log seviyesi seçeneklerini güncelle
        if hasattr(self, '_log_combo'):
            current = self._log_combo.currentIndex()
            self._log_combo.clear()
            self._log_combo.addItems([tr("settings_log_simple"), tr("settings_log_detailed"), tr("settings_log_error_only")])
            self._log_combo.setCurrentIndex(current)
        
        self._loading_settings = False
        self._set_dirty_state(self._dirty_settings)
        self._sync_settings_icons()

    def _current_language_code(self) -> str:
        """Language combo seçili dil kodunu döndür."""
        idx = self._lang_combo.currentIndex()
        lang = self._lang_combo.itemData(idx)
        if not lang:
            lang = get_language()
        return str(lang)

    def _set_language_combo_by_code(self, lang_code: str) -> None:
        """Language combo seçiminde dil kodunu uygula."""
        idx = self._lang_combo.findData(lang_code)
        if idx < 0:
            idx = self._lang_combo.findData("tr")
        if idx < 0:
            idx = 0
        self._lang_combo.setCurrentIndex(idx)

    def _rebuild_language_combo(self, keep_current: bool = True) -> None:
        """Language combo'yu translations tablosundan yeniden doldur."""
        current_code = self._current_language_code() if keep_current else get_language()
        self._lang_combo.blockSignals(True)
        self._lang_combo.clear()
        for code, label in get_supported_languages():
            self._lang_combo.addItem(label, code)
        self._set_language_combo_by_code(current_code)
        self._lang_combo.blockSignals(False)

    def _wire_settings_change_tracking(self) -> None:
        """Track form edits to enable Save button only when needed."""
        for combo in self.findChildren(QComboBox):
            combo.currentIndexChanged.connect(self._mark_settings_dirty)
        for check in self.findChildren(QCheckBox):
            check.stateChanged.connect(self._mark_settings_dirty)
        for spin in self.findChildren(QSpinBox):
            spin.valueChanged.connect(self._mark_settings_dirty)
        for dspin in self.findChildren(QDoubleSpinBox):
            dspin.valueChanged.connect(self._mark_settings_dirty)
        for slider in self.findChildren(QSlider):
            slider.valueChanged.connect(self._mark_settings_dirty)

    def _mark_settings_dirty(self, *_args) -> None:
        if self._loading_settings:
            return
        self._set_dirty_state(True)

    def _apply_search_filter(self, query: str) -> None:
        """Sekme içindeki QGroupBox ve QLabel widget'larını query ile filtrele."""
        q = query.strip().lower()
        for tab_idx in range(self._tabs.count()):
            tab_widget = self._tabs.widget(tab_idx)
            if tab_widget is None:
                continue
            if not q:
                tab_widget.setVisible(True)
                for child in tab_widget.findChildren(QWidget):
                    child.setVisible(True)
                continue
            # QGroupBox'ları ara
            from PySide6.QtWidgets import QGroupBox
            matched_any = False
            for grp in tab_widget.findChildren(QGroupBox):
                title = grp.title().lower()
                hit = q in title
                if not hit:
                    for lbl in grp.findChildren(QLabel):
                        if q in lbl.text().lower():
                            hit = True
                            break
                grp.setVisible(hit)
                if hit:
                    matched_any = True
            self._tabs.setTabVisible(tab_idx, matched_any or not q)

    def _set_dirty_state(self, is_dirty: bool) -> None:
        self._dirty_settings = is_dirty
        if hasattr(self, "_restart_badge"):
            self._restart_badge.setVisible(is_dirty)
        if hasattr(self, "_save_btn"):
            self._save_btn.setEnabled(is_dirty)
            text = tr("settings_save")
            if is_dirty:
                text = f"{text} *"
            self._save_btn.setText(text)
