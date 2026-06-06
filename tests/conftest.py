"""Pytest hooks: `slow` marker for uzun IQE çalışma zamanı testleri."""

from __future__ import annotations

def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "slow: uzun süren veya HF/model indirmesi gerektiren testler",
    )

def pytest_collection_modifyitems(config, items):
    import pytest

    for item in items:
        p = getattr(item, "path", None) or getattr(item, "fspath", None)
        path = str(p) if p is not None else ""
        if "test_image_quality_enhancer_worker_runtime" in path:
            item.add_marker(pytest.mark.slow)
