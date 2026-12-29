"""Coordinate-plane & size metrics for detected objects and scene regions.

Pure domain module (zero Qt imports, zero ``application/`` imports).
Computes normalized/pixel coordinates, width/height/area percentages, 3x3
screen regions, center eccentricity, exact downsampled union coverage, and
annotated PNG overlays for visual perception stimulus analysis.
"""

from __future__ import annotations

import json
import math
from typing import Any

import cv2
import numpy as np

# Color palette (BGR) cycling across detected items for readable overlays.
_PALETTE_BGR: tuple[tuple[int, int, int], ...] = (
    (241, 102, 99),   # Indigo
    (247, 85, 168),   # Violet
    (129, 185, 16),   # Emerald
    (11, 158, 245),   # Amber
    (212, 182, 6),    # Cyan
    (94, 63, 244),    # Rose
    (22, 204, 132),   # Lime
    (246, 130, 59),   # Blue
)


def _quadrant_3x3(cx_norm: float, cy_norm: float) -> str:
    row = "top" if cy_norm < (1.0 / 3.0) else ("bottom" if cy_norm >= (2.0 / 3.0) else "middle")
    col = "left" if cx_norm < (1.0 / 3.0) else ("right" if cx_norm >= (2.0 / 3.0) else "center")
    if row == "middle" and col == "center":
        return "center"
    return f"{row}-{col}"


def enrich_detections_with_spatial_metrics(
    detections: list[dict[str, Any]],
    image_w: int,
    image_h: int,
) -> list[dict[str, Any]]:
    """Enrich raw ``{"bbox": [x1, y1, x2, y2], ...}`` detections with spatial stats.

    Sorted descending by ``area_pct`` (ties broken by ``confidence``).
    """
    w_img = max(1, int(image_w))
    h_img = max(1, int(image_h))
    img_area = float(w_img * h_img)
    half_w = w_img / 2.0
    half_h = h_img / 2.0
    max_dist = max(1e-6, math.hypot(half_w, half_h))

    enriched: list[dict[str, Any]] = []
    for det in detections:
        raw_box = det.get("bbox") or det.get("bbox_px")
        if not isinstance(raw_box, (list, tuple)) or len(raw_box) < 4:
            continue
        try:
            rx1, ry1, rx2, ry2 = (float(raw_box[0]), float(raw_box[1]), float(raw_box[2]), float(raw_box[3]))
        except (TypeError, ValueError):
            continue

        x1 = max(0, min(w_img, int(round(min(rx1, rx2)))))
        y1 = max(0, min(h_img, int(round(min(ry1, ry2)))))
        x2 = max(0, min(w_img, int(round(max(rx1, rx2)))))
        y2 = max(0, min(h_img, int(round(max(ry1, ry2)))))

        bw = max(0, x2 - x1)
        bh = max(0, y2 - y1)
        if bw == 0 or bh == 0:
            continue

        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        cx_norm = cx / w_img
        cy_norm = cy / h_img
        area_px = bw * bh
        area_pct = (area_px / img_area) * 100.0
        ecc_pct = (math.hypot(cx - half_w, cy - half_h) / max_dist) * 100.0

        label_raw = det.get("class_name")
        if label_raw is None:
            label_raw = det.get("label", "object")
        label = str(label_raw).strip() or "object"

        try:
            conf = float(det.get("confidence", 1.0))
        except (TypeError, ValueError):
            conf = 1.0
        conf = max(0.0, min(1.0, conf))

        item: dict[str, Any] = {
            "label": label,
            "class_name": label,
            "confidence": round(conf, 4),
            "bbox_px": [x1, y1, x2, y2],
            "bbox_norm": [
                round(x1 / w_img, 4),
                round(y1 / h_img, 4),
                round(x2 / w_img, 4),
                round(y2 / h_img, 4),
            ],
            "center_px": [round(cx, 1), round(cy, 1)],
            "center_norm": [round(cx_norm, 4), round(cy_norm, 4)],
            "width_px": bw,
            "height_px": bh,
            "width_pct": round((bw / w_img) * 100.0, 2),
            "height_pct": round((bh / h_img) * 100.0, 2),
            "area_px": area_px,
            "area_pct": round(area_pct, 2),
            "aspect_ratio": round(bw / max(1.0, float(bh)), 3),
            "quadrant_3x3": _quadrant_3x3(cx_norm, cy_norm),
            "eccentricity_pct": round(min(100.0, max(0.0, ecc_pct)), 2),
        }
        if "class_id" in det:
            item["class_id"] = det["class_id"]
        enriched.append(item)

    enriched.sort(
        key=lambda d: (float(d["area_pct"]), float(d["confidence"])),
        reverse=True,
    )
    return enriched


