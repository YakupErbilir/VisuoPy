"""Home panel scenario node canvas (workflow look)."""

from __future__ import annotations

import copy
from typing import Any
from shiboken6 import isValid

from PySide6.QtCore import QPointF, Qt, Signal, QTimer
from PySide6.QtGui import QBrush, QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from utils.translations import tr
from utils.ui_components import PALETTE

_TOOL_TR_KEY: dict[str, str] = {
    "resizer": "menu_resizer",
    "editor": "menu_editor",
    "renamer": "menu_renamer",
    "analyzer": "menu_analyzer",
    "ai_classification": "menu_ai_classification",
    "image_quality_enhancer": "menu_image_quality_enhancer",
}

class ScenarioNodeItem(QGraphicsRectItem):
    """Workflow node card for one scenario step."""

    WIDTH = 238.0
    HEIGHT = 118.0

    def __init__(self, step: dict[str, Any], index: int):
        super().__init__(0.0, 0.0, self.WIDTH, self.HEIGHT)
        self.step: dict[str, Any] = copy.deepcopy(step or {})
        self.index = int(index)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self._hdr_bg = QGraphicsRectItem(0.0, 0.0, self.WIDTH, 32.0, self)
        self._title = QGraphicsSimpleTextItem(self)
        self._title.setPos(12.0, 8.0)
        self._close = QGraphicsSimpleTextItem("x", self)
        self._close.setPos(self.WIDTH - 15.0, 8.0)
        self._meta1 = QGraphicsSimpleTextItem(self)
        self._meta1.setPos(12.0, 42.0)
        self._meta2 = QGraphicsSimpleTextItem(self)
        self._meta2.setPos(12.0, 64.0)
        self._meta3 = QGraphicsSimpleTextItem(self)
        self._meta3.setPos(12.0, 86.0)
        self.apply_theme()
        self.refresh_text()

    @staticmethod
    def _tool_label(raw_tool: str) -> str:
        t_key = _TOOL_TR_KEY.get(raw_tool, "")
        return tr(t_key) if t_key else (raw_tool or tr("unknown"))

    @staticmethod
    def _first_nonempty(params: dict[str, Any], keys: list[str], default: str = "—") -> str:
        for k in keys:
            v = params.get(k)
            if v is None:
                continue
            s = str(v).strip()
            if s:
                return s
        return default

    def _preview_rows(self) -> tuple[str, str, str]:
        params = self.step.get("params", {}) or {}
        preset = str(self.step.get("preset", "")).strip()
        r1 = f"{tr('preset_label')} {tr('scenario_preset_current') if not preset else preset}"
        mode_val = self._first_nonempty(params, ["mode"])
        r2 = f"Mod: {mode_val}"
        tool = str(self.step.get("tool", "")).strip()
        if tool == "resizer":
            w = self._first_nonempty(params, ["width"], "")
            h = self._first_nonempty(params, ["height"], "")
            method = self._first_nonempty(params, ["resize_method", "method"], "")
            tail = " / ".join(x for x in [f"{w}x{h}" if w and h else "", method] if x) or "—"
            r3 = f"Ayar: {tail}"
        elif tool == "renamer":
            rule = self._first_nonempty(params, ["rule_lines"], "—")
            r3 = f"Kural: {rule[:28]}"
        elif tool == "analyzer":
            meth = self._first_nonempty(params, ["detection_mode"], "quality")
            r3 = f"Algı: {meth}"
        elif tool == "editor":
            out_dir = self._first_nonempty(params, ["out_dir", "output_dir"], "—")
            r3 = f"Çıkış: {out_dir[:24]}"
        elif tool == "ai_classification":
            method = self._first_nonempty(params, ["method"], "ai")
            op = self._first_nonempty(params, ["operation_mode"], "copy")
            r3 = f"Yöntem: {method} / {op}"
        elif tool == "image_quality_enhancer":
            task = self._first_nonempty(params, ["task", "model", "model_id"], "enhance")
            r3 = f"Görev: {task[:24]}"
        else:
            short = self._first_nonempty(params, ["method", "task", "operation_mode"], "—")
            r3 = f"Param: {short}"
        return r1, r2, r3

    def refresh_text(self) -> None:
        raw_tool = str(self.step.get("tool", "")).strip()
        tool = self._tool_label(raw_tool)
        r1, r2, r3 = self._preview_rows()
        self._title.setText(tool)
        self._meta1.setText(r1)
        self._meta2.setText(r2)
        self._meta3.setText(r3)

    def apply_theme(self) -> None:
        self.setBrush(QBrush(QColor(PALETTE.get("bg_card", "#1a1e2f"))))
        self.setPen(QPen(QColor(PALETTE.get("border_active", "#4f46e5")), 1.2))
        self._hdr_bg.setBrush(QBrush(QColor(PALETTE.get("bg_card2", "#1e293b"))))
        self._hdr_bg.setPen(QPen(QColor(PALETTE.get("border", "#334155")), 1.0))
        self._title.setBrush(QBrush(QColor(PALETTE.get("text_primary", "#e2e8f0"))))
        self._meta1.setBrush(QBrush(QColor(PALETTE.get("text_secondary", "#cbd5e1"))))
        self._meta2.setBrush(QBrush(QColor(PALETTE.get("text_dim", "#94a3b8"))))
        self._meta3.setBrush(QBrush(QColor(PALETTE.get("text_dim", "#94a3b8"))))
        self._close.setBrush(QBrush(QColor(PALETTE.get("text_dim", "#94a3b8"))))

