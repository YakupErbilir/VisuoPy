"""
Duplicate detection helpers for HashWorker: streaming MD5/SHA-256 and perceptual hash matching.

Translation strings and filesystem side effects (move/delete) stay in the worker.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, List, Tuple

def compute_md5_sha256_hex(path: Path, chunk_size: int = 65536) -> tuple[str, str]:
    """Read file in chunks; return (md5_hex, sha256_hex)."""
    md5_h = hashlib.md5()
    sha_h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(chunk_size), b""):
            md5_h.update(chunk)
            sha_h.update(chunk)
    return md5_h.hexdigest(), sha_h.hexdigest()

def exact_duplicate_match(
    md5_hex: str,
    sha_hex: str,
    md5_map: dict[str, Path],
    sha_map: dict[str, Path],
) -> tuple[bool, str | None, Path | None]:
    """
    SHA-256 match wins over MD5 (same order as HashWorker).

    Returns ``(is_duplicate, kind, original_path)`` where ``kind`` is ``\"sha256\"`` or ``\"md5\"``.
    """
    if sha_hex in sha_map:
        return True, "sha256", sha_map[sha_hex]
    if md5_hex in md5_map:
        return True, "md5", md5_map[md5_hex]
    return False, None, None

def find_phash_near_duplicate(
    ph: Any,
    phash_entries: List[Tuple[Any, Path]],
    threshold: int,
) -> tuple[bool, Path | None, int | None]:
    """
    ``ph`` is an imagehash hash object (supports ``__sub__`` vs stored hashes).

    Returns ``(matched, original_path, distance)``.
    """
    for existing_ph, existing_path in phash_entries:
        dist = ph - existing_ph
        if dist <= threshold:
            return True, existing_path, int(dist)
    return False, None, None

def phash_similarity_percent(distance: int) -> int:
    """Map Hamming distance to 0–100 similarity (legacy HashWorker formula)."""
    return max(0, 100 - int(distance / 64 * 100))

def register_unique_hashes(
    md5_map: dict[str, Path],
    sha_map: dict[str, Path],
    md5_hex: str,
    sha_hex: str,
    path: Path,
) -> None:
    """Record first-seen file for both digests (FIX #6: both maps updated)."""
    sha_map[sha_hex] = path
    md5_map[md5_hex] = path
