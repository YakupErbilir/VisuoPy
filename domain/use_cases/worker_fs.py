"""Small path helpers shared by workers (no Qt)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Hash / editor / analyzer tarafıyla hizalı görsel uzantıları
SUPPORTED_IMAGE_EXTENSIONS: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
)

def safe_temp_path(filename: str) -> str:
    """Platform-bağımsız geçici dizinde dosya yolu."""
    return os.path.join(tempfile.gettempdir(), filename)

def list_supported_image_files(folder: Path) -> list[Path]:
    """Klasördeki desteklenen uzantılı, gizli olmayan dosyaları sıralı döndürür."""
    if not folder.is_dir():
        return []
    allowed = {e.lower() for e in SUPPORTED_IMAGE_EXTENSIONS}
    return sorted(
        f
        for f in folder.iterdir()
        if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in allowed
    )

def analysis_image_paths(root: Path, *, folder_mode: bool) -> list[Path]:
    """
    Paths for ``AnalysisWorker``: single file or shallow folder scan.

    **Folder mode:** ``list_supported_image_files`` ile aynı kural (desteklenen uzantı,
    ``.`` ile başlamayan dosya adları), sıralı. Senaryo / hash / diğer işçilerle tutarlı.
    Klasör değilse ``[]``.
    """
    if not folder_mode:
        allowed = {e.lower() for e in SUPPORTED_IMAGE_EXTENSIONS}
        if root.is_file() and root.suffix.lower() in allowed:
            return [root]
        return []
    return list_supported_image_files(root)
