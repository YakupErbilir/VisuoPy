"""
Manisa Advanced Image Process Tool - Modular Edition
Ana Uygulama Dosyası

Modüler Yapı:
- utils/: Yardımcı modüller (translations, config_manager, ui_components)
- panels/: UI panelleri (home, hash, analyzer, renamer, resizer, editor, settings)
- workers/: Arka plan işçileri
- nav_rail.py: Sol navigasyon menüsü
"""
import sys
import os
import subprocess
import logging
from pathlib import Path

# Module paths
sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtCore import Qt, QSettings, QThread, QUrl, QEvent, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QStackedWidget, QMessageBox, QSplashScreen, QLabel,
)
from PySide6.QtGui import (
    QPixmap,
    QIcon,
    QFont,
    QFontDatabase,
    QColor,
    QShortcut,
    QKeySequence,
    QDesktopServices,
    QPainter,
    QLinearGradient,
    QRadialGradient,
    QPen,
    QBrush,
)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QGraphicsOpacityEffect

# Utils
from utils.translations import tr, set_language, register_language_change_callback
from application.services.config_paths_service import (
    check_onnx_model,
    ensure_user_files,
    get_current_log_path,
    get_logs_dir,
    get_models_dir,
)
from application.services.graceful_degradation import format_graceful_master_log_line
from domain.use_cases.vision_semantic.device_util import log_compute_runtime_bootstrap
from application.services.preset_service import get_presets
from application.services.settings_service import get_settings, save_window_state
from application.services.recent_paths_service import get_recent_folders, remember_workflow_folders
from application.services.profile_service import (
    get_active_user,
    record_profile_step_usage,
    record_profile_workflow_run,
)
from utils.ui_components import (
    PALETTE,
    apply_appearance_from_settings,
    BatchSingleMode,
    build_glass_log_qss,
    build_glass_panel_qss,
    ModeToggle,
    register_theme_refresh_callback,
    LogPanel,
    StyledButton,
)
from utils.toast_overlay import ToastOverlay, panel_label_for_toast
from utils.motion_profile import normalize_motion_profile
from utils.scenario_execution_dialog import ScenarioExecutionDialog

# Nav
from nav_rail import NavRail

# Panels
from panels.home_panel import HomePanel
from workers.workers import (
    ResizeWorker,
    RenameWorker,
    AnalysisWorker,
)
from workers.scenario_runner import FlexibleScenarioThread
from infrastructure.events import event_bus, AppEvent
from panels.resizer_panel import ResizerPanel
from panels.editor_panel import EditorPanel
from panels.profile_panel import ProfilePanel
from panels.settings_panel import SettingsPanel
from panels.hash_panel import HashPanel
from panels.renamer_panel import RenamerPanel
from panels.analyzer_panel import AnalyzerPanel
from panels.calculator_panel import CalculatorPanel
from panels.ai_driven_classification_panel import AiDrivenClassificationPanel
from panels.image_quality_enhancer_panel import ImageQualityEnhancerPanel
from panels.morph_panel import MorphPanel
from panels.about_panel import AboutPanel


# ═════════════════════════════════════════════════════════════════════════════
# SPLASH SCREEN
# ═════════════════════════════════════════════════════════════════════════════

def _build_splash_pixmap(width: int, height: int) -> QPixmap:
    """Glass Morphism arka plan — zengin degrade + derinlik hissi."""
    pm = QPixmap(width, height)
    painter = QPainter(pm)

    # Ana degrade (mavi-mor tonları — glass morphism için zengin zemin)
    grad = QLinearGradient(0.0, 0.0, float(width), float(height))
    grad.setColorAt(0.0, QColor("#0f172a"))
    grad.setColorAt(0.5, QColor("#1e1b4b"))
    grad.setColorAt(1.0, QColor("#0f172a"))
    painter.fillRect(0, 0, width, height, grad)

    # Dairesel ışık lekeleri (bokeh efekti) — cam efekti için
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for cx, cy, r, alpha in [(width * 0.2, height * 0.3, 120, 18),
                              (width * 0.8, height * 0.7, 100, 14),
                              (width * 0.5, height * 0.1, 80, 10)]:
        radial = QRadialGradient(cx, cy, r)
        radial.setColorAt(0.0, QColor(56, 189, 248, alpha))
        radial.setColorAt(1.0, QColor(56, 189, 248, 0))
        painter.setBrush(radial)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))

    painter.end()
    return pm


