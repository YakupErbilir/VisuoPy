from __future__ import annotations

from typing import Any

"""
Application-layer entry for persisted JSON configuration and profiles.

Delegates to `utils.config_manager.ConfigManager` (singleton) and module-level
path helpers (`get_config_dir`, `get_profiles_dir`, `get_scenarios_dir`,
`get_models_dir`, `check_onnx_model`, `get_logs_dir`, `ensure_user_files`).
The latter match on-disk layout; use them for UI labels and backup paths.
New code should prefer `app_config()` over importing `utils.config_manager` directly
so persistence can be swapped or wrapped in tests without touching every entry point.

**Tests:** ``set_app_config_instance(None)`` clears the cached facade; construct
``AppConfigService(impl=mock)`` and pass it to ``set_app_config_instance`` to inject
a fake ``ConfigManager``-shaped object.

**Presentation import rule:** ``panels/``, ``yerb_suite.py``, ``nav_rail.py`` should call
``app_config()`` for persistence — not ``from utils.config_manager import ConfigManager``.
See ``docs/ARCHITECTURE_BOUNDARIES.md`` — *Application persistence & config (strategy)*.
"""

class AppConfigService:
    __slots__ = ("_impl",)

    def __init__(self, impl: Any | None = None) -> None:
        if impl is None:
            from utils.config_manager import ConfigManager

            self._impl = ConfigManager()
        else:
            self._impl = impl

    def __getattr__(self, name: str) -> Any:
        return getattr(self._impl, name)

    # Module-level helpers from `utils.config_manager` — authoritative paths (ConfigManager instance fields may be unset).
    def get_config_dir(self) -> str:
        from utils.config_manager import get_config_dir as _fn

        return _fn()

    def get_profiles_dir(self) -> str:
        from utils.config_manager import get_profiles_dir as _fn

        return _fn()

    def get_scenarios_dir(self) -> str:
        from utils.config_manager import get_scenarios_dir as _fn

        return _fn()

    def get_models_dir(self) -> str:
        from utils.config_manager import get_models_dir as _get_models_dir

        return _get_models_dir()

    def check_onnx_model(self, model_name: str | None = None) -> str | None:
        from utils.config_manager import check_onnx_model as _check_onnx_model

        return _check_onnx_model(model_name)

    def check_onnx_classifier_hq(
        self,
        model_name: str | None = None,
        *,
        prefer_accurate: bool | None = None,
    ) -> str | None:
        from utils.config_manager import check_onnx_classifier_hq as _hq

        return _hq(model_name, prefer_accurate=prefer_accurate)

    def check_yolo_onnx_path(
        self,
        model_name: str | None = None,
        *,
        prefer_accurate: bool | None = None,
    ) -> str | None:
        from utils.config_manager import check_yolo_onnx_path as _fn

        return _fn(model_name, prefer_accurate=prefer_accurate)

    def check_segmentation_onnx_path(
        self,
        model_name: str | None = None,
        *,
        prefer_accurate: bool | None = None,
    ) -> str | None:
        from utils.config_manager import check_segmentation_onnx_path as _fn

        return _fn(model_name, prefer_accurate=prefer_accurate)

    def get_logs_dir(self) -> str:
        from utils.config_manager import get_logs_dir as _get_logs_dir

        return _get_logs_dir()

    def ensure_user_files(self) -> tuple[str, str]:
        from utils.config_manager import ensure_user_files as _ensure

        return _ensure()

_svc: AppConfigService | None = None

def app_config() -> AppConfigService:
    global _svc
    if _svc is None:
        _svc = AppConfigService()
    return _svc

def set_app_config_instance(service: AppConfigService | None) -> None:
    """Replace the cached ``app_config()`` singleton (``None`` = clear). For tests."""
    global _svc
    _svc = service
