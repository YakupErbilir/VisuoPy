"""
YERB Suite - Image Renamer Panel
Adapted from yerb_suite_main.py
"""
from PySide6.QtCore import (
    QObject,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QProgressBar, QComboBox, QCheckBox, QSpinBox,
    QSlider, QMessageBox, QFileDialog, QScrollArea, QFrame,
    QTableView, QHeaderView, QAbstractItemView,
    QLineEdit, QPushButton
)

import sys
import os
import traceback
import re
from datetime import datetime
from pathlib import Path

from utils.svg_icon import qicon_svg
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
    build_intersect_groupbox_qss,
    register_theme_refresh_callback,
)
from utils.translations import tr, register_language_change_callback
from infrastructure.runtime import WorkerRunner
from infrastructure.events import event_bus
from utils.table_display_limits import get_table_display_row_cap
from utils.table_models import PreviewPairsModel
from utils.table_view_utils import (
    ColumnWidthPersistence,
    apply_table_empty_hint_style,
    apply_table_title_style,
    apply_table_view_style,
    TableHintController,
)

# [AI_AGENT_NOTE]: RenameWorker workers.py'den import ediliyor - duplikasyon kalktı
from domain.use_cases.renamer_report_export import export_renamer_report
from workers.rename_worker import _rename_report_extras
from workers.workers import RenameWorker, FileMode, file_mode_to_json, parse_file_mode

_RENAME_REPORT_SHEET_MAX = 31

# RenameWorker class removed - imported from workers.workers

class ExcelMappingWorker(QObject):
    """Excel Mapping Worker - Excel dosyasından isim haritalaması yapar"""
    log      = Signal(str, str)
    preview  = Signal(list)   # list of (old, new) tuples
    progress = Signal(int, int)  # (current, total) - [AI_AGENT_NOTE] Eklendi
    finished = Signal(int, list, dict)  # (count, undo_log, report_extras)
    error    = Signal(str)

    def __init__(self, folder: str, excel_path: str, 
                 col_old: int = 1, col_new: int = 2,
                 selected_exts: set = None, dry_run: bool = False):
        super().__init__()
        self._folder   = folder
        self._excel    = excel_path
        self._col_old  = col_old  # 1-based column index
        self._col_new  = col_new  # 1-based column index
        self._exts     = selected_exts or {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp'}
        self._dry_run  = dry_run
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self):
        try:
            self._process()
        except Exception:
            self.error.emit(traceback.format_exc())
            self.finished.emit(0, [], _rename_report_extras())

    def _process(self):
        import openpyxl
        
        # Excel dosyasını kontrol et
        if not os.path.isfile(self._excel):
            self.log.emit(tr("renamer_excel_not_found"), "err")
            self.finished.emit(0, [], _rename_report_extras())
            return
        
        folder = Path(self._folder)
        if not folder.is_dir():
            self.log.emit(tr("renamer_invalid_folder"), "err")
            self.finished.emit(0, [], _rename_report_extras())
            return
        
        # Excel dosyasını oku
        try:
            wb = openpyxl.load_workbook(self._excel, read_only=True, data_only=True)
            ws = wb.active
        except Exception as e:
            self.log.emit(tr("renamer_excel_read_error").format(error=e), "err")
            self.finished.emit(0, [], _rename_report_extras())
            return
        
        # Klasördeki dosyaları al
        files = {
            f.name: f for f in sorted(folder.iterdir())
            if f.is_file() and f.suffix.lower() in self._exts
        }

        bytes_input = 0
        for f in files.values():
            try:
                bytes_input += f.stat().st_size
            except OSError:
                pass
        
        # Excel'den haritalamayı oku
        mapping = {}  # {old_name: new_name}
        header_skipped = False
        
        for row in ws.iter_rows(min_row=1, values_only=True):
            # İlk satırı atla (header)
            if not header_skipped:
                header_skipped = True
                continue
            
            if len(row) >= max(self._col_old, self._col_new):
                old_name = row[self._col_old - 1]  # 0-based index
                new_name = row[self._col_new - 1]  # 0-based index
                
                if old_name and new_name:
                    old_name = str(old_name).strip()
                    new_name = str(new_name).strip()
                    
                    # Eğer yeni isimde uzantı yoksa, eski uzantıyı koru
                    if '.' not in new_name:
                        # Eski dosyayı bul ve uzantısını al
                        for fname in files:
                            if fname.startswith(old_name) or fname == old_name:
                                ext = Path(fname).suffix
                                new_name = new_name + ext
                                break
                    
                    mapping[old_name] = new_name
        
        wb.close()
        
        if not mapping:
            self.log.emit(tr("renamer_excel_empty_mapping"), "warn")
            self.finished.emit(0, [], _rename_report_extras())
            return
        
        self.log.emit(tr("renamer_excel_read_count").format(count=len(mapping)), "info")
        
        # Eşleşmeleri uygula
        pairs = []
        extras = _rename_report_extras()
        for old_name, new_name in mapping.items():
            # Dosya adını bul (uzantı dahil)
            matching_file = None
            for fname in files:
                if fname == old_name or fname.startswith(old_name.rsplit('.', 1)[0]):
                    matching_file = files[fname]
                    break
            
            if matching_file and matching_file.exists():
                new_path = matching_file.parent / new_name
                pairs.append((matching_file, new_path))
            else:
                self.log.emit(tr("renamer_file_not_found").format(name=old_name), "warn")
                extras["not_found"].append(
                    {
                        "old_name": str(old_name),
                        "new_name": str(new_name),
                        "detail": tr("renamer_report_not_matched"),
                    }
                )
        
        # Preview emit
        self.preview.emit([(str(a.name), str(b.name)) for a, b in pairs])
        
        if self._dry_run:
            self.log.emit(tr("renamer_preview_ready"), "info")
            self.finished.emit(0, [], _rename_report_extras())
            return

        # Actual rename
        count    = 0
        undo_log = []
        for old_p, new_p in pairs:
            if self._cancelled:
                self.log.emit(tr("renamer_cancelled"), "warn")
                self.finished.emit(count, undo_log, extras)
                return
            if old_p.name == new_p.name:
                continue  # Aynı isimde değiştirmeye gerek yok
            
            if not new_p.exists():
                try:
                    old_p.rename(new_p)
                    undo_log.append({"new": str(new_p), "old": str(old_p)})
                    count += 1
                    self.log.emit(tr("renamer_success_rename").format(old=old_p.name, new=new_p.name), "ok")
                except Exception as e:
                    self.log.emit(tr("renamer_error_rename").format(name=old_p.name, error=e), "err")
                    extras["errors"].append(
                        {
                            "old_name": old_p.name,
                            "new_name": new_p.name,
                            "detail": str(e),
                        }
                    )
            else:
                self.log.emit(tr("renamer_skipped_exists").format(name=new_p.name), "warn")
                extras["skipped"].append(
                    {
                        "old_name": old_p.name,
                        "new_name": new_p.name,
                        "detail": tr("renamer_report_skip_exists"),
                    }
                )

        self.log.emit(tr("renamer_completed").format(count=count), "ok")
        extras["bytes_input"] = bytes_input
        self.finished.emit(count, undo_log, extras)

