"""Event bus payload schema tests for settings.updated."""

from __future__ import annotations

import unittest

from infrastructure.events import event_bus, settings_updated_payload

class TestSettingsUpdatedPayload(unittest.TestCase):
    def test_builds_schema_with_source_keys_values(self) -> None:
        payload = settings_updated_payload(
            ["animations", "motion_profile"],
            {"animations": True, "motion_profile": "fast"},
            source="settings_panel",
        )
        self.assertEqual(payload["source"], "settings_panel")
        self.assertEqual(payload["keys"], ["animations", "motion_profile"])
        self.assertEqual(payload["values"]["animations"], True)
        self.assertEqual(payload["values"]["motion_profile"], "fast")

    def test_normalizes_non_string_keys(self) -> None:
        payload = settings_updated_payload(
            [1, "ui_density_idx"],  # type: ignore[list-item]
            {2: 10, "ui_density_idx": 1},  # type: ignore[dict-item]
            source=999,  # type: ignore[arg-type]
        )
        self.assertEqual(payload["source"], "999")
        self.assertEqual(payload["keys"], ["1", "ui_density_idx"])
        self.assertIn("2", payload["values"])
        self.assertEqual(payload["values"]["2"], 10)

class TestSettingsUpdatedEventDelivery(unittest.TestCase):
    def test_publish_delivers_expected_schema(self) -> None:
        received: list[dict] = []

        def _on_settings_updated(event) -> None:
            received.append(event.payload)

        event_bus.subscribe("settings.updated", _on_settings_updated)
        try:
            event_bus.publish(
                "settings.updated",
                settings_updated_payload(
                    ["ui_scale_idx"],
                    {"ui_scale_idx": 3},
                    source="settings_panel",
                ),
            )
        finally:
            event_bus.unsubscribe("settings.updated", _on_settings_updated)

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["source"], "settings_panel")
        self.assertEqual(received[0]["keys"], ["ui_scale_idx"])
        self.assertEqual(received[0]["values"]["ui_scale_idx"], 3)

if __name__ == "__main__":
    unittest.main()
