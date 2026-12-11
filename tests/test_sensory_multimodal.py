import tempfile
import unittest
from pathlib import Path

from chubbyfish import multimodal
from integrations.sensory_multimodal import observations_from_sensory
from service.core import ChubbyService


SENSORY = {
    "schema": "chubbyfish.observation.v1",
    "source": "sensory.fusion",
    "modality": "fusion",
    "started_at": "2026-12-11T19:59:50+08:00",
    "ended_at": "2026-12-11T20:00:00+08:00",
    "confidence": 0.62,
    "consent": "explicit",
    "retention": "ephemeral",
    "untrusted": True,
    "person_claim": {"person_id": "p_1", "confidence": 0.9, "unknown": False},
    "content": {
        "expression": {
            "available": True,
            "confidence": 0.5,
            "smile_hint": 0.62,
            "features": {"eye_blink": 0.2},
        },
        "prosody": {
            "available": True,
            "confidence": 0.4,
            "arousal_hint": 0.55,
            "tension_hint": 0.48,
            "features": {"rate_proxy": 2.5, "energy_mean": 0.12},
        },
        "affect_fusion": {
            "available": True,
            "valence_hint": -0.1,
            "arousal_hint": 0.5,
            "confidence": 0.45,
        },
    },
}


class SensoryMultimodalTest(unittest.TestCase):
    def test_adapter_forwards_only_measurable_fields(self):
        rows = observations_from_sensory(SENSORY)
        channels = {(row["modality"], row["channel"]) for row in rows}
        self.assertIn(("visual", "face_present"), channels)
        self.assertIn(("visual", "smile_hint"), channels)
        self.assertIn(("audio", "speech_rate"), channels)
        self.assertIn(("audio", "tension_hint"), channels)
        self.assertNotIn(("self_report", "temperature_c"), channels)
        self.assertNotIn(("visual", "temperature_c"), channels)


    def test_silent_prosody_is_not_high_arousal(self):
        payload = {
            "modality": "voice",
            "source": "sensory.voice",
            "started_at": "2026-12-11T20:00:00+08:00",
            "ended_at": "2026-12-11T20:00:01+08:00",
            "confidence": 0.2,
            "consent": "explicit",
            "retention": "ephemeral",
            "untrusted": True,
            "content": {"prosody": {
                "available": True,
                "confidence": 0.25,
                "speech_ratio": 0.12,
                "segments": 0,
                "arousal_hint": 1.0,
                "tension_hint": 1.0,
                "features": {"energy_mean": 0.0, "rate_proxy": 0.0},
            }},
        }
        rows = observations_from_sensory(payload)
        self.assertEqual([row for row in rows if row["modality"] == "audio"], [])

    def test_adapter_does_not_invent_absent_modalities(self):
        payload = {"modality": "voice", "content": {}, "confidence": 0.5}
        self.assertEqual(observations_from_sensory(payload), [])

    def test_adapter_fuses_into_appraisal(self):
        rows = observations_from_sensory(SENSORY)
        result = multimodal.fuse(rows)
        self.assertIn("comfort", result["appraisal"])
        self.assertIn("vocal_arousal", result["appraisal"])
        self.assertNotIn("temperature_c", result["self_report"])


    def test_decide_consumes_sensory_observations(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            result = service.decide({
                "session_id": "s1",
                "personality": "mao",
                "text": "今天有点累",
                "observations": [SENSORY],
            })
            self.assertGreater(result["multimodal"].get("sensory_observations", 0), 0)
            self.assertIn("appraisal", result["multimodal"])
            self.assertIn("【感知摘要】", result.get("chat_directive", ""))
            service.store.close()

    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            result = service.perception_sensory({"observation": SENSORY})
            self.assertGreater(result["sensory_observations"], 0)
            self.assertIn("comfort", result["appraisal"])
            service.store.close()


if __name__ == "__main__":
    unittest.main()