class RuleBlock(QWidget):
    """Rule Block - from yerb_suite_main.py - Çeviri destekli"""
    # Sınıf seviyesinde çeviri anahtarları
    RULE_KEYS = ["renamer_rule_text", "renamer_rule_number", "renamer_rule_letter", "renamer_rule_regex"]
    
    def __init__(self, remove_fn, parent=None):
        super().__init__(parent)
        self._remove_fn = remove_fn
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.tip_combo = QComboBox()
        # Çeviri anahtarlarını kullan
        self._refresh_combo_items()
        self.tip_combo.currentIndexChanged.connect(self._on_tip_changed)

        self.val_edit = QLineEdit()
        self.val_edit.setPlaceholderText(tr("renamer_placeholder_default"))

        self.del_btn = QPushButton("✕")
        self.del_btn.setObjectName("dangerBtn")
        self.del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.del_btn.setFixedSize(34, 34)
        self.del_btn.clicked.connect(lambda: remove_fn(self))

        lay.addWidget(self.tip_combo)
        lay.addWidget(self.val_edit, 1)
        lay.addWidget(self.del_btn)

    def _refresh_combo_items(self):
        """Combo box item'larını mevcut dilde güncelle - teknik ID'yi data olarak sakla"""
        current_idx = self.tip_combo.currentIndex() if self.tip_combo.count() > 0 else 0
        self.tip_combo.clear()
        # UI metni çevrilmiş, data teknik ID
        self.tip_combo.addItem(tr("renamer_rule_text"), "text")
        self.tip_combo.addItem(tr("renamer_rule_number"), "number")
        self.tip_combo.addItem(tr("renamer_rule_letter"), "letter")
        self.tip_combo.addItem(tr("renamer_rule_regex"), "regex")
        if current_idx < self.tip_combo.count():
            self.tip_combo.setCurrentIndex(current_idx)

    def _on_tip_changed(self):
        # Teknik ID'yi data'dan al - çeviri bağımsız
        tech_id = self.tip_combo.currentData()
        if tech_id == "text":
            self.val_edit.setPlaceholderText(tr("renamer_placeholder_text"))
            self.val_edit.setEnabled(True)
            self.val_edit.clear()
        elif tech_id == "number":
            self.val_edit.setPlaceholderText(tr("renamer_placeholder_number"))
            self.val_edit.setEnabled(True)
            self.val_edit.setText("1")
        elif tech_id == "letter":
            self.val_edit.setPlaceholderText(tr("renamer_placeholder_letter"))
            self.val_edit.setEnabled(True)
            if not self.val_edit.text().strip():
                self.val_edit.setText("A")
        elif tech_id == "regex":
            self.val_edit.setPlaceholderText(tr("renamer_placeholder_regex"))
            self.val_edit.setEnabled(True)
            self.val_edit.clear()

    def refresh_labels(self):
        """Dil değişikliğinde çevirileri güncelle"""
        # Combo box item'larını güncelle
        current_text = self.tip_combo.currentText()
        self._refresh_combo_items()
        # Önceki seçimi geri yükle (çeviri değiştiği için metin farklı olabilir)
        # Index bazlı seçim daha güvenli
        self._on_tip_changed()  # Placeholder'ı güncelle

    def get_rule(self) -> dict:
        # Teknik ID'yi data'dan al - çeviri bağımsız
        return {"tip": self.tip_combo.currentData(), "val": self.val_edit.text()}

    def set_rule(self, rule: dict):
        """Populate this RuleBlock from a saved rule dict."""
        if "tip" in rule:
            # Teknik ID'ye göre index bul
            tech_id = rule["tip"]
            for i in range(self.tip_combo.count()):
                if self.tip_combo.itemData(i) == tech_id:
                    self.tip_combo.setCurrentIndex(i)
                    break
        if "val" in rule:
            self.val_edit.setText(rule["val"])

