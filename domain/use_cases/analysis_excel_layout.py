"""
Analyzer Excel layout: one summary row per image plus optional detail sheets.

YOLO ``Object_Detections`` and segmentation percentage dicts are removed from
the summary sheet and written as flat tables for filtering / pivoting.
"""

from __future__ import annotations

import json
import re
from typing import Any

# Excel sheet name limit is 31 characters.
SHEET_SUMMARY = "Özet"
SHEET_DETECTIONS = "Tespitler"
SHEET_SEGMENTATION = "Segmentasyon"

# COCO (80) — same class order as common YOLOv5/v8 ONNX heads exporting COCO.
_COCO80: tuple[str, ...] = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
)

def yolo_coco_class_name(class_id: int) -> str:
    """COCO id 0..79 → English name; otherwise generic ``Sınıf_k``."""
    if isinstance(class_id, float) and class_id == int(class_id):
        class_id = int(class_id)
    if not isinstance(class_id, int):
        return "bilinmiyor"
    if 0 <= class_id < len(_COCO80):
        return _COCO80[class_id]
    if class_id >= 0:
        return f"Sınıf_{class_id}"
    return "bilinmiyor"

def _parse_detections_list(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return []
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return [x for x in parsed if isinstance(x, dict)]
        except json.JSONDecodeError:
            pass
        try:
            import ast

            parsed = ast.literal_eval(s)
            if isinstance(parsed, list):
                return [x for x in parsed if isinstance(x, dict)]
        except (ValueError, SyntaxError):
            pass
    return []

def build_summary_dataframe_rows(
    results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """One dict per image; drops nested columns that have their own sheets."""
    drop = {"Object_Detections", "Segmentation_Class_Percentages"}
    out: list[dict[str, Any]] = []
    for r in results:
        row = {k: v for k, v in r.items() if k not in drop}
        out.append(row)
    return out

# Özet sayfası: boyut + tespit/segmentasyon özetleri sabit sırada, sonra vision (Emotic/SigLIP/BLIP), kalan metrikler.
_SUMMARY_DETECTION_ORDER: tuple[str, ...] = (
    "Object_Detection_Count",
    "Object_Detections_Class_Summary",
    "Object_Detection_Error",
    "Object_Detection",
)
_SUMMARY_SEGMENTATION_ORDER: tuple[str, ...] = (
    "Segmentation_Classes",
    "Segmentation_Error",
)

def order_summary_columns(columns: list[str]) -> list[str]:
    colset = set(columns)
    fixed = ["Filename", "Width_px", "Height_px"]
    head = [c for c in fixed if c in colset]
    used = set(head)

    detection_mid = [c for c in _SUMMARY_DETECTION_ORDER if c in colset and c not in used]
    used.update(detection_mid)

    segmentation_mid = [
        c for c in _SUMMARY_SEGMENTATION_ORDER if c in colset and c not in used
    ]
    used.update(segmentation_mid)

    tail = [c for c in columns if c not in used]

    def _vision_rank(name: str) -> tuple[int, str]:
        n = str(name)
        if n.startswith("Emotic_"):
            return (0, n)
        if n.startswith("PerceptCLIP_"):
            return (1, n)
        if n.startswith("SigLIP_"):
            return (2, n)
        if n.startswith("BLIP_"):
            return (3, n)
        return (9, n)

    tail.sort(key=_vision_rank)
    return head + detection_mid + segmentation_mid + tail

def build_detection_table_rows(
    results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """One row per bounding box (YOLO or RT-DETR; RT-DETR may set ``class_name``)."""
    rows: list[dict[str, Any]] = []
    for r in results:
        fn = r.get("Filename", "")
        dets = _parse_detections_list(r.get("Object_Detections"))
        for i, d in enumerate(dets, start=1):
            bbox = d.get("bbox")
            if not isinstance(bbox, (list, tuple)) or len(bbox) < 4:
                x1 = y1 = x2 = y2 = None
            else:
                x1, y1, x2, y2 = (bbox[0], bbox[1], bbox[2], bbox[3])
            cid = d.get("class_id", "")
            try:
                cid_int = int(float(cid)) if cid is not None and cid != "" else -1
            except (TypeError, ValueError):
                cid_int = -1
            raw_label = d.get("class_name")
            if isinstance(raw_label, str) and raw_label.strip():
                sname = raw_label.strip()
            else:
                sname = (
                    yolo_coco_class_name(cid_int)
                    if cid_int >= 0
                    else str(cid)
                )
            rows.append(
                {
                    "Filename": fn,
                    "Tespit_no": i,
                    "Sinif_id": cid,
                    "Sinif_adi": sname,
                    "Guven": d.get("confidence"),
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                }
            )
    return rows

def build_segmentation_long_rows(
    results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Long format: Filename, class key, percentage."""
    rows: list[dict[str, Any]] = []
    pat = re.compile(r"^Class_(\d+)$")
    for r in results:
        fn = r.get("Filename", "")
        pct = r.get("Segmentation_Class_Percentages")
        if not isinstance(pct, dict):
            continue
        for k, v in pct.items():
            m = pat.match(str(k))
            idx = int(m.group(1)) if m else None
            rows.append(
                {
                    "Filename": fn,
                    "Sinif_indeks": idx,
                    "Sinif_anahtar": str(k),
                    "Yuzde": v,
                }
            )
    return rows
