from __future__ import annotations

"""Thin application service for shared config path/model/log helpers."""

from .app_config_service import app_config

def get_config_dir() -> str:
    return app_config().get_config_dir()

def get_profiles_dir() -> str:
    return app_config().get_profiles_dir()

def get_scenarios_dir() -> str:
    return app_config().get_scenarios_dir()

def get_models_dir() -> str:
    return app_config().get_models_dir()

def check_onnx_model() -> str | None:
    return app_config().check_onnx_model()

def check_onnx_classifier_hq() -> str | None:
    return app_config().check_onnx_classifier_hq()

def check_yolo_onnx_path() -> str | None:
    return app_config().check_yolo_onnx_path()

def check_segmentation_onnx_path() -> str | None:
    return app_config().check_segmentation_onnx_path()

def get_logs_dir() -> str:
    return app_config().get_logs_dir()

def get_current_log_path() -> str:
    return app_config().get_current_log_path()

def ensure_user_files() -> tuple[str, str]:
    return app_config().ensure_user_files()