class RenamerPanel(QWidget):
    """Renamer Panel - from yerb_suite_main.py"""
    _report_logged = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode       = FileMode.BATCH
        self._undo_log: list = []
        self._rules: list[RuleBlock] = []
        self._runner = WorkerRunner(self)
        self._last_run_was_dry_run: bool = False
        self._renamer_trunc_info: tuple[int, int] | None = None
        self._run_id: int = 0

        # Scroll wrapper
        _outer = QVBoxLayout(self)
        _outer.setContentsMargins(0, 0, 0, 0)
        _outer.setSpacing(0)
        _scroll = QScrollArea()
        _scroll.setWidgetResizable(True)
        _scroll.setFrameShape(QFrame.Shape.NoFrame)
        _inner = QWidget()
        root = QVBoxLayout(_inner)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        _scroll.setWidget(_inner)
        _outer.addWidget(_scroll)

        self._hdr = QLabel(tr("renamer_title"))
        self._hdr.setWordWrap(True)
        self._hdr.setStyleSheet(
            f"font-size:24px;font-weight:800;color:{PALETTE['text_primary']};"
            "background:transparent;border:none;padding:2px 0 6px 0;"
        )
        root.addWidget(self._hdr)
        root.addWidget(Divider())

        # ── Profil Yönetimi (Toolbar) ──
        root.addSpacing(20)
        # PresetBlock - teknik ID "renamer" kullan (çeviri bağımsız)
        self._preset_block = PresetBlock("renamer", self.get_params, self.set_params)
        root.addLayout(self._preset_block)
        root.addWidget(Divider())
        
        # Dil değişikliğine kaydol
        register_language_change_callback(self._refresh_labels)

        main_row = QHBoxLayout()
        main_row.setSpacing(16)

        # Left controls
        left = QVBoxLayout()
        left.setSpacing(12)

        # Input group
        self._in_grp = SectionGroup(tr("renamer_input_group"))
        in_lay  = QVBoxLayout(self._in_grp)
        self._input_batch  = folder_row(in_lay, tr("renamer_folder_label"),  tr("renamer_folder_placeholder"))
        self._input_single = file_row(in_lay,   tr("renamer_file_label"),     tr("renamer_file_placeholder"),
                                      "Tüm Dosyalar (*.*)")
        self._input_single.setVisible(False)
        left.addWidget(self._in_grp)

        # Extension filter
        self._ext_grp = SectionGroup(tr("renamer_ext_filter"))
        ext_lay = QHBoxLayout(self._ext_grp)
        self._ext_checks: dict[str, QCheckBox] = {}
        for ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp", ".heic", ".mp4", ".raw"]:
            cb = QCheckBox(ext)
            cb.setChecked(ext in {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"})
            self._ext_checks[ext] = cb
            ext_lay.addWidget(cb)
        ext_lay.addStretch()
        left.addWidget(self._ext_grp)

        # ── Mode Selection (Kural vs Excel) ──
        self._mode_grp = SectionGroup(tr("renamer_mode_group"))
        mode_lay = QVBoxLayout(self._mode_grp)
        
        self._mode_combo = QComboBox()
        self._mode_combo.addItems([
            tr("renamer_mode_rules"),      # "Kural Tabanlı"
            tr("renamer_mode_excel")       # "Excel Tabanlı"
        ])
        self._mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        mode_lay.addWidget(self._mode_combo)
        left.addWidget(self._mode_grp)

        # ── Excel Mapping Section ──
        self._excel_grp = SectionGroup(tr("renamer_excel_group"))
        excel_lay = QVBoxLayout(self._excel_grp)
        
        # Excel file selection
        excel_file_row = QHBoxLayout()
        self._excel_path_edit = QLineEdit()
        self._excel_path_edit.setPlaceholderText(tr("renamer_excel_placeholder"))
        self._excel_path_edit.setReadOnly(True)
        
        self._browse_excel_btn = QPushButton(tr("renamer_browse_excel"))
        self._browse_excel_btn.setObjectName("ghostBtn")
        self._browse_excel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._browse_excel_btn.setFixedHeight(30)
        self._browse_excel_btn.clicked.connect(self._browse_excel)
        
        self._create_template_btn = QPushButton(tr("renamer_create_template"))
        self._create_template_btn.setObjectName("ghostBtn")
        self._create_template_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._create_template_btn.setFixedHeight(30)
        self._create_template_btn.clicked.connect(self._create_excel_template)
        self._apply_excel_toolbar_icons()

        excel_file_row.addWidget(self._excel_path_edit, 1)
        excel_file_row.addWidget(self._browse_excel_btn)
        excel_file_row.addWidget(self._create_template_btn)
        excel_lay.addLayout(excel_file_row)
        
        # Excel help text
        self._excel_info = QLabel(tr("renamer_excel_info"))
        self._excel_info.setWordWrap(True)
        self._excel_info.setStyleSheet(f"color:{PALETTE['text_secondary']};font-size:11px;")
        excel_lay.addWidget(self._excel_info)
        
        # Initially hidden
        self._excel_grp.setVisible(False)
        left.addWidget(self._excel_grp)

        # Rules
        self._rules_grp = SectionGroup(tr("renamer_rules_group"))
        rules_lay = QVBoxLayout(self._rules_grp)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(200)
        self._rules_widget = QWidget()
        self._rules_vlay   = QVBoxLayout(self._rules_widget)
        self._rules_vlay.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._rules_vlay.setSpacing(4)
        scroll.setWidget(self._rules_widget)
        rules_lay.addWidget(scroll)

        self._add_rule_btn = QPushButton(tr("renamer_add_rule"))
        self._add_rule_btn.setObjectName("ghostBtn")
        self._add_rule_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._add_rule_btn.setFixedHeight(30)
        self._add_rule_btn.clicked.connect(self._add_rule)
        rules_lay.addWidget(self._add_rule_btn)

        sep_row = QHBoxLayout()
        self._sep_lbl = QLabel(tr("renamer_separator"))
        self._sep_lbl.setStyleSheet(f"color:{PALETTE['text_secondary']};background:transparent;border:none;")
        self._sep_edit = QLineEdit("_")
        self._sep_edit.setMaximumWidth(60)
        sep_row.addWidget(self._sep_lbl)
        sep_row.addWidget(self._sep_edit)
        sep_row.addStretch()
        rules_lay.addLayout(sep_row)
        left.addWidget(self._rules_grp)

        # Buttons
        btn_row = QHBoxLayout()
        self._preview_btn = StyledButton(tr("renamer_preview_btn"), "info")
        self._preview_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        self._rename_btn  = StyledButton(tr("renamer_rename_btn"), "primary")
        self._rename_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        self._undo_btn    = StyledButton(tr("renamer_undo_btn"), "ghost")
        self._undo_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._undo_btn.setEnabled(False)

        btn_row.addWidget(self._preview_btn)
        btn_row.addWidget(self._rename_btn)
        btn_row.addWidget(self._undo_btn)
        btn_row.addStretch()
        left.addLayout(btn_row)

        # Right: preview table + log
        right = QVBoxLayout()
        right.setSpacing(10)
        right.addSpacing(20)
        self._tbl_lbl = QLabel(tr("renamer_preview_table"))
        apply_table_title_style(self._tbl_lbl)
        right.addWidget(self._tbl_lbl)
        self._preview_empty_hint = QLabel(tr("renamer_preview_empty_hint"))
        self._preview_empty_hint.setWordWrap(True)
        apply_table_empty_hint_style(self._preview_empty_hint)
        right.addWidget(self._preview_empty_hint)
        self._preview_table = QTableView()
        self._preview_model = PreviewPairsModel(self)
        self._preview_table.setModel(self._preview_model)
        _ph = self._preview_table.horizontalHeader()
        _ph.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        _ph.setStretchLastSection(True)
        self._preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._preview_table.setAlternatingRowColors(True)
        apply_table_view_style(self._preview_table)
        right.addWidget(self._preview_table, 1)

        self._preview_cap_hint = QLabel("")
        self._preview_cap_hint.setWordWrap(True)
        self._preview_cap_hint.setVisible(False)
        self._table_hints = TableHintController(
            self._tbl_lbl,
            self._preview_empty_hint,
            self._preview_cap_hint,
            title_tr_key="renamer_preview_table",
            empty_tr_key="renamer_preview_empty_hint",
            header_refresh_callback=self._preview_model.refresh_headers,
        )
        self._table_hints.apply_styles()
        right.addWidget(self._preview_cap_hint)

        self._col_width_persistence = ColumnWidthPersistence(
            self._preview_table,
            "renamer_preview_table_column_widths",
            min_width=48,
        )
        self._col_width_persistence.restore()

        self._log = LogPanel()
        self._log.setMaximumHeight(130)
        right.addWidget(self._log)
        self._report_logged.connect(self._log.append_log)

        main_row.addLayout(left, 2)
        main_row.addLayout(right, 3)
        root.addLayout(main_row, 1)

        # Add default rule
        self._add_rule()

        # Connections
        self._preview_btn.clicked.connect(self._run_preview)
        self._rename_btn.clicked.connect(self._run_rename)
        self._undo_btn.clicked.connect(self._undo)

        register_theme_refresh_callback(self._refresh_renamer_chrome)
        self._refresh_renamer_chrome()
        self._refresh_labels()
        self._sync_preview_empty_hint()

    def _sync_preview_empty_hint(self) -> None:
        if not hasattr(self, "_table_hints"):
            return
        rows = self._preview_model.rowCount() if hasattr(self, "_preview_model") else 0
        self._table_hints.sync_empty(rows)

    def _sync_preview_cap_hint(self) -> None:
        if not hasattr(self, "_table_hints"):
            return
        self._table_hints.sync_cap(self._renamer_trunc_info)

    def _refresh_renamer_chrome(self):
        bg_deep = PALETTE.get("bg_deep", "#0f172a")
        bg_card = PALETTE.get("bg_card", "#1e293b")
        border = PALETTE.get("border", "#334155")
        accent = PALETTE.get("accent_blue", "#0ea5e9")

        self._apply_excel_toolbar_icons()
        self._hdr.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {PALETTE['text_primary']}; "
            "background: transparent; border: none; padding: 2px 0 6px 0;"
        )
        if hasattr(self, "_excel_info"):
            self._excel_info.setStyleSheet(
                f"color:{PALETTE['text_secondary']};font-size:11px;"
            )
        self._sep_lbl.setStyleSheet(
            f"color:{PALETTE['text_secondary']};background:transparent;border:none;"
        )

        group_qss = build_intersect_groupbox_qss(selector="QGroupBox", radius=12, margin_top=18, title_left=14, title_font_size=12)
        input_style = (
            f"{group_qss}"
            f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{"
            f"  background-color: {bg_deep};"
            f"  color: {PALETTE['text_primary']};"
            f"  border: 1px solid {border};"
            f"  border-radius: 6px;"
            f"  padding: 8px 12px;"
            f"  font-size: 13px;"
            f"}}"
            f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{"
            f"  border: 1px solid {accent};"
            f"  background-color: {bg_card};"
            f"}}"
            f"QPushButton#ghostBtn {{"
            f"  background: transparent; color: {PALETTE['text_secondary']};"
            f"  border: 1px solid {border}; border-radius: 6px; padding: 6px 12px; font-weight: 600;"
            f"}}"
            f"QPushButton#ghostBtn:hover {{"
            f"  background: {border}; color: white;"
            f"}}"
            f"QPushButton#dangerBtn {{"
            f"  background: transparent; color: {PALETTE.get('error', '#ef4444')};"
            f"  border: 1px solid {PALETTE.get('error', '#ef4444')}; border-radius: 6px; font-weight: bold;"
            f"}}"
            f"QPushButton#dangerBtn:hover {{"
            f"  background: {PALETTE.get('error', '#ef4444')}; color: white;"
            f"}}"
        )
        self.setStyleSheet(input_style)

        apply_table_view_style(self._preview_table)
        if hasattr(self, "_table_hints"):
            self._table_hints.apply_styles()

    def _apply_excel_toolbar_icons(self) -> None:
        if not hasattr(self, "_browse_excel_btn"):
            return
        self._browse_excel_btn.setIcon(qicon_svg("folder-open", PALETTE["text_secondary"], 18))
        self._browse_excel_btn.setIconSize(QSize(18, 18))
        self._create_template_btn.setIcon(qicon_svg("file-plus", PALETTE.get("text_primary", "#FFFFFF"), 18))
        self._create_template_btn.setIconSize(QSize(18, 18))

    def set_mode(self, mode: FileMode | int):
        if isinstance(mode, int):
            mode = FileMode.BATCH if mode == BatchSingleMode.BATCH else FileMode.SINGLE
        self._mode = mode
        self._input_batch.setVisible(mode == FileMode.BATCH)
        self._input_single.setVisible(mode == FileMode.SINGLE)

    def _on_mode_changed(self, index: int):
        """Kural/Excel modu değiştiğinde UI'ı güncelle"""
        is_excel_mode = (index == 1)
        self._excel_grp.setVisible(is_excel_mode)
        self._rules_grp.setVisible(not is_excel_mode)
        # Buton metinlerini güncelle
        if is_excel_mode:
            self._preview_btn.setText(tr("renamer_preview_excel_btn"))
            self._rename_btn.setText(tr("renamer_rename_excel_btn"))
        else:
            self._preview_btn.setText(tr("renamer_preview_btn"))
            self._rename_btn.setText(tr("renamer_rename_btn"))

    def _browse_excel(self):
        """Excel dosyası seçme dialogu"""
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("renamer_excel_dialog_title"),
            "",
            tr("renamer_file_filter_excel_open"),
        )
        if path:
            self._excel_path_edit.setText(path)

    def _create_excel_template(self):
        """Seçili klasördeki dosyaları okuyarak Excel şablonu oluşturur"""
        folder = self._input_batch.text().strip()
        if self._mode == FileMode.SINGLE:
            single = self._input_single.text().strip()
            if single and os.path.isfile(single):
                folder = str(Path(single).parent)

        if not folder or not os.path.isdir(folder):
            QMessageBox.warning(self, tr("warning_title"), tr("renamer_select_folder_warning"))
            return

        default_fn = tr("renamer_template_default_filename")
        # Dosya kaydetme dialogu
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("renamer_save_template_title"),
            os.path.join(folder, default_fn),
            tr("renamer_file_filter_excel_save"),
        )
        
        if not save_path:
            return
        
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill
            
            # Klasördeki dosyaları al
            exts = self._selected_exts()
            files = sorted([
                f for f in Path(folder).iterdir()
                if f.is_file() and f.suffix.lower() in exts
            ])
            
            if not files:
                QMessageBox.information(self, tr("renamer_info_title"), tr("renamer_no_files_in_folder"))
                return
            
            # Excel oluştur
            wb = openpyxl.Workbook()
            ws = wb.active
            _st = tr("renamer_template_sheet_title")
            ws.title = _st[:31] if len(_st) > 31 else _st
            
            # Başlıklar
            ws.cell(row=1, column=1, value=tr("renamer_template_col1"))
            ws.cell(row=1, column=2, value=tr("renamer_template_col2"))
            
            # Başlık stili
            header_font = Font(bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color="3B82F6", end_color="3B82F6", fill_type="solid")
            
            for col in range(1, 3):
                cell = ws.cell(row=1, column=col)
                cell.font = header_font
                cell.fill = header_fill
            
            # Dosya isimlerini yaz
            for idx, file_path in enumerate(files, start=2):
                ws.cell(row=idx, column=1, value=file_path.name)
                ws.cell(row=idx, column=2, value="")  # Yeni isim boş
            
            # Sütun genişlikleri
            ws.column_dimensions['A'].width = 40
            ws.column_dimensions['B'].width = 40
            
            wb.save(save_path)
            wb.close()
            
            # Oluşturulan dosyayı otomatik seç
            self._excel_path_edit.setText(save_path)
            
            QMessageBox.information(
                self, 
                tr("renamer_success_title"), 
                tr("renamer_template_created").format(count=len(files), path=save_path)
            )
            
        except Exception as e:
            QMessageBox.critical(self, tr("renamer_error_title"), f"{tr('renamer_template_error')}: {e}")

    def _add_rule(self):
        block = RuleBlock(self._remove_rule)
        self._rules.append(block)
        self._rules_vlay.addWidget(block)

    def _remove_rule(self, block: RuleBlock):
        if block in self._rules:
            self._rules.remove(block)
            block.deleteLater()

    def _selected_exts(self) -> set:
        return {ext for ext, cb in self._ext_checks.items() if cb.isChecked()}

    def get_params(self) -> dict:
        params = {
            "mode": file_mode_to_json(self._mode),
            "rename_mode": self._mode_combo.currentIndex(),  # 0=Kural, 1=Excel
            "rules": [b.get_rule() for b in self._rules],
            "sep": self._sep_edit.text(),
            "exts": list(self._selected_exts())
        }
        # Excel modu parametreleri
        if self._mode_combo.currentIndex() == 1:
            params["excel_path"] = self._excel_path_edit.text()
        params["folder_path"] = self._input_batch.text().strip()
        params["single_path"] = self._input_single.text().strip()
        return params

    def set_params(self, p: dict):
        """Restore Renamer panel from a saved preset dict."""
        if not isinstance(p, dict):
            return
        if "mode" in p:
            self.set_mode(parse_file_mode(p["mode"]))
        # Mod seçimi (Kural/Excel)
        if "rename_mode" in p:
            self._mode_combo.setCurrentIndex(p["rename_mode"])
            self._on_mode_changed(p["rename_mode"])
        
        if "sep" in p:
            self._sep_edit.setText(p["sep"])
        if "exts" in p:
            for ext, cb in self._ext_checks.items():
                cb.setChecked(ext in p["exts"])
        if "rules" in p and isinstance(p.get("rules"), list):
            # Clear existing rules
            for block in list(self._rules):
                self._remove_rule(block)
            for rule in p["rules"]:
                block = RuleBlock(self._remove_rule)
                block.set_rule(rule)
                self._rules.append(block)
                self._rules_vlay.addWidget(block)
        # Excel path
        if "excel_path" in p:
            self._excel_path_edit.setText(str(p.get("excel_path") or ""))
        if "folder_path" in p:
            self._input_batch.setText(str(p.get("folder_path") or ""))
        if "single_path" in p:
            self._input_single.setText(str(p.get("single_path") or ""))
        if not self._rules:
            self._add_rule()

    def _run_preview(self):
        self._run(dry_run=True)

    def _run_rename(self):
        # Excel modunda kural kontrolü yapma
        if self._mode_combo.currentIndex() == 0 and not self._rules:
            QMessageBox.warning(self, tr("warning_title"), tr("renamer_add_rule_warning"))
            return
        # Excel modunda dosya kontrolü
        if self._mode_combo.currentIndex() == 1 and not self._excel_path_edit.text():
            QMessageBox.warning(self, tr("warning_title"), tr("renamer_select_excel_warning"))
            return
        self._run(dry_run=False)

    def _run(self, dry_run: bool):
        if self._runner.is_running():
            self._runner.cancel_and_wait()

        folder = self._input_batch.text().strip()
        single = self._input_single.text().strip()
        if self._mode == FileMode.BATCH and not os.path.isdir(folder):
            QMessageBox.warning(self, tr("warning_title"), tr("renamer_select_folder_warning"))
            return
        if self._mode == FileMode.SINGLE and not os.path.isfile(single):
            QMessageBox.warning(self, tr("warning_title"), tr("renamer_select_file_warning"))
            return

        exts = self._selected_exts()

        self._renamer_trunc_info = None
        self._preview_model.clear()
        self._sync_preview_empty_hint()
        self._sync_preview_cap_hint()
        self._log.clear_log()
        self._last_run_was_dry_run = dry_run

        # Excel modu mu yoksa kural modu mu?
        if self._mode_combo.currentIndex() == 1:  # Excel modu
            excel_path = self._excel_path_edit.text()
            excel_folder = (
                folder
                if self._mode == FileMode.BATCH
                else (str(Path(single).parent) if single else "")
            )
            if not excel_folder or not os.path.isdir(excel_folder):
                QMessageBox.warning(self, tr("warning_title"), tr("renamer_select_folder_warning"))
                return
            worker = ExcelMappingWorker(excel_folder, excel_path, 1, 2, exts, dry_run)
        else:  # Kural modu
            rules = [b.get_rule() for b in self._rules]
            sep   = self._sep_edit.text()
            worker = RenameWorker(folder, self._mode, single, rules, sep, exts, dry_run)

        self._run_id += 1
        rid = self._run_id
        self._runner.start(
            worker,
            bind_signals=lambda w: self._bind_worker_signals(w, rid),
            on_thread_finished=self._on_thread_finished,
        )
        event_bus.publish(
            "worker.started",
            {"panel": "renamer", "mode": "excel" if self._mode_combo.currentIndex() == 1 else "rules", "dry_run": dry_run},
        )

    def _bind_worker_signals(self, worker, rid: int):
        worker._rid = rid
        worker.log.connect(self._on_worker_log)
        worker.preview.connect(self._on_worker_preview)
        worker.finished.connect(self._on_worker_finished)
        worker.error.connect(self._on_worker_error)

    def _is_stale_sender(self) -> bool:
        sender = self.sender()
        return sender is not None and getattr(sender, "_rid", self._run_id) != self._run_id

    def _on_worker_log(self, msg: str, level: str):
        if self._is_stale_sender():
            return
        self._log.append_log(msg, level)

    def _on_worker_preview(self, pairs: list):
        if self._is_stale_sender():
            return
        self._on_preview(pairs)

    def _on_worker_finished(self, count: int, undo_log: list, extras: dict | None = None):
        if self._is_stale_sender():
            return
        self._on_finished(count, undo_log, extras)

    def _on_worker_error(self, err: str):
        if self._is_stale_sender():
            return
        self._log.append_log(err, "err")

    def _on_thread_finished(self):
        # worker.finished olayı sonuç metrikleriyle _on_finished içinde yayınlanır.
        pass

    def _on_preview(self, pairs: list):
        total = len(pairs)
        cap = get_table_display_row_cap()
        if total > cap:
            self._renamer_trunc_info = (cap, total)
            pairs = pairs[:cap]
        else:
            self._renamer_trunc_info = None

        self._preview_model.set_pairs(pairs)
        self._sync_preview_empty_hint()
        self._sync_preview_cap_hint()

    def _offer_rename_report(self, undo_log: list, extras: dict | None) -> None:
        """Gerçek yeniden adlandırma sonrası eski/yeni isim ve tam yolları Excel'e otomatik kaydeder."""
        extras = extras or _rename_report_extras()
        has_issues = any(
            extras.get(k) for k in ("skipped", "errors", "not_found")
        )
        if not undo_log and not has_issues:
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = tr("renamer_report_default_filename").format(ts=ts)
        folder = ""
        if self._mode == FileMode.BATCH:
            folder = self._input_batch.text().strip()
        else:
            single = self._input_single.text().strip()
            if single:
                folder = str(Path(single).parent)
        path = (
            os.path.join(folder, default_name)
            if folder and os.path.isdir(folder)
            else default_name
        )
        runnable = _RenameReportRunnable(self._write_rename_report, path, undo_log, extras)
        QThreadPool.globalInstance().start(runnable)

    def _write_rename_report(self, path: str, undo_log: list, extras: dict) -> None:
        labels = {
            "sheet": tr("renamer_report_sheet"),
            "sheet_issues": tr("renamer_report_sheet_issues"),
            "old_name": tr("renamer_old_name"),
            "new_name": tr("renamer_new_name"),
            "old_path": tr("renamer_report_col_old_path"),
            "new_path": tr("renamer_report_col_new_path"),
            "category": tr("renamer_report_col_category"),
            "detail": tr("renamer_report_col_detail"),
            "cat_not_found": tr("renamer_report_cat_not_found"),
            "cat_skipped": tr("renamer_report_cat_skipped"),
            "cat_errors": tr("renamer_report_cat_errors"),
        }
        try:
            export_renamer_report(path, undo_log, extras, labels)
            self._report_logged.emit(tr("renamer_report_saved").format(path=path), "ok")
        except Exception as e:
            self._report_logged.emit(tr("renamer_report_failed").format(error=e), "err")

    def _on_finished(self, count: int, undo_log: list, extras: dict | None = None):
        extras = extras if isinstance(extras, dict) else _rename_report_extras()
        err_n = len(extras.get("errors", []) or []) + len(extras.get("not_found", []) or [])
        skipped_n = len(extras.get("skipped", []) or [])
        total_n = int(count) + err_n + skipped_n
        event_bus.publish(
            "worker.finished",
            {
                "panel": "renamer",
                "processed": int(count),
                "total": int(max(total_n, count)),
                "errors": int(err_n),
                "error": None if err_n <= 0 else "worker_partial_fail",
                "bytes_input": int(extras.get("bytes_input", 0) or 0),
            },
        )
        if undo_log:
            self._undo_log = undo_log
            self._undo_btn.setEnabled(True)
        if count > 0:
            self._log.append_log(tr("renamer_success_count").format(count), "ok")
        if not self._last_run_was_dry_run:
            has_issues = any(
                extras.get(k) for k in ("skipped", "errors", "not_found")
            )
            if undo_log or has_issues:
                QTimer.singleShot(0, lambda: self._offer_rename_report(undo_log, extras))

    def _undo(self):
        if not self._undo_log:
            return
        errors = 0
        for entry in reversed(self._undo_log):
            try:
                Path(entry["new"]).rename(Path(entry["old"]))
            except Exception as e:
                self._log.append_log(tr("renamer_undo_error").format(e), "err")
                errors += 1
        restored = len(self._undo_log) - errors
        self._log.append_log(tr("renamer_undo_success").format(restored), "ok")
        self._undo_log.clear()
        self._undo_btn.setEnabled(False)
        self._renamer_trunc_info = None
        self._preview_model.clear()
        self._sync_preview_empty_hint()
        self._sync_preview_cap_hint()

    def _refresh_labels(self):
        """Dil değişikliğinde etiketleri yenile"""
        # Başlık
        if hasattr(self, '_hdr'):
            self._hdr.setText(tr("renamer_title"))
        
        # PresetBlock
        if hasattr(self, '_preset_block') and hasattr(self._preset_block, 'refresh_labels'):
            self._preset_block.refresh_labels()
        
        # Girdi grubu
        if hasattr(self, '_input_batch'):
            self._input_batch.setLabel(tr("renamer_folder_label"))
            self._input_batch.setPlaceholderText(tr("renamer_folder_placeholder"))
        if hasattr(self, '_input_single'):
            self._input_single.setLabel(tr("renamer_file_label"))
            self._input_single.setPlaceholderText(tr("renamer_file_placeholder"))
        
        # Girdi grubu başlığı
        if hasattr(self, '_in_grp'):
            self._in_grp.setTitle(tr("renamer_input_group"))
        
        # Dosya uzantıları grubu
        if hasattr(self, '_ext_grp'):
            self._ext_grp.setTitle(tr("renamer_ext_filter"))
        
        # Mod seçimi
        if hasattr(self, '_mode_combo'):
            current_mode = self._mode_combo.currentIndex()
            self._mode_combo.setItemText(0, tr("renamer_mode_rules"))
            self._mode_combo.setItemText(1, tr("renamer_mode_excel"))
            # Butonları güncelle
            if current_mode == 1:
                self._preview_btn.setText(tr("renamer_preview_excel_btn"))
                self._rename_btn.setText(tr("renamer_rename_excel_btn"))
            else:
                self._preview_btn.setText(tr("renamer_preview_btn"))
                self._rename_btn.setText(tr("renamer_rename_btn"))
        
        # Mod grubu başlığı
        if hasattr(self, '_mode_grp'):
            self._mode_grp.setTitle(tr("renamer_mode_group"))
        
        # Excel grubu
        if hasattr(self, '_excel_grp'):
            self._excel_grp.setTitle(tr("renamer_excel_group"))
        if hasattr(self, '_browse_excel_btn'):
            self._browse_excel_btn.setText(tr("renamer_browse_excel"))
        if hasattr(self, '_create_template_btn'):
            self._create_template_btn.setText(tr("renamer_create_template"))
        if hasattr(self, '_browse_excel_btn'):
            self._apply_excel_toolbar_icons()
        if hasattr(self, '_excel_path_edit'):
            self._excel_path_edit.setPlaceholderText(tr("renamer_excel_placeholder"))
        if hasattr(self, "_excel_info"):
            self._excel_info.setText(tr("renamer_excel_info"))
        
        # Kurallar grubu
        if hasattr(self, '_rules_grp'):
            self._rules_grp.setTitle(tr("renamer_rules_group"))
        if hasattr(self, '_add_rule_btn'):
            self._add_rule_btn.setText(tr("renamer_add_rule"))
        if hasattr(self, '_sep_lbl'):
            self._sep_lbl.setText(tr("renamer_separator"))
        
        # Butonlar
        if hasattr(self, '_undo_btn'):
            self._undo_btn.setText(tr("renamer_undo_btn"))
        # Önizleme tablosu
        if hasattr(self, "_table_hints"):
            self._table_hints.refresh_texts()
        self._sync_preview_cap_hint()
        
        # RuleBlock'ların çevirilerini güncelle
        if hasattr(self, '_rules'):
            for rule_block in self._rules:
                if hasattr(rule_block, 'refresh_labels'):
                    rule_block.refresh_labels()

class _RenameReportRunnable(QRunnable):
    """QThreadPool-compatible wrapper for report file I/O."""

    def __init__(self, fn, *args):
        super().__init__()
        self._fn = fn
        self._args = args

    def run(self):
        self._fn(*self._args)
