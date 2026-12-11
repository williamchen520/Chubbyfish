import tempfile
import unittest
from pathlib import Path

from chubbyfish import multimodal
from service.core import ChubbyService


class MultimodalTest(unittest.TestCase):
    def test_unknown_modality_rejected(self):
        with self.assertRaises(ValueError):
            multimodal.normalize({"modality": "thermal", "channel": "skin_temp", "value": 34})

    def test_visual_warmth_is_not_temperature(self):
        result = multimodal.fuse([
            {"modality": "visual", "channel": "light_cct_k", "value": 2700},
            {"modality": "audio", "channel": "noise_db", "value": 35},
        ])
        self.assertGreater(result["appraisal"]["visual_warmth"], 0.8)
        self.assertNotIn("temperature_c", result["appraisal"])
        self.assertEqual(result["self_report"], {})

    def test_warm_quiet_slow_is_comfortable(self):
        result = multimodal.fuse([
            {"modality": "visual", "channel": "light_cct_k", "value": 2700},
            {"modality": "visual", "channel": "illuminance_lux", "value": 300},
            {"modality": "audio", "channel": "noise_db", "value": 35},
            {"modality": "audio", "channel": "speech_rate", "value": 2.5},
        ])
        self.assertGreater(result["appraisal"]["comfort"], 0.6)
        self.assertLess(result["appraisal"]["overload"], 0.5)

    def test_noisy_fast_is_overloaded(self):
        result = multimodal.fuse([
            {"modality": "audio", "channel": "noise_db", "value": 75},
            {"modality": "audio", "channel": "speech_rate", "value": 8},
            {"modality": "visual", "channel": "motion", "value": 0.9},
        ])
        self.assertGreater(result["appraisal"]["overload"], 0.6)
        self.assertLess(result["appraisal"]["comfort"], 0.6)

    def test_self_report_overrides_and_stays_explicit(self):
        result = multimodal.fuse([
            {"modality": "visual", "channel": "light_cct_k", "value": 6500},
            {"modality": "self_report", "channel": "temperature_c", "value": 30},
            {"modality": "self_report", "channel": "comfort", "value": 0.1},
        ])
        self.assertEqual(result["self_report"]["temperature_c"], 30.0)
        self.assertLess(result["appraisal"]["comfort"], 0.5)
        self.assertNotIn("temperature_c", result["appraisal"])

    def test_empty_is_empty(self):
        result = multimodal.fuse([])
        self.assertEqual(result["appraisal"], {})
        self.assertEqual(result["summary"], "")

    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            result = service.perception_fuse({
                "observations": [
                    {"modality": "visual", "channel": "light_cct_k", "value": 2700},
                    {"modality": "audio", "channel": "noise_db", "value": 35},
                ],
            })
            self.assertIn("visual_warmth", result["appraisal"])
            service.store.close()


if __name__ == "__main__":
    unittest.main()
