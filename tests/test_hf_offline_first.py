"""Tests for Hugging Face offline-first helpers."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from utils.hf_offline_first import (
    should_retry_hf_online,
    snapshot_download_offline_first,
    transformers_from_pretrained,
)

class TestShouldRetryHfOnline(unittest.TestCase):
    def test_message_heuristic_cache_miss(self):
        self.assertTrue(
            should_retry_hf_online(
                RuntimeError("Cannot find the requested files in the disk cache")
            )
        )

    def test_auth_like_not_retried(self):
        self.assertFalse(
            should_retry_hf_online(
                RuntimeError("401 Client Error: Unauthorized for url")
            )
        )

class TestTransformersFromPretrained(unittest.TestCase):
    def test_local_hit_single_call(self):
        mock_cls = MagicMock()
        mock_cls.from_pretrained.return_value = object()

        out = transformers_from_pretrained(
            mock_cls, "org/model", component_label="test"
        )
        self.assertIsNotNone(out)
        mock_cls.from_pretrained.assert_called_once()
        kw = mock_cls.from_pretrained.call_args[1]
        self.assertTrue(kw.get("local_files_only"))

    def test_local_miss_then_online(self):
        mock_cls = MagicMock()
        ok = object()

        def _side_effect(path, **kw):
            if kw.get("local_files_only"):
                try:
                    from huggingface_hub.errors import LocalEntryNotFound

                    raise LocalEntryNotFound("missing")
                except ImportError:
                    raise OSError(2, "missing")
            return ok

        mock_cls.from_pretrained.side_effect = _side_effect

        out = transformers_from_pretrained(mock_cls, "x/y", component_label="t")
        self.assertIs(ok, out)
        self.assertEqual(mock_cls.from_pretrained.call_count, 2)

class TestSnapshotDownloadOfflineFirst(unittest.TestCase):
    def test_local_then_online_on_miss(self):
        calls: list[bool | None] = []

        def fake_snapshot(**kw):
            lo = kw.get("local_files_only")
            calls.append(lo if lo is None else bool(lo))
            if kw.get("local_files_only"):
                try:
                    from huggingface_hub.errors import LocalEntryNotFound

                    raise LocalEntryNotFound("no")
                except ImportError:
                    raise OSError(2, "no such file")
            return "/cached/snap"

        with patch("huggingface_hub.snapshot_download", side_effect=fake_snapshot):
            p = snapshot_download_offline_first(
                "a/b", cache_dir=Path("/tmp/hf"), component_label="ut"
            )
        self.assertEqual(p, "/cached/snap")
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0])
        self.assertIsNone(calls[1])

if __name__ == "__main__":
    unittest.main()