class SplashScreen(QSplashScreen):
    _W, _H = 520, 420

    def __init__(self):
        pixmap = _build_splash_pixmap(self._W, self._H)
        super().__init__(pixmap)
        self._pct  = 0
        self._msg  = tr('splash_loading')
        self._logo_pixmap = self._load_logo()
        self._redraw()

    @staticmethod
    def _load_logo() -> QPixmap:
        src_root = Path(__file__).resolve().parent
        candidates = [
            src_root / "assets" / "MAİPT.png",
            src_root / "MAİPT.png",
            Path("assets") / "MAİPT.png",
            Path("MAİPT.png"),
        ]
        for candidate in candidates:
            pm = QPixmap(str(candidate))
            if not pm.isNull():
                return pm.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return QPixmap()

    def update_progress(self, pct: int, msg: str = "") -> None:
        """pct: 0-100; msg: üst satırda gösterilecek kısa metin."""
        self._pct = max(0, min(100, pct))
        if msg:
            self._msg = msg
        self._redraw()
        QApplication.processEvents()

    def _redraw(self) -> None:
        from PySide6.QtGui import QFont as _QFont, QTextOption
        from PySide6.QtCore import QRectF

        pixmap = _build_splash_pixmap(self._W, self._H)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # --- Renkler ---
        fg       = QColor("#E2E8F0")
        dim      = QColor("#94A3B8")
        accent   = QColor("#38BDF8")
        accent2  = QColor("#818CF8")
        glass_bg = QColor(255, 255, 255, 30)
        glass_border = QColor(255, 255, 255, 70)
        shine_top = QColor(255, 255, 255, 90)

        # --- Glass Morphism Panel ---
        margin = 40
        glass_x, glass_y = margin, 30
        glass_w = self._W - margin * 2
        glass_h = self._H - 80
        radius = 20

        # Panel gölgesi
        shadow_color = QColor(0, 0, 0, 60)
        painter.setBrush(shadow_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(glass_x + 4, glass_y + 6, glass_w, glass_h, radius, radius)

        # Ana cam panel
        painter.setBrush(glass_bg)
        painter.setPen(QPen(glass_border, 1))
        painter.drawRoundedRect(glass_x, glass_y, glass_w, glass_h, radius, radius)

        # Üst parlama (shine)
        shine_grad = QLinearGradient(0.0, float(glass_y), 0.0, float(glass_y + 70))
        shine_grad.setColorAt(0.0, shine_top)
        shine_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(shine_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(glass_x + 2, glass_y + 2, glass_w - 4, 60, radius - 2, radius - 2)

        # --- Logo ---
        content_top = glass_y + 20
        if self._logo_pixmap and not self._logo_pixmap.isNull():
            logo_x = glass_x + (glass_w - self._logo_pixmap.width()) // 2
            painter.drawPixmap(logo_x, content_top, self._logo_pixmap)
            title_top = content_top + self._logo_pixmap.height() + 16
        else:
            title_top = content_top + 10

        # --- Başlık (Gradient Text + Shadow) ---
        title_text = tr('splash_app_title')
        title_rect = QRectF(glass_x + 16, title_top, glass_w - 32, 70)

        # Otomatik font boyutu — uzun metin için küçült
        title_font = _QFont()
        title_font.setPointSize(16)
        title_font.setWeight(_QFont.Weight.Bold)
        painter.setFont(title_font)
        fm = painter.fontMetrics()
        while fm.horizontalAdvance(title_text) > title_rect.width() and title_font.pointSize() > 10:
            title_font.setPointSize(title_font.pointSize() - 1)
            painter.setFont(title_font)
            fm = painter.fontMetrics()

        # Metin gölgesi
        painter.setPen(QColor(0, 0, 0, 120))
        text_opt = QTextOption()
        text_opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        text_opt.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        painter.drawText(title_rect.adjusted(1, 1, 1, 1), title_text, text_opt)

        # Gradient başlık
        title_grad = QLinearGradient(title_rect.left(), title_rect.top(),
                                     title_rect.right(), title_rect.bottom())
        title_grad.setColorAt(0.0, QColor("#E2E8F0"))
        title_grad.setColorAt(0.5, QColor("#38BDF8"))
        title_grad.setColorAt(1.0, QColor("#818CF8"))
        title_brush = QBrush(title_grad)
        painter.setPen(QPen(title_brush, 1))
        # QPainter drawText with gradient pen trick: we need to draw each character or use clipping
        # Simpler approach: draw text with white color then overlay with semi-transparent accent
        painter.setPen(fg)
        painter.drawText(title_rect, title_text, text_opt)
        # Overlay accent for glass feel
        painter.setPen(QColor(56, 189, 248, 60))
        painter.drawText(title_rect.adjusted(0, 1, 0, 1), title_text, text_opt)

        # --- Mesaj ---
        msg_y = int(title_rect.bottom()) + 10
        msg_font = _QFont()
        msg_font.setPointSize(10)
        painter.setFont(msg_font)
        painter.setPen(dim)
        painter.drawText(glass_x, msg_y, glass_w, 24,
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         self._msg)

        # --- Progress Bar (Glass) ---
        bar_w = glass_w - 48
        bar_h = 8
        bar_x = glass_x + 24
        bar_y = glass_y + glass_h - 36

        # Arka plan
        painter.setBrush(QColor(255, 255, 255, 20))
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, bar_h // 2, bar_h // 2)

        # Dolgu (gradient)
        fill_w = int(bar_w * self._pct / 100)
        if fill_w > 0:
            fill_grad = QLinearGradient(float(bar_x), 0.0, float(bar_x + fill_w), 0.0)
            fill_grad.setColorAt(0.0, accent)
            fill_grad.setColorAt(1.0, accent2)
            painter.setBrush(fill_grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bar_x, bar_y, fill_w, bar_h, bar_h // 2, bar_h // 2)
            # Parlak uç nokta (glow dot)
            glow_x = bar_x + fill_w - 3
            glow_grad = QRadialGradient(glow_x, bar_y + bar_h // 2, 8)
            glow_grad.setColorAt(0.0, QColor(255, 255, 255, 180))
            glow_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(glow_grad)
            painter.drawEllipse(glow_x - 8, bar_y + bar_h // 2 - 8, 16, 16)

        # --- Yüzde ---
        pct_font = _QFont()
        pct_font.setPointSize(9)
        painter.setFont(pct_font)
        painter.setPen(dim)
        painter.drawText(glass_x, bar_y + bar_h + 6, glass_w, 20,
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         f"{self._pct}%")

        painter.end()
        self.setPixmap(pixmap)


# ═════════════════════════════════════════════════════════════════════════════
# MAIN WINDOW
# ═════════════════════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # Window setup
        self.setWindowTitle("Manisa Advanced Image Process Tool")
        self.setMinimumSize(1200, 800)
        self.resize(1400, 900)
        
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Nav rail
        self._nav = NavRail(
            animations_enabled_getter=lambda: bool(get_settings().get("animations", True)),
            motion_profile_getter=lambda: normalize_motion_profile(get_settings().get("motion_profile", "normal")),
        )
        self._nav.page_changed.connect(self._on_page_changed)
        # Tema değişikliğinde NavRail stilini güncelle
        register_theme_refresh_callback(self._nav.refresh_theme)
        # Dil değişikliğinde NavRail etiketlerini güncelle
        register_language_change_callback(self._nav._refresh_labels)
        register_language_change_callback(self._refresh_main_status_labels)
        # Tema/font: status bar ve merkezi log stilleri PALETTE ile senkron
        register_theme_refresh_callback(self._refresh_chrome_styles)
        layout.addWidget(self._nav)
        
        # Content area with header
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        
        # Header with mode toggle (sağ üstte)
        header = QWidget()
        header.setFixedHeight(60)
        header_lay = QHBoxLayout(header)
        header_lay.setContentsMargins(16, 8, 16, 8)
        
        header_lay.addStretch()  # sola boşluk
        
        # Mode Toggle (Batch/Single)
        self._mode_toggle = ModeToggle()
        self._mode_toggle.mode_changed.connect(self._on_mode_changed)
        # Tema değişikliğinde ModeToggle stilini güncelle
        register_theme_refresh_callback(self._mode_toggle.refresh_theme)
        header_lay.addWidget(self._mode_toggle)
        
        content_layout.addWidget(header)
        
        # Content stack
        self._stack = QStackedWidget()
        content_layout.addWidget(self._stack, 1)
        
        # [AI_AGENT_NOTE]: Status Bar + Merkezi Log Paneli - Birlesik container
        self._status_log_container = QWidget()
        status_log_layout = QVBoxLayout(self._status_log_container)
        status_log_layout.setContentsMargins(0, 0, 0, 0)
        status_log_layout.setSpacing(0)
        
        # Status Bar (mevcut)
        self._status_bar = QWidget()
        self._status_bar.setFixedHeight(32)
        self._status_bar.setStyleSheet(
            build_glass_panel_qss(radius=0, padding=0)
            + f"border-top: 1px solid {PALETTE['glass_border_soft']};"
        )
        status_lay = QHBoxLayout(self._status_bar)
        status_lay.setContentsMargins(12, 4, 12, 4)
        status_lay.setSpacing(8)
        
        self._status_page = QLabel(f"{tr('status_page')} {tr('menu_home')}")
        self._status_profile = QLabel(f"{tr('profile_label')}: {tr('profile_default')}")
        self._status_mode = QLabel(tr('mode_batch'))
        self._status_palette_tip = QLabel("Ctrl+K")
        
        # Log butonlari (Status bar'in sagina)
        self._btn_toggle_log = StyledButton(tr("log_toggle_show"), "ghost")
        self._btn_toggle_log.setFixedHeight(24)
        self._btn_toggle_log.clicked.connect(self._toggle_master_log)
        
        self._btn_open_log_folder = StyledButton(tr("log_open_folder"), "ghost")
        self._btn_open_log_folder.setFixedHeight(24)
        self._btn_open_log_folder.clicked.connect(self._open_log_folder)
        
        # Bildirim merkezi (C5)
        from utils.notification_center import NotificationCenter
        self._notif_center = NotificationCenter(self)

        status_lay.addWidget(self._status_page)
        status_lay.addWidget(self._status_mode)
        status_lay.addWidget(self._status_profile)
        status_lay.addStretch()
        status_lay.addWidget(self._status_palette_tip)
        status_lay.addWidget(self._notif_center.button())
        status_lay.addWidget(self._btn_toggle_log)
        status_lay.addWidget(self._btn_open_log_folder)
        
        status_log_layout.addWidget(self._status_bar)
        
        # Master Log Panel (gizli baslangicta) - Status barin hemen altinda
        self._master_log = LogPanel()
        self._master_log.setVisible(False)
        self._master_log.setFixedHeight(150)
        self._master_log.setStyleSheet(build_glass_log_qss() + "QTextEdit { border-top: none; }")
        status_log_layout.addWidget(self._master_log)
        
        content_layout.addWidget(self._status_log_container)
        
        layout.addWidget(content_widget, 1)

        self._content_widget = content_widget
        self._toast_overlay = ToastOverlay(content_widget)
        self._toast_overlay.setGeometry(0, 0, content_widget.width(), content_widget.height())
        content_widget.installEventFilter(self)
        
        # Create panels (event_bus abonelikleri önce: panel __init__ içi notify_graceful yakalanır)
        self._panels = {}
        self._shortcut_registry: dict[str, QShortcut] = {}
        self._register_app_events()
        self._create_panels()
        
        # Load settings (paneller oluşturulduktan sonra) — tema + font + global QSS
        self._load_settings()

        self._init_navigation_shortcuts()

        # İlk çalıştırma sihirbazı — event loop hazır olunca göster (C8)
        QTimer.singleShot(200, self._maybe_show_wizard)

    def _maybe_show_wizard(self) -> None:
        """İlk çalıştırma sihirbazını gerekirse göster (C8)."""
        from utils.first_run_wizard import maybe_show_first_run_wizard
        maybe_show_first_run_wizard(parent=self)

    def _init_navigation_shortcuts(self) -> None:
        """Klavye kısayollarını ayardan yükleyip bağla."""
        self._rebind_shortcuts_from_settings()

    def _shortcut_defaults(self) -> dict[str, str]:
        out = {
            "command_palette": "Ctrl+K",
            "nav_next": "Ctrl+Tab",
            "nav_prev": "Ctrl+Shift+Tab",
        }
        for i in range(1, 10):
            out[f"nav_{i}"] = f"Ctrl+{i}"
        return out

    def _clear_shortcuts(self) -> None:
        if not hasattr(self, "_shortcut_registry"):
            self._shortcut_registry = {}
            return
        for sc in self._shortcut_registry.values():
            try:
                sc.activated.disconnect()
            except Exception as e:
                _log.warning("Shortcut disconnect failed: %s", e)
            sc.deleteLater()
        self._shortcut_registry = {}

    def _build_shortcut(self, action_id: str, seq: str, callback) -> None:
        if not seq:
            return
        sc = QShortcut(QKeySequence(seq), self)
        sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc.activated.connect(callback)
        self._shortcut_registry[action_id] = sc

    def _validate_keybinding_map(self, kb_map: dict[str, str]) -> tuple[bool, str]:
        seen: dict[str, str] = {}
        for action_id, seq in kb_map.items():
            s = str(seq or "").strip()
            if not s:
                continue
            k = s.lower()
            if k in seen and seen[k] != action_id:
                return False, f"Çakışma: {action_id} ve {seen[k]} aynı kısayolu kullanıyor ({s})"
            seen[k] = action_id
        return True, ""

    def _rebind_shortcuts_from_settings(self) -> None:
        from utils.keybinding_registry import KeybindingRegistry
        from utils.translations import tr as _tr
        reg = KeybindingRegistry.instance()

        raw = get_settings().get("keybindings", {})
        defaults = self._shortcut_defaults()
        merged = dict(defaults)
        if isinstance(raw, dict):
            for k, v in raw.items():
                if isinstance(k, str) and isinstance(v, str):
                    merged[k] = v
        ok, err = self._validate_keybinding_map(merged)
        if not ok:
            self._master_log.append_log(f"[settings] Kısayol haritası geçersiz: {err}", "warn")
            merged = defaults

        # Register all shortcuts in KeybindingRegistry (idempotent)
        _labels = {
            "command_palette": _tr("kb_label_command_palette"),
            "nav_next":        _tr("kb_label_nav_next"),
            "nav_prev":        _tr("kb_label_nav_prev"),
        }
        for i in range(1, 10):
            _labels[f"nav_{i}"] = _tr("kb_label_nav_panel").replace("{n}", str(i))

        for aid, default_seq in defaults.items():
            reg.register(aid, default_seq, label=_labels.get(aid, aid))
            reg.force_assign(aid, merged.get(aid, default_seq))

        self._clear_shortcuts()
        self._build_shortcut("command_palette", merged.get("command_palette", "Ctrl+K"), self._show_command_palette)
        self._build_shortcut("nav_next", merged.get("nav_next", "Ctrl+Tab"), lambda: self._cycle_page(1))
        self._build_shortcut("nav_prev", merged.get("nav_prev", "Ctrl+Shift+Tab"), lambda: self._cycle_page(-1))
        for i in range(1, 10):
            aid = f"nav_{i}"
            self._build_shortcut(aid, merged.get(aid, f"Ctrl+{i}"), lambda idx=i - 1: self._navigate_to_page_shortcut(idx))

    def _navigate_to_page_shortcut(self, idx: int) -> None:
        if 0 <= idx < self._stack.count():
            self._on_page_changed(idx)

    def _cycle_page(self, delta: int) -> None:
        count = self._stack.count()
        if count <= 0:
            return
        curr = self._stack.currentIndex()
        self._on_page_changed((curr + delta) % count)

    def _create_panels(self):
        """Tüm panelleri oluşturur ve stack'e ekler.

        A3 — Lazy factory:
          - HomePanel eager (startup görseli, senaryo sinyalleri).
          - Diğer 12 panel QTimer.singleShot(0) ile event-loop ilk idle
            döngüsünde yüklenir; başlangıç zamanını kısaltır.
          - Her lazy slot QStackedWidget'a bir QWidget placeholder ekler;
            panel yüklenince placeholder yerini alır.
        """
        # [AI_AGENT_NOTE]: Panel olusturma ve log sinyallerini baglama

        # ── Eager: Home (her zaman anında) ───────────────────────────────────
        self._home = HomePanel()
        self._home.mode_changed.connect(self._on_mode_changed)
        self._home.scenario_block.run_scenario.connect(self._on_run_scenario)
        self._stack.addWidget(self._home)
        self._panels["home"] = self._home
        self._home._log.message_sent.connect(
            lambda msg, lvl: self._handle_global_log("Home", msg, lvl)
        ) if hasattr(self._home, "_log") else None

        # ── Lazy definitions: (attr_name, panel_key, factory, log_name) ───────
        _lazy_defs = [
            ("_hash",                   "hash",                   lambda: HashPanel(),                    "Hash"),
            ("_analyzer",               "analyzer",               lambda: AnalyzerPanel(),                 "Analyzer"),
            ("_calculator",             "calculator",             lambda: CalculatorPanel(),               "Calculator"),
            ("_ai_classification",      "ai_classification",      lambda: AiDrivenClassificationPanel(),   "AI Classification"),
            ("_image_quality_enhancer", "image_quality_enhancer", lambda: ImageQualityEnhancerPanel(),      "Image Quality Enhancer"),
            ("_renamer",                "renamer",                lambda: RenamerPanel(),                  "Renamer"),
            ("_resizer",                "resizer",                lambda: ResizerPanel(),                  "Resizer"),
            ("_editor",                 "editor",                 lambda: EditorPanel(),                   "Editor"),
            ("_morph",                  "morph",                  lambda: MorphPanel(),                    "Morph"),
            ("_profile",                "profile",                lambda: ProfilePanel(),                  "Profile"),
            ("_settings",               "settings",               lambda: SettingsPanel(),                 "Settings"),
            ("_about",                  "about",                  lambda: AboutPanel(),                    "About"),
        ]

        # Placeholder widget'lar — lazy yüklenene kadar stack slotunu tutar.
        self._lazy_placeholders: dict[str, QWidget] = {}
        for attr, key, _factory, _log_name in _lazy_defs:
            ph = QWidget()
            self._stack.addWidget(ph)
            self._lazy_placeholders[key] = ph

        # Senaryo «Mevcut arayüz» adımı köprüsü — lazy tamamlandıktan sonra da çalışır.
        self._home._panels_ref = self._panels
        self._home.scenario_block._panels_ref = self._panels

        # Lazy yükleme — event-loop ilk idle döngüsünde çalışır.
        # Her panel try/except ile sarmalanır: bir panel hata verirse
        # diğer panellerin yüklenmesi engellenmez.
        def _load_lazy():
            for attr, key, factory, log_name in _lazy_defs:
                try:
                    panel = factory()
                except Exception as e:
                    import traceback
                    self._master_log.append_log(
                        f"[lazy] Panel yüklenemedi ({log_name}): {e}\n{traceback.format_exc()}",
                        "error"
                    )
                    continue

                setattr(self, attr, panel)
                self._panels[key] = panel

                # Placeholder'ı gerçek panel ile değiştir.
                ph = self._lazy_placeholders.pop(key, None)
                if ph is not None:
                    idx = self._stack.indexOf(ph)
                    if idx >= 0:
                        self._stack.removeWidget(ph)
                        self._stack.insertWidget(idx, panel)
                        ph.deleteLater()
                    else:
                        self._stack.addWidget(panel)
                else:
                    self._stack.addWidget(panel)

                # Log sinyali bağlantısı.
                if hasattr(panel, "_log"):
                    panel._log.message_sent.connect(
                        lambda msg, lvl, s=log_name: self._handle_global_log(s, msg, lvl)
                    )

                # Settings panelinin özel sinyali.
                if key == "settings" and hasattr(panel, "restart_requested"):
                    panel.restart_requested.connect(self._restart_app)

            # panels_ref lazy tamamlandıktan sonra güncellenir.
            self._home._panels_ref = self._panels
            self._home.scenario_block._panels_ref = self._panels
            self._lazy_placeholders.clear()

        QTimer.singleShot(0, _load_lazy)

    # [AI_AGENT_NOTE]: Merkezi Log Metotlari
    def _register_app_events(self):
        event_bus.subscribe("worker.started", self._on_app_event)
        event_bus.subscribe("worker.finished", self._on_app_event)
        event_bus.subscribe("worker.cancelled", self._on_app_event)
        event_bus.subscribe("graceful_degradation.applied", self._on_app_event)
        event_bus.subscribe("scenario.step.started", self._on_app_event)
        event_bus.subscribe("scenario.step.finished", self._on_app_event)
        event_bus.subscribe("scenario.workflow.finished", self._on_app_event)
        event_bus.subscribe("scenario.cancelled", self._on_app_event)
        event_bus.subscribe("toast.show", self._on_app_event)
        event_bus.subscribe("settings.updated", self._on_app_event)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "_content_widget", None) and event.type() == QEvent.Type.Resize:
            if hasattr(self, "_toast_overlay"):
                self._toast_overlay.setGeometry(0, 0, self._content_widget.width(), self._content_widget.height())
                self._toast_overlay.raise_()
        return super().eventFilter(obj, event)

    def _push_notification(self, message: str, level: str = "info") -> None:
        """Bildirim merkezine mesaj gönder (C5)."""
        if hasattr(self, "_notif_center"):
            self._notif_center.push(message, level=level)

    def _show_toast(
        self,
        message: str,
        level: str = "info",
        duration_ms: int | None = None,
    ) -> None:
        if not get_settings().get("toast_enabled", True):
            return
        if not hasattr(self, "_toast_overlay"):
            return
        if duration_ms is None:
            duration_ms = int(get_settings().get("toast_duration_ms", 3800))
        duration_ms = max(800, min(12000, int(duration_ms)))
        settings = get_settings()
        self._toast_overlay.show_message(
            message,
            level,
            duration_ms,
            motion_profile=normalize_motion_profile(settings.get("motion_profile", "normal")),
            animations_enabled=bool(settings.get("animations", True)),
        )

    def _on_app_event(self, event: AppEvent):
        topic = event.topic
        panel = event.payload.get("panel", "unknown")
        if topic == "worker.started":
            self._status_mode.setText(tr('processing'))
            self._master_log.append_log(f"[{panel}] islem basladi", "info")
        elif topic == "worker.finished":
            mode_text = (
                tr("mode_single")
                if self._mode_toggle.current_mode() == BatchSingleMode.SINGLE
                else tr("mode_batch")
            )
            self._status_mode.setText(mode_text)
            self._master_log.append_log(f"[{panel}] islem tamamlandi", "ok")
            # Scenario dışı tekil işlemler için de profil kullanım istatistiklerini güncel tut.
            if not bool(event.payload.get("preview", False)) and panel != "unknown":
                processed = int(event.payload.get("processed", 0) or 0)
                total = int(event.payload.get("total", processed) or processed)
                ok = not bool(event.payload.get("error"))
                bytes_in = int(event.payload.get("bytes_input", 0) or 0)
                record_profile_step_usage(
                    get_active_user(),
                    {
                        "tool": str(panel),
                        "processed": max(0, processed),
                        "total": max(0, total),
                        "errors": 0 if ok else max(1, max(0, total - processed)),
                        "success": ok,
                        "bytes_input": max(0, bytes_in),
                    },
                )
                record_profile_workflow_run(get_active_user(), ok, 1)
                event_bus.publish("profile.usage.updated", {"source": "worker.finished", "panel": panel})
            if not event.payload.get("preview") and panel != "unknown":
                msg = tr("toast_worker_done").format(panel=panel_label_for_toast(panel))
                self._show_toast(msg, "ok")
                self._push_notification(msg, level="ok")
        elif topic == "worker.cancelled":
            self._master_log.append_log(f"[{panel}] islem iptal edildi", "warn")
            if panel != "unknown":
                msg = tr("toast_worker_cancelled").format(panel=panel_label_for_toast(panel))
                self._show_toast(msg, "warn")
                self._push_notification(msg, level="warn")
        elif topic == "graceful_degradation.applied":
            self._master_log.append_log(
                format_graceful_master_log_line(panel, dict(event.payload)),
                "warn",
            )
        elif topic == "scenario.step.started":
            idx = int(event.payload.get("step_index", 0))
            st_tool = event.payload.get("tool", "?")
            self._master_log.append_log(
                f"[scenario] Adım {idx + 1} başladı: {st_tool}", "info"
            )
        elif topic == "scenario.step.finished":
            idx = int(event.payload.get("step_index", 0))
            st_tool = event.payload.get("tool", "?")
            ok = bool(event.payload.get("success", False))
            err = event.payload.get("error")
            proc = int(event.payload.get("processed", 0) or 0)
            tot = int(event.payload.get("total", 0) or 0)
            if ok:
                self._master_log.append_log(
                    f"[scenario] Adım {idx + 1} ({st_tool}) tamam: {proc}/{tot}", "ok"
                )
            else:
                self._master_log.append_log(
                    f"[scenario] Adım {idx + 1} ({st_tool}) hata: {err}", "err"
                )
            bytes_in = int(event.payload.get("bytes_input", 0) or 0)
            record_profile_step_usage(
                get_active_user(),
                {
                    "tool": st_tool,
                    "processed": proc,
                    "total": tot,
                    "errors": 0 if ok else max(1, tot - proc),
                    "success": ok,
                    "bytes_input": max(0, bytes_in),
                },
            )
            event_bus.publish("profile.usage.updated", {"source": "scenario.step.finished", "tool": st_tool})
        elif topic == "scenario.workflow.finished":
            wf_ok = bool(event.payload.get("workflow_success", False))
            cancelled = bool(event.payload.get("cancelled", False))
            sc = int(event.payload.get("step_count", 0))
            ok_c = int(event.payload.get("ok_count", 0))
            if cancelled:
                self._master_log.append_log(
                    f"[scenario] İş akışı sonlandı (iptal): {ok_c}/{sc} adım", "warn"
                )
            else:
                self._master_log.append_log(
                    f"[scenario] İş akışı bitti: {ok_c}/{sc} başarılı", "ok" if wf_ok else "warn"
                )
            if cancelled:
                self._show_toast(tr("toast_scenario_stopped"), "warn")
            else:
                self._show_toast(
                    tr("toast_scenario_complete").format(ok=ok_c, total=sc),
                    "ok" if wf_ok else "warn",
                )
            record_profile_workflow_run(get_active_user(), wf_ok and not cancelled, sc)
            event_bus.publish("profile.usage.updated", {"source": "scenario.workflow.finished"})
        elif topic == "scenario.cancelled":
            self._master_log.append_log("[scenario] İptal istendi", "warn")
        elif topic == "toast.show":
            p = event.payload or {}
            dr = p.get("duration_ms", None)
            self._show_toast(
                str(p.get("message", "")),
                str(p.get("level", "info")),
                int(dr) if dr is not None else None,
            )
        elif topic == "settings.updated":
            source = event.payload.get("source", "unknown")
            keys = event.payload.get("keys", [])
            values = event.payload.get("values", {})
            settings_now = get_settings()
            if not isinstance(keys, list):
                keys = []
            if not isinstance(values, dict):
                values = {}
            if "animations" in keys:
                self._animations_enabled = bool(values.get("animations", settings_now.get("animations", True)))
            if "keybindings" in keys:
                self._rebind_shortcuts_from_settings()
            if source == "settings_panel" and str(settings_now.get("log_level", "info")).lower() == "debug":
                shown = [str(k) for k in keys[:3]]
                if len(keys) > 3:
                    shown.append("...")
                key_list = ", ".join(shown) if shown else "-"
                self._master_log.append_log(
                    f"[settings:{source}] Canli ayar guncellendi: {key_list}",
                    "info",
                )

    def _toggle_master_log(self):
        """Merkezi log panelini goster/gizle"""
        is_visible = self._master_log.isVisible()
        self._master_log.setVisible(not is_visible)
        self._btn_toggle_log.setText(tr("log_toggle_hide") if not is_visible else tr("log_toggle_show"))

    def _open_log_folder(self):
        """Log klasorunu ac"""
        import subprocess
        log_dir = get_logs_dir()
        if os.path.exists(log_dir):
            subprocess.Popen(f'explorer "{log_dir}"')

    def _handle_global_log(self, source: str, msg: str, lvl: str):
        """
        Global log handler - hem UI'a hem dosyaya yazar.
        [AI_AGENT_NOTE]: Panellerden gelen tum log mesajlarini yakalar.
        """
        # UI'a yaz
        self._master_log.append_log(f"[{source}] {msg}", lvl)
        
        # Python logging'e yaz
        level_map = {
            "info": logging.INFO,
            "ok": logging.INFO,
            "warn": logging.WARNING,
            "err": logging.ERROR
        }
        log_level = level_map.get(lvl, logging.INFO)
        logging.getLogger(f"YERB.{source}").log(log_level, msg)

    def _show_command_palette(self) -> None:
        """Panel geçişi ve son klasörler — komut paleti (modal-less singleton)."""
        from utils.command_palette import CommandPaletteDialog

        if not hasattr(self, "_palette_dlg") or self._palette_dlg is None:
            def open_folder(path: str) -> None:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))

            self._palette_dlg = CommandPaletteDialog(
                self,
                on_navigate=self._on_page_changed,
                on_open_folder=open_folder,
                get_recent_folders=get_recent_folders,
            )
        self._palette_dlg.open_palette()

    def _on_page_changed(self, idx: int):
        """Nav rail'den gelen sayfa değişimini işler"""
        self._stack.setCurrentIndex(idx)
        if hasattr(self, "_nav"):
            self._nav._set_active(idx)

        # Status bar'daki sayfa bilgisini güncelle
        pages = [
            tr("menu_home"),
            tr("menu_hash"),
            tr("menu_analyzer"),
            tr("menu_calculator"),
            tr("menu_ai_classification"),
            tr("menu_image_quality_enhancer"),
            tr("menu_renamer"),
            tr("menu_resizer"),
            tr("menu_editor"),
            tr("menu_morph"),
            tr("menu_profile"),
            tr("menu_settings"),
            tr("menu_about"),
        ]
        if 0 <= idx < len(pages):
            self._status_page.setText(f"{tr('status_page')} {pages[idx]}")

    def _on_mode_changed(self, mode: int):
        """Mode değişimini tüm panellere yayar ve toggle'ı senkronize eder"""
        from utils.ui_components import BatchSingleMode

        # ModeToggle'ı senkronize et (eğer farklıysa)
        if self._mode_toggle.current_mode() != mode:
            self._mode_toggle._set_mode(mode)
        
        # Status bar'daki mod bilgisini güncelle
        mode_text = tr("mode_single") if mode == BatchSingleMode.SINGLE else tr("mode_batch")
        self._status_mode.setText(mode_text)

        if hasattr(self, "_home") and hasattr(self._home, "set_mode"):
            self._home.set_mode(mode)
        
        # Tüm panellere yay
        for panel in [getattr(self, "_hash", None), getattr(self, "_analyzer", None), getattr(self, "_ai_classification", None), getattr(self, "_image_quality_enhancer", None), getattr(self, "_renamer", None), getattr(self, "_resizer", None), getattr(self, "_editor", None), getattr(self, "_morph", None)]:
            if hasattr(panel, 'set_mode'):
                panel.set_mode(mode)

    def _on_run_scenario(self, steps: list, in_dir: str, out_dir: str):
        """Senaryo çalıştırma isteğini işler"""
        try:
            remember_workflow_folders(in_dir, out_dir)
        except Exception as e:
            self._master_log.append_log(f"[scenario] folder remember error: {e}", "warn")

        # Panelleri TEKNİK ID'lere göre eşleştir - çeviri bağımsız
        panels = {
            "resizer": getattr(self, "_resizer", None),
            "renamer": getattr(self, "_renamer", None),
            "editor": getattr(self, "_editor", None),
            "analyzer": getattr(self, "_analyzer", None),
            "image_quality_enhancer": getattr(self, "_image_quality_enhancer", None),
        }
        
        full_steps = []
        for idx, step in enumerate(steps):
            tech_id = step.get("tool", "")  # Teknik ID (resizer, renamer, vs.)
            preset_name = step.get("preset", "")
            
            # Preset parametrelerini al - teknik ID ile
            params = {}
            if preset_name and preset_name != tr("scenario_preset_current"):
                try:
                    presets = get_presets(tech_id)
                    params = dict(presets.get(preset_name, {}))
                except Exception as e:
                    self._master_log.append_log(f"[scenario] preset load error ({preset_name}): {e}", "warn")
                    params = {}
            else:
                # Mevcut UI ayarlarını kullan
                panel = panels.get(tech_id)
                if panel and hasattr(panel, 'get_params'):
                    try:
                        params = panel.get_params()
                    except Exception as e:
                        self._master_log.append_log(f"[scenario] panel params error ({tech_id}): {e}", "warn")
                        params = {}
            
            # Input source belirle: ilk adım orijinal, sonrakiler önceki adım
            input_source = "original" if idx == 0 else "previous"
            
            full_steps.append({
                "tool": tech_id, 
                "params": params,
                "input_source": input_source
            })
        
        # Senaryo çalıştırma penceresi oluştur
        dialog = ScenarioExecutionDialog(self, full_steps, in_dir, out_dir)
        dialog.run()

    def _refresh_main_status_labels(self) -> None:
        """Dil değişince durum şeridi sabit metinleri."""
        if hasattr(self, "_status_palette_tip"):
            self._status_palette_tip.setText(tr("status_command_palette_tip"))

    def _refresh_chrome_styles(self):
        """Tema değişince üst şerit ve log paneli satır içi stillerini güncelle."""
        self._status_bar.setStyleSheet(
            build_glass_panel_qss(radius=0, padding=0)
            + f"border-top: 1px solid {PALETTE['glass_border_soft']};"
        )
        self._status_page.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        self._status_profile.setStyleSheet(f"color: {PALETTE['text_dim']}; font-size: 10px;")
        self._status_mode.setStyleSheet(
            f"color: {PALETTE['accent_blue']}; font-size: 10px; font-weight: 700;"
            " padding: 0 6px; background: transparent;"
        )
        if hasattr(self, "_status_palette_tip"):
            self._status_palette_tip.setStyleSheet(
                f"color: {PALETTE['text_dim']}; font-size: 10px;"
                f" border: 1px solid {PALETTE['border']}; border-radius: 4px; padding: 0 4px;"
            )
        self._master_log.setStyleSheet(build_glass_log_qss() + "QTextEdit { border-top: none; }")

    def _load_settings(self):
        """Uygulama ayarlarını yükler ve uygular"""
        settings = get_settings()
        
        # Language
        lang = settings.get("language", "tr")
        set_language(lang)
        
        # Tema + metin tonu + font — tek global QSS (tüm pencereler)
        apply_appearance_from_settings(settings)
        
        # Window state
        if settings.get("window_maximized"):
            self.showMaximized()
        
        # UI Scale
        ui_scale_idx = settings.get("ui_scale_idx", 2)
        scale_values = [0.8, 0.9, 1.0, 1.1, 1.2]
        self._ui_scale = scale_values[ui_scale_idx] if ui_scale_idx < len(scale_values) else 1.0
        
        # Animations
        self._animations_enabled = settings.get("animations", True)
        
        # Startup panel
        startup_panel = settings.get("startup_panel", "home")
        self._set_startup_panel(startup_panel)
        self._rebind_shortcuts_from_settings()

    def _set_startup_panel(self, panel: str):
        """Başlangıç panelini ayarla"""
        panel_map = {
            "home": 0,
            "hash": 1,
            "analyzer": 2,
            "ai_classification": 3,
            "image_quality_enhancer": 4,
            "renamer": 5,
            "resizer": 6,
            "editor": 7,
            "morph": 8,
            "profile": 9,
        }
        idx = panel_map.get(panel, 0)
        # Stack + nav + status bar (_on_page_changed içinde nav senkronu)
        if hasattr(self, '_stack'):
            self._on_page_changed(idx)

    def _restart_app(self):
        """Uygulamayı yeniden başlatır (EXE ve Script uyumlu)"""
        import sys
        import subprocess
        if hasattr(sys, '_MEIPASS'):
            # EXE modunda doğrudan executable'ı çağır
            subprocess.Popen([sys.executable] + sys.argv[1:])
        else:
            # Script modunda python.exe ve dosyayı çağır
            subprocess.Popen([sys.executable, __file__] + sys.argv[1:])
        QApplication.instance().quit()

    def closeEvent(self, event):
        """Uygulama kapatılırken ayarları kaydeder"""
        save_window_state(
            window_maximized=self.isMaximized(),
            window_width=self.width(),
            window_height=self.height(),
        )
        event.accept()


def _application_base_dir() -> Path:
    """PyInstaller onefile: extracted bundle; geliştirme: bu dosyanın klasörü."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def _load_application_icon() -> QIcon:
    """
    Görev çubuğu ve pencere başlığı simgesi.
    Önce ``assets/app.ico`` (tercihen 16–256 px katmanlı), yoksa PNG adayları.
    """
    root = _application_base_dir()
    candidates = [
        root / "assets" / "app.ico",
        root / "assets" / "MAİPT.ico",
        root / "assets" / "MAİPT.png",
        root / "assets" / "app.png",
        root / "MAİPT.png",
    ]
    for path in candidates:
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon()


def _windows_set_app_user_model_id() -> None:
    """Görev çubuğunda python.exe ile karışmayı azaltır; özel simge için önerilir."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ManisaCBU.YERB.Suite.3"
        )
    except Exception as e:
        _log.warning("Windows AppUserModelID set failed: %s", e)


# ═════════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ═════════════════════════════════════════════════════════════════════════════

def main():
    import time
    import traceback
    
    # [AI_AGENT_NOTE]: ConfigManager'i baslat ve oturum log dosyasini al
    session_log_path = get_current_log_path()
    
    # EXE / Kullanıcı veri yönetimi
    presets_path, log_path = ensure_user_files()
    
    # Models klasörünü kontrol et
    models_dir = get_models_dir()
    model_path = check_onnx_model()
    
    if hasattr(sys, '_MEIPASS'):
        print(f"[INFO] EXE modu - Kullanıcı verileri: {os.path.dirname(presets_path)}")
        print(f"[INFO] Models klasörü: {models_dir}")
        print(f"[INFO] Session log: {session_log_path}")
        if model_path:
            print(f"[INFO] ONNX model bulundu: {model_path}")
        else:
            print(f"[WARN] ONNX model bulunamadı!")
    
    # ONNX model yolunu global olarak sakla
    if model_path:
        os.environ['YERB_ONNX_MODEL_PATH'] = model_path
    
    # [AI_AGENT_NOTE]: Python logging entegrasyonu - Oturum bazli log dosyasi
    logging.basicConfig(
        level=logging.DEBUG,  # Test asamasinda tum detaylar
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        handlers=[
            logging.FileHandler(session_log_path, encoding='utf-8', mode='a'),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger('YERB')
    
    # [AI_AGENT_NOTE]: Global hata yakalayıcı (Crash Prevention)
    original_excepthook = sys.excepthook
    def global_exception_handler(exctype, value, tb):
        """Beklenmedik hatalari log dosyasina yaz"""
        error_msg = ''.join(traceback.format_exception(exctype, value, tb))
        logger.critical(f"=== UYGULAMA HATASI (CRASH) ===\n{error_msg}")
        # Orijinal handler'i da çağır
        original_excepthook(exctype, value, tb)
    sys.excepthook = global_exception_handler
    
    logger.info("=== Manisa Advanced Image Process Tool Basladi ===")
    logger.info(f"Python versiyonu: {sys.version}")
    logger.info(f"Platform: {sys.platform}")
    log_compute_runtime_bootstrap(logger)
    
    # QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("Manisa Advanced Image Process Tool")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("")

    _windows_set_app_user_model_id()
    _app_icon = _load_application_icon()
    if not _app_icon.isNull():
        app.setWindowIcon(_app_icon)

    # HF offline-first: inference sırasında ağ çıkışını engelle
    from utils.hf_offline_first import enforce_offline_mode
    enforce_offline_mode()

    # Dil + tema: splash metni ve dolgu rengi ayarlarla uyumlu olsun (MainWindow öncesi)
    _boot = get_settings()
    set_language(str(_boot.get("language", "tr")))
    apply_appearance_from_settings(_boot)

    # Splash screen
    splash = SplashScreen()
    if not _app_icon.isNull():
        splash.setWindowIcon(_app_icon)
    splash.show()
    app.processEvents()
    splash.update_progress(10, tr('splash_loading'))

    # Font loading (optional)
    try:
        font_paths = [
            "assets/fonts/Inter-Regular.ttf",
            "assets/fonts/Inter-Bold.ttf",
        ]
        for fp in font_paths:
            if os.path.exists(fp):
                QFontDatabase.addApplicationFont(fp)
    except Exception as e:
        logger.warning(f"Font yukleme hatasi: {e}")
    splash.update_progress(30, tr('splash_loading_fonts'))

    # Main window
    start_time = time.time()
    splash.update_progress(50, tr('splash_loading_ui'))
    window = MainWindow()
    if not _app_icon.isNull():
        window.setWindowIcon(_app_icon)
    splash.update_progress(100, tr('splash_ready'))
    QApplication.processEvents()

    window.show()
    splash.finish(window)
    
    startup_time = time.time() - start_time
    logger.info(f"Uygulama baslatma suresi: {startup_time:.2f} saniye")
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
