"""DINOv2 self-supervised visual embeddings for similarity matrices & stimulus clustering."""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any

import numpy as np


def _l2_normalize_rows(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    safe = np.where(norms > 1e-8, norms, 1.0)
    return mat / safe


def analyze_embedding_batch(
    filenames: list[str],
    embeddings: np.ndarray,
    *,
    cluster_threshold: float = 0.78,
) -> dict[str, Any]:
    """Compute cosine similarity matrix, nearest neighbors, and connected clusters."""
    n = len(filenames)
    emb = np.asarray(embeddings, dtype=np.float32)
    if n == 0 or emb.size == 0:
        return {
            "per_image": [],
            "top_pairs": [],
            "cluster_counts": {},
            "matrix": np.zeros((0, 0), dtype=np.float32),
            "cluster_threshold": float(cluster_threshold),
        }
    if emb.ndim == 1:
        emb = emb.reshape(1, -1)
    if emb.shape[0] != n:
        raise ValueError(f"Expected {n} embeddings, got {emb.shape[0]}")

    normed = _l2_normalize_rows(emb)
    sim = np.clip(normed @ normed.T, -1.0, 1.0).astype(np.float32)

    # Union-Find clustering for cosine similarity >= cluster_threshold
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    thr = max(0.0, min(1.0, float(cluster_threshold)))
    pairs: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            score = float(sim[i, j])
            if score >= thr:
                _union(i, j)
            pairs.append(
                {
                    "file_a": filenames[i],
                    "file_b": filenames[j],
                    "similarity": round(score, 4),
                }
            )
    pairs.sort(key=lambda p: p["similarity"], reverse=True)

    # Relabel clusters 1..K ordered by descending cluster size
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(_find(i), []).append(i)
    ordered_roots = sorted(groups.keys(), key=lambda r: (-len(groups[r]), r))
    root_to_cid = {r: idx + 1 for idx, r in enumerate(ordered_roots)}
    cluster_counts = {
        str(root_to_cid[r]): len(groups[r]) for r in ordered_roots
    }

    per_image: list[dict[str, Any]] = []
    for i in range(n):
        cid = root_to_cid[_find(i)]
        if n == 1:
            per_image.append(
                {
                    "nearest_neighbor": "",
                    "nearest_similarity": 1.0,
                    "mean_batch_similarity": 1.0,
                    "cluster_id": cid,
                }
            )
            continue
        row = sim[i].copy()
        row[i] = -2.0
        nn_idx = int(np.argmax(row))
        nn_sim = float(sim[i, nn_idx])
        others_mean = float((np.sum(sim[i]) - sim[i, i]) / max(1, n - 1))
        per_image.append(
            {
                "nearest_neighbor": filenames[nn_idx],
                "nearest_similarity": round(nn_sim, 4),
                "mean_batch_similarity": round(others_mean, 4),
                "cluster_id": cid,
            }
        )

    return {
        "per_image": per_image,
        "top_pairs": pairs[:15],
        "cluster_counts": cluster_counts,
        "matrix": sim,
        "cluster_threshold": round(thr, 3),
    }


def write_similarity_matrix_csv(
    out_dir: Path,
    filenames: list[str],
    sim_matrix: np.ndarray,
    *,
    embeddings: np.ndarray | None = None,
) -> Path:
    """Persist DINOv2 cosine similarity matrix CSV and optional raw embeddings NPZ."""
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "dinov2_similarity_matrix.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Filename"] + list(filenames))
        for i, name in enumerate(filenames):
            row_vals = [f"{float(v):.4f}" for v in sim_matrix[i]]
            writer.writerow([name] + row_vals)
    if embeddings is not None:
        npz_path = out_dir / "dinov2_embeddings.npz"
        np.savez_compressed(
            npz_path,
            filenames=np.array(filenames, dtype=object),
            embeddings=np.asarray(embeddings, dtype=np.float32),
        )
    return csv_path


class Dinov2Embedder:
    """Self-supervised visual representation extractor using Meta DINOv2 (Apache-2.0)."""

    def __init__(self, model_id: str, device: str) -> None:
        from transformers import AutoImageProcessor, Dinov2Model

        from utils.hf_offline_first import transformers_from_pretrained

        self._device = device
        self._processor: Any = transformers_from_pretrained(
            AutoImageProcessor,
            model_id,
            component_label="Dinov2Processor",
        )
        self._model: Any = transformers_from_pretrained(
            Dinov2Model,
            model_id,
            component_label="Dinov2Model",
        )
        self._model.to(device)
        self._model.eval()
        logging.getLogger("visuopy.hf").info(
            "Vision model runtime: kind=dinov2 model=%s torch_device=%s",
            model_id,
            device,
        )

    def embed(self, pil_rgb: Any) -> np.ndarray:
        """Return an L2-normalized 1D float32 CLS embedding for ``pil_rgb``."""
        import torch

        rgb = pil_rgb.convert("RGB")
        inputs = self._processor(images=rgb, return_tensors="pt")
        inputs = {k: v.to(self._device) for k, v in inputs.items()}
        with torch.inference_mode():
            out = self._model(**inputs)
            cls_vec = out.last_hidden_state[:, 0, :]
            cls_vec = torch.nn.functional.normalize(cls_vec, p=2, dim=-1)
        return cls_vec[0].detach().float().cpu().numpy().astype(np.float32)
