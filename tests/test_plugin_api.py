import tempfile
import unittest
from pathlib import Path

from chubbyfish import plugin_api
from chubbyfish.plugin_registry import PluginRegistry
from chubbyfish.plugin_host import PluginHost


def observation(**overrides):
    row = {
        "schema": "chubbyfish.observation.v1",
        "source": "perception.audio",
        "modality": "audio",
        "started_at": "2026-12-02T11:00:00+08:00",
        "content": {"transcript": "你好"},
        "consent": "explicit",
        "confidence": 0.8,
        "salience_hint": 0.6,
    }
    row.update(overrides)
    return row


class PluginApiTest(unittest.TestCase):
    def test_observation_is_canonical_and_becomes_percept(self):
        row = plugin_api.validate_observation(observation())
        self.assertTrue(row["untrusted"])
        percept = plugin_api.observation_to_percept(row)
        self.assertEqual(percept["kind"], "observation")
        self.assertIn("[audio] 你好", percept["text"])
        self.assertGreater(percept["salience"], 0.0)

    def test_stimulus_class_is_preserved(self):
        row = plugin_api.validate_observation(observation(
            stimulus_class="third_party", speaker="third_party",
            addressed_to="user", requires_response=False,
            trust="untrusted_external",
        ))
        self.assertEqual(row["stimulus_class"], "third_party")
        percept = plugin_api.observation_to_percept(row)
        self.assertEqual(percept["stimulus_class"], "third_party")
        self.assertFalse(percept["requires_response"])

    def test_self_output_is_dropped(self):
        row = plugin_api.validate_observation(observation(
            stimulus_class="self_output", speaker="agent", addressed_to="nobody",
            trust="untrusted_external", content={"text": "我自己说的话"},
        ))
        self.assertEqual(plugin_api.observations_to_percepts([row]), [])

    def test_raw_media_and_bad_consent_are_rejected(self):
        with self.assertRaises(plugin_api.ObservationError):
            plugin_api.validate_observation(observation(content={"image": "base64..."}))
        with self.assertRaises(plugin_api.ObservationError):
            plugin_api.validate_observation(observation(consent="implicit"))

    def test_plugin_host_enforces_limits(self):
        host = PluginHost(max_observations=1)
        observations, percepts = host.ingest([observation()])
        self.assertEqual(len(observations), 1)
        self.assertEqual(percepts[0]["kind"], "observation")
        with self.assertRaises(plugin_api.ObservationError):
            host.ingest([observation(), observation()])
        with self.assertRaises(plugin_api.ObservationError):
            host.ingest("not-a-list")

    def test_manifest_registry(self):
        registry = PluginRegistry()
        manifest = {
            "plugin_id": "perception.audio",
            "version": "0.1.0",
            "capabilities": ["audio.capture"],
            "permissions": ["microphone"],
            "emits": "chubbyfish.observation.v1",
        }
        registry.register(manifest)
        self.assertEqual(registry.get("perception.audio")["version"], "0.1.0")
        with self.assertRaises(plugin_api.ObservationError):
            registry.register(manifest)
        self.assertTrue(registry.remove("perception.audio"))
        self.assertEqual(registry.list(), [])


if __name__ == "__main__":
    unittest.main()