def _union_coverage_pct(
    enriched: list[dict[str, Any]],
    image_w: int,
    image_h: int,
    grid_max: int = 256,
) -> float:
    if not enriched or image_w <= 0 or image_h <= 0:
        return 0.0
    scale = min(1.0, float(grid_max) / float(max(image_w, image_h)))
    gw = max(1, int(round(image_w * scale)))
    gh = max(1, int(round(image_h * scale)))
    mask = np.zeros((gh, gw), dtype=np.uint8)
    for item in enriched:
        bn = item.get("bbox_norm")
        if not isinstance(bn, (list, tuple)) or len(bn) < 4:
            continue
        gx1 = max(0, min(gw, int(round(float(bn[0]) * gw))))
        gy1 = max(0, min(gh, int(round(float(bn[1]) * gh))))
        gx2 = max(0, min(gw, int(round(float(bn[2]) * gw))))
        gy2 = max(0, min(gh, int(round(float(bn[3]) * gh))))
        if gx2 <= gx1:
            gx2 = min(gw, gx1 + 1)
        if gy2 <= gy1:
            gy2 = min(gh, gy1 + 1)
        mask[gy1:gy2, gx1:gx2] = 1
    return round(float(np.count_nonzero(mask)) / float(gw * gh) * 100.0, 2)


def summarize_spatial_detections(
    enriched: list[dict[str, Any]],
    *,
    prefix: str,
    image_w: int | None = None,
    image_h: int | None = None,
) -> dict[str, Any]:
    """Build flat CSV/XLSX-safe summary columns from enriched spatial items."""
    count = len(enriched)
    if count == 0:
        return {
            f"{prefix}_Count": 0,
            f"{prefix}_Total_Coverage_Pct": 0.0,
            f"{prefix}_Largest_Label": "",
            f"{prefix}_Largest_Area_Pct": 0.0,
            f"{prefix}_Largest_Region": "",
            f"{prefix}_Mean_Eccentricity_Pct": 0.0,
            f"{prefix}_Summary": "",
            f"{prefix}_Items_JSON": "[]",
        }

    if image_w is not None and image_h is not None and image_w > 0 and image_h > 0:
        cov = _union_coverage_pct(enriched, image_w, image_h)
    else:
        cov = _union_coverage_pct(enriched, 1000, 1000)

    largest = enriched[0]
    mean_ecc = round(
        sum(float(it.get("eccentricity_pct", 0.0)) for it in enriched) / count,
        2,
    )
    summary_parts = [
        f"{it['label']} ({it['quadrant_3x3']}, {it['area_pct']:.1f}%)"
        for it in enriched[:8]
    ]
    compact_items = enriched[:25]
    return {
        f"{prefix}_Count": count,
        f"{prefix}_Total_Coverage_Pct": cov,
        f"{prefix}_Largest_Label": str(largest["label"]),
        f"{prefix}_Largest_Area_Pct": round(float(largest["area_pct"]), 2),
        f"{prefix}_Largest_Region": str(largest["quadrant_3x3"]),
        f"{prefix}_Mean_Eccentricity_Pct": mean_ecc,
        f"{prefix}_Summary": "; ".join(summary_parts),
        f"{prefix}_Items_JSON": json.dumps(compact_items, ensure_ascii=False),
    }