class ScenarioEdgeItem(QGraphicsPathItem):
    """Visual edge between two nodes (linear chain in MVP)."""

    def __init__(self):
        super().__init__()
        self.setZValue(-10.0)
        self.apply_theme()

    def apply_theme(self) -> None:
        self.setPen(QPen(QColor(PALETTE.get("accent_blue", "#3b82f6")), 2.0))

class ScenarioNodeCanvas(QGraphicsView):
    """QGraphicsView based scenario editor (MVP lineer akış)."""

    stepsChanged = Signal(list)
    selectionChanged = Signal(int)
    inputBoxClicked = Signal()
    outputBoxClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._steps: list[dict[str, Any]] = []
        self._nodes: list[ScenarioNodeItem] = []
        self._edges: list[ScenarioEdgeItem] = []
        self._suspend_emit = False
        self._in_dir_text = ""
        self._out_dir_text = ""
        self._start_block = None
        self._start_label = None
        self._start_val = None
        self._end_block = None
        self._end_label = None
        self._end_val = None
        self._hint = None
        self.setRenderHints(self.renderHints() | QPainter.RenderHint.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self._scene.selectionChanged.connect(self._emit_selection_changed)
        self._rebuild_scene()
        self.apply_theme()

    def apply_theme(self) -> None:
        canvas_bg = PALETTE.get("bg_panel", PALETTE.get("bg_deep", "#11121a"))
        border = PALETTE.get("border", "#334155")
        handle = PALETTE.get("border_active", PALETTE.get("accent_blue", "#4f46e5"))
        bg = QColor(canvas_bg)
        self.setBackgroundBrush(QBrush(bg))
        self.setStyleSheet(
            f"QGraphicsView {{ border: 1px solid {border}; border-radius: 10px; }}"
            f"QScrollBar:horizontal {{ height: 10px; background: {canvas_bg}; }}"
            f"QScrollBar::handle:horizontal {{ background: {handle}; min-width: 20px; border-radius: 4px; }}"
        )
        if self._hint is not None:
            self._hint.setBrush(QBrush(QColor(PALETTE.get("text_secondary", "#94a3b8"))))
        for n in self._nodes:
            n.apply_theme()
        for e in self._edges:
            e.apply_theme()

    def get_steps(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(s) for s in self._steps]

    @staticmethod
    def _short_path_text(path: str) -> str:
        p = str(path or "").strip()
        if not p:
            return "—"
        return p

    @staticmethod
    def _elide_for_item(item: QGraphicsSimpleTextItem, text: str, max_px: int) -> str:
        fm = QFontMetrics(item.font())
        return fm.elidedText(str(text or ""), Qt.TextElideMode.ElideRight, int(max_px))

    def set_io_paths(self, in_dir: str, out_dir: str) -> None:
        self._in_dir_text = str(in_dir or "").strip()
        self._out_dir_text = str(out_dir or "").strip()
        if self._start_block is None:
            self._rebuild_scene()
        else:
            self._layout_nodes()

    def set_steps(self, steps: list[dict[str, Any]]) -> None:
        self._steps = [copy.deepcopy(s or {}) for s in (steps or [])]
        self._rebuild_scene()
        if not self._suspend_emit:
            self.stepsChanged.emit(self.get_steps())

    def add_step(self, step: dict[str, Any]) -> None:
        self._steps.append(copy.deepcopy(step or {}))
        self._rebuild_scene()
        if not self._suspend_emit:
            self.stepsChanged.emit(self.get_steps())

    def remove_step(self, index: int) -> None:
        if index < 0 or index >= len(self._steps):
            return
        self._steps.pop(index)
        self._rebuild_scene()
        if not self._suspend_emit:
            self.stepsChanged.emit(self.get_steps())

    def move_step(self, src: int, dst: int) -> None:
        if src < 0 or src >= len(self._steps) or dst < 0 or dst >= len(self._steps):
            return
        if src == dst:
            return
        item = self._steps.pop(src)
        self._steps.insert(dst, item)
        self._rebuild_scene()
        if not self._suspend_emit:
            self.stepsChanged.emit(self.get_steps())

    def set_selected_index(self, index: int) -> None:
        # Rebuild sonrasında stale wrapper'ları ayıkla.
        self._nodes = [n for n in self._nodes if isValid(n)]
        if index < 0 or index >= len(self._nodes):
            return
        node = self._nodes[index]
        if not isValid(node):
            return
        try:
            node.setSelected(True)
            self.centerOn(node)
        except RuntimeError:
            # Scene rebuild sırasında stale QObject referansı gelebilir; güvenli no-op.
            return

    def mouseReleaseEvent(self, event) -> None:
        hit = self.itemAt(event.pos())
        if hit is not None:
            owner = hit
            while owner is not None and not isinstance(owner, ScenarioNodeItem):
                owner = owner.parentItem()
            if isinstance(owner, ScenarioNodeItem):
                if hit == owner._close:
                    self._remove_node_item(owner)
                    super().mouseReleaseEvent(event)
                    return
        if hit is not None and self._start_block is not None and self._end_block is not None:
            if hit == self._start_block or getattr(hit, "parentItem", lambda: None)() == self._start_block:
                self.inputBoxClicked.emit()
                super().mouseReleaseEvent(event)
                return
            if hit == self._end_block or getattr(hit, "parentItem", lambda: None)() == self._end_block:
                self.outputBoxClicked.emit()
                super().mouseReleaseEvent(event)
                return
        super().mouseReleaseEvent(event)
        if not self._nodes:
            return
        sorted_nodes = sorted(self._nodes, key=lambda n: n.scenePos().x())
        old_order = [id(n) for n in self._nodes]
        new_order = [id(n) for n in sorted_nodes]
        if old_order != new_order:
            by_id = {id(n): n for n in self._nodes}
            self._steps = [copy.deepcopy(by_id[k].step) for k in new_order]
            self._rebuild_scene()
            if not self._suspend_emit:
                self.stepsChanged.emit(self.get_steps())
        else:
            self._layout_nodes()

    def _remove_node_item(self, node: ScenarioNodeItem) -> None:
        if not isValid(node):
            return
        idx = node.index
        if idx < 0 or idx >= len(self._steps):
            return
        self._steps.pop(idx)
        self._rebuild_scene()
        if not self._suspend_emit:
            self.stepsChanged.emit(self.get_steps())

    def _emit_selection_changed(self) -> None:
        selected = self._scene.selectedItems()
        if not selected:
            self.selectionChanged.emit(-1)
            return
        node = selected[0]
        if not isinstance(node, ScenarioNodeItem):
            self.selectionChanged.emit(-1)
            return
        self.selectionChanged.emit(node.index)

    def _rebuild_scene(self) -> None:
        self._scene.blockSignals(True)

        # ── Hint (ilk başta veya yoksa oluştur) ─────────────────────────────
        if self._hint is None:
            self._hint = self._scene.addSimpleText(tr("home_node_canvas_hint"))
            self._hint.setBrush(QBrush(QColor(PALETTE.get("text_secondary", "#94a3b8"))))
            self._hint.setPos(18.0, 18.0)
        self._hint.setVisible(not self._steps)

        # ── Start/end blocks (ilk başta oluştur) ────────────────────────────
        if self._start_block is None:
            self._start_block = self._scene.addRect(0, 0, 130, 58)
            self._start_label = self._scene.addSimpleText(tr("input_folder"))
            self._start_label.setParentItem(self._start_block)
            self._start_val = self._scene.addSimpleText("")
            self._start_val.setParentItem(self._start_block)
            self._start_label.setZValue(2.0)
            self._start_val.setZValue(2.0)
        if self._end_block is None:
            self._end_block = self._scene.addRect(0, 0, 130, 58)
            self._end_label = self._scene.addSimpleText(tr("output_folder"))
            self._end_label.setParentItem(self._end_block)
            self._end_val = self._scene.addSimpleText("")
            self._end_val.setParentItem(self._end_block)
            self._end_label.setZValue(2.0)
            self._end_val.setZValue(2.0)

        # ── Node'ları güncelle / ekle / sil (clear() KULLANMADAN) ────────────
        # Fazla node'ları sil
        while len(self._nodes) > len(self._steps):
            node = self._nodes.pop()
            self._scene.removeItem(node)
        # Eksik node'ları ekle
        for idx in range(len(self._nodes), len(self._steps)):
            node = ScenarioNodeItem(self._steps[idx], idx)
            self._scene.addItem(node)
            self._nodes.append(node)
        # Mevcut node'ları güncelle
        for idx, node in enumerate(self._nodes):
            node.step = copy.deepcopy(self._steps[idx])
            node.index = idx
            node.refresh_text()

        # ── Edge'leri güncelle / ekle / sil ──────────────────────────────────
        while len(self._edges) > max(0, len(self._nodes) - 1):
            edge = self._edges.pop()
            self._scene.removeItem(edge)
        for _ in range(len(self._edges), max(0, len(self._nodes) - 1)):
            e = ScenarioEdgeItem()
            self._scene.addItem(e)
            self._edges.append(e)

        self._layout_nodes()
        self.apply_theme()
        self._scene.blockSignals(False)

    def _layout_nodes(self) -> None:
        x = 160.0
        y = 34.0
        gap = 38.0
        if self._start_block is None or self._end_block is None:
            return
        self._start_block.setPos(12.0, y + 24.0)
        self._start_block.setRect(0.0, 0.0, 130.0, 58.0)
        if self._start_label is not None:
            self._start_label.setPos(8.0, 6.0)
        if self._start_val is not None:
            self._start_val.setPos(8.0, 28.0)
        for idx, node in enumerate(self._nodes):
            node.index = idx
            node.refresh_text()
            node.setPos(QPointF(x, y))
            x += ScenarioNodeItem.WIDTH + gap
        for idx, edge in enumerate(self._edges):
            a = self._nodes[idx]
            b = self._nodes[idx + 1]
            p = QPainterPath()
            ax = a.scenePos().x() + ScenarioNodeItem.WIDTH
            ay = a.scenePos().y() + ScenarioNodeItem.HEIGHT / 2.0
            bx = b.scenePos().x()
            by = b.scenePos().y() + ScenarioNodeItem.HEIGHT / 2.0
            p.moveTo(ax, ay)
            head_x = bx - 14.0
            p.lineTo(head_x, by)
            p.moveTo(head_x - 4.0, by - 6.0)
            p.lineTo(head_x, by)
            p.lineTo(head_x - 4.0, by + 6.0)
            edge.setPath(p)
        if self._nodes:
            last = self._nodes[-1]
            out_x = last.scenePos().x() + ScenarioNodeItem.WIDTH + 26.0
        else:
            out_x = 170.0
        self._end_block.setPos(out_x, y + 24.0)
        self._end_block.setRect(0.0, 0.0, 130.0, 58.0)
        if self._end_label is not None:
            self._end_label.setPos(8.0, 6.0)
        if self._end_val is not None:
            self._end_val.setPos(8.0, 28.0)
        width = out_x + 170.0
        height = max(220.0, y + ScenarioNodeItem.HEIGHT + 36.0)
        self._scene.setSceneRect(0.0, 0.0, width, height)
        if self._start_label is not None:
            self._start_label.setBrush(QBrush(QColor(PALETTE.get("text_primary", "#e2e8f0"))))
            self._start_label.setText(self._elide_for_item(self._start_label, tr("input_folder"), 112))
        if self._end_label is not None:
            self._end_label.setBrush(QBrush(QColor(PALETTE.get("text_primary", "#e2e8f0"))))
            self._end_label.setText(self._elide_for_item(self._end_label, tr("output_folder"), 112))
        if self._start_val is not None:
            self._start_val.setBrush(QBrush(QColor(PALETTE.get("text_dim", "#94a3b8"))))
            self._start_val.setText(
                self._elide_for_item(self._start_val, self._short_path_text(self._in_dir_text), 112)
            )
        if self._end_val is not None:
            self._end_val.setBrush(QBrush(QColor(PALETTE.get("text_dim", "#94a3b8"))))
            self._end_val.setText(
                self._elide_for_item(self._end_val, self._short_path_text(self._out_dir_text), 112)
            )
        block_pen = QPen(QColor(PALETTE.get("accent_blue", PALETTE.get("border_active", "#4f46e5"))), 1.3)
        block_br = QBrush(QColor(PALETTE.get("bg_card2", PALETTE.get("bg_card", "#1a1e2f"))))
        self._start_block.setPen(block_pen)
        self._start_block.setBrush(block_br)
        self._end_block.setPen(block_pen)
        self._end_block.setBrush(block_br)
