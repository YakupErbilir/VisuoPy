"""YERB Suite FastAPI sidecar package for the next-gen Tauri v2 + React desktop UI."""

from backend_api.job_manager import JobManager, JobRecord
from backend_api.server import create_app

__all__ = ["JobManager", "JobRecord", "create_app"]