def render_spatial_overlay_png(
    bgr: np.ndarray,
    enriched: list[dict[str, Any]],
    *,
    max_edge: int = 960,
) -> bytes:
    """Render a crisp coordinate-grid + bounding-box PNG overlay without mutating ``bgr``."""
    canvas = bgr.copy()
    h, w = canvas.shape[:2]
    if max_edge > 0 and max(h, w) > max_edge:
        scale = float(max_edge) / float(max(h, w))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        canvas = cv2.resize(canvas, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        scale = 1.0

    ch, cw = canvas.shape[:2]

    # Subtle 3x3 coordinate guide lines
    guide_layer = canvas.copy()
    guide_color = (220, 220, 230)
    for frac in (1.0 / 3.0, 2.0 / 3.0):
        gx = int(round(cw * frac))
        gy = int(round(ch * frac))
        cv2.line(guide_layer, (gx, 0), (gx, ch), guide_color, 1, cv2.LINE_AA)
        cv2.line(guide_layer, (0, gy), (cw, gy), guide_color, 1, cv2.LINE_AA)
    cv2.addWeighted(guide_layer, 0.35, canvas, 0.65, 0.0, dst=canvas)

    # Center crosshair marker
    mid_x, mid_y = cw // 2, ch // 2
    cv2.drawMarker(
        canvas,
        (mid_x, mid_y),
        (255, 255, 255),
        markerType=cv2.MARKER_CROSS,
        markerSize=12,
        thickness=1,
        line_type=cv2.LINE_AA,
    )

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(0.38, min(0.58, cw / 1500.0))
    thickness = 1

    for idx, item in enumerate(enriched[:25]):
        bx1, by1, bx2, by2 = item["bbox_px"]
        sx1 = max(0, min(cw - 1, int(round(bx1 * scale))))
        sy1 = max(0, min(ch - 1, int(round(by1 * scale))))
        sx2 = max(0, min(cw - 1, int(round(bx2 * scale))))
        sy2 = max(0, min(ch - 1, int(round(by2 * scale))))
        cx_px, cy_px = item["center_px"]
        scx = max(0, min(cw - 1, int(round(cx_px * scale))))
        scy = max(0, min(ch - 1, int(round(cy_px * scale))))

        color = _PALETTE_BGR[idx % len(_PALETTE_BGR)]
        cv2.rectangle(canvas, (sx1, sy1), (sx2, sy2), color, 2, cv2.LINE_AA)
        cv2.circle(canvas, (scx, scy), 4, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(canvas, (scx, scy), 3, color, -1, cv2.LINE_AA)

        raw_lbl = str(item.get("label", "obj"))
        if len(raw_lbl) > 22:
            raw_lbl = raw_lbl[:20] + ".."
        badge = f"{raw_lbl} | {float(item['area_pct']):.1f}% | {item['quadrant_3x3']}"
        # Ensure ASCII-safe rendering for cv2 Hershey font
        badge_ascii = badge.encode("ascii", errors="replace").decode("ascii")
        (tw, th), baseline = cv2.getTextSize(badge_ascii, font, font_scale, thickness)
        pad = 4
        ty_top = sy1 - th - baseline - pad * 2
        if ty_top < 0:
            ty_top = min(ch - th - baseline - pad * 2, sy1 + 2)
        ty_top = max(0, ty_top)
        tx_left = max(0, min(cw - tw - pad * 2 - 1, sx1))
        cv2.rectangle(
            canvas,
            (tx_left, ty_top),
            (tx_left + tw + pad * 2, ty_top + th + baseline + pad * 2),
            color,
            -1,
        )
        cv2.putText(
            canvas,
            badge_ascii,
            (tx_left + pad, ty_top + th + pad),
            font,
            font_scale,
            (255, 255, 255),
            thickness,
            cv2.LINE_AA,
        )

    ok, buf = cv2.imencode(".png", canvas)
    if not ok:
        raise RuntimeError("Failed to encode spatial overlay PNG")
    return buf.tobytes()


__all__ = [
    "enrich_detections_with_spatial_metrics",
    "render_spatial_overlay_png",
    "summarize_spatial_detections",
]
