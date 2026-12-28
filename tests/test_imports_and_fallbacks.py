"""Tests for optional dependency fallbacks, shims, IDE configs, and static imports."""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from domain.use_cases.image_quality_enhancer.providers.basicsr_iqe_loaders import (
    ensure_basicsr_torchvision_shim,
    import_restormer_class,
    import_swinir_class,
)
from domain.use_cases.image_quality_enhancer.providers.pft_sr_provider import (
    PftSrProvider,
)
from domain.use_cases.image_quality_enhancer.providers.pft_sr_provider import (
    build_spec as build_pft_spec,
)
from domain.use_cases.image_quality_enhancer.providers.scunet_provider import (
    ScuNetProvider,
)
from domain.use_cases.image_quality_enhancer.providers.scunet_provider import (
    build_spec as build_scu_spec,
)
from utils.torchvision_basicsr_shim import (
    register_torchvision_basicsr_shim,
)


class TestImportsAndFallbacks(unittest.TestCase):
    def test_torchvision_basicsr_shim_and_optional_iqe_loaders(self) -> None:
        register_torchvision_basicsr_shim()
        mod = sys.modules.get("torchvision.transforms.functional_tensor")
        self.assertIsNotNone(mod)
        self.assertTrue(callable(getattr(mod, "rgb_to_grayscale", None)))

        ensure_basicsr_torchvision_shim()
        has_basicsr = importlib.util.find_spec("basicsr") is not None
        if not has_basicsr:
            self.assertIsNone(import_restormer_class())
            self.assertIsNone(import_swinir_class())

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pft = PftSrProvider(build_pft_spec("pft_sr_x2"), tmp)
            self.assertIsNone(pft._load_native_model(2))
            scu = ScuNetProvider(build_scu_spec("scunet_color_real_gan"), tmp)
            self.assertIsNone(scu._build_torch_bundle())

    def test_ide_and_pyright_config_files_are_valid(self) -> None:
        pyright_cfg = _REPO_ROOT / "pyrightconfig.json"
        vscode_cfg = _REPO_ROOT / ".vscode" / "settings.json"
        self.assertTrue(pyright_cfg.is_file(), "pyrightconfig.json missing")
        self.assertTrue(vscode_cfg.is_file(), ".vscode/settings.json missing")

        pr_data = json.loads(pyright_cfg.read_text(encoding="utf-8"))
        vs_data = json.loads(vscode_cfg.read_text(encoding="utf-8"))
        self.assertIn(".", pr_data.get("extraPaths", []))
        self.assertIn(".", vs_data.get("python.analysis.extraPaths", []))

    @staticmethod
    def _can_resolve_module(
        full_mod: str, repo_root: Path, spec_cache: dict[str, bool]
    ) -> bool:
        if full_mod in spec_cache:
            return spec_cache[full_mod]
        parts = [p for p in full_mod.split(".") if p]
        if not parts:
            return True

        top = parts[0]
        if (repo_root / top).is_dir() or (repo_root / f"{top}.py").is_file():
            target = repo_root.joinpath(*parts)
            ok = (
                target.with_suffix(".py").is_file()
                or (target / "__init__.py").is_file()
                or target.is_dir()
            )
            spec_cache[full_mod] = ok
            return ok

        if top in spec_cache:
            ok = spec_cache[top]
        else:
            try:
                ok = importlib.util.find_spec(top) is not None
            except (ImportError, ValueError, OSError):
                ok = False
            spec_cache[top] = ok
        spec_cache[full_mod] = ok
        return ok

    def test_no_unresolved_static_imports_across_repo(self) -> None:
        exclude = {
            ".git",
            "__pycache__",
            ".venv",
            "venv",
            "build",
            "dist",
            "graphify-out",
            ".vscode",
            ".ruff_cache",
            ".pytest_cache",
            ".tmp_appdata",
            "ui",
            "node_modules",
        }
        py_files: list[Path] = []
        for root, dirs, files in os.walk(_REPO_ROOT):
            dirs[:] = [d for d in dirs if d not in exclude]
            for name in files:
                if name.endswith(".py"):
                    py_files.append(Path(root) / name)

        self.assertGreater(len(py_files), 40)
        spec_cache: dict[str, bool] = {}
        unresolved: list[tuple[str, int, str]] = []
        for path in sorted(py_files):
            rel = path.relative_to(_REPO_ROOT)
            pkg_parts = list(rel.parts[:-1])
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if not self._can_resolve_module(alias.name, _REPO_ROOT, spec_cache):
                            unresolved.append((str(rel), node.lineno, alias.name))
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    if node.level > 0:
                        if node.level <= len(pkg_parts) + 1:
                            base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                        else:
                            base = []
                        full_mod = ".".join(base + ([mod] if mod else []))
                    else:
                        full_mod = mod
                    if full_mod and not self._can_resolve_module(full_mod, _REPO_ROOT, spec_cache):
                        unresolved.append((str(rel), node.lineno, f"from {full_mod}"))

        self.assertEqual(unresolved, [], f"Unresolved module specs: {unresolved}")


if __name__ == "__main__":
    unittest.main()
