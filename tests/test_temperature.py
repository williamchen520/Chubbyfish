import tempfile
import unittest
from pathlib import Path

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.temperature import suggest_temperature
from chubbyfish.types import StepInput

BASE = contracts_dir()
CFG = load_config(BASE / "personalities" / "chubby_ab.json")


class TemperatureScheduleTest(unittest.TestCase):
    def test_fatigue_and_low_safety_lower_it(self):
        stressed = suggest_temperature(1.0, {"fatigue": 1.0, "safety": 0.0, "engagement": 0.0}, CFG)
        self.assertAlmostEqual(stressed, 0.6, places=4)

    def test_engagement_raises_it(self):
        engaged = suggest_temperature(1.0, {"fatigue": 0.0, "safety": 1.0, "engagement": 1.0}, CFG)
        self.assertAlmostEqual(engaged, 1.1, places=4)

    def test_disabled_returns_base(self):
        cfg = load_config(BASE / "personalities" / "chubby_calm.json")
        cfg.raw["temperature_schedule"] = {"enabled": False}
        value = suggest_temperature(0.8, {"fatigue": 1.0, "safety": 0.0, "engagement": 0.0}, cfg)
        self.assertEqual(value, 0.8)

    def test_uncertainty_lowers_suggested_but_not_actual(self):
        states = {"fatigue": 0.0, "safety": 1.0, "engagement": 0.0}
        certain = suggest_temperature(1.0, states, CFG, entropy=0.0)
        uncertain = suggest_temperature(1.0, states, CFG, entropy=1.0)
        self.assertLess(uncertain, certain)

    def test_engine_keeps_actual_temperature(self):
        with PersonalityEngine(CFG, seed=2, audit=False) as engine:
            out = engine.step(StepInput("casual_chat", turn=0))
        self.assertEqual(out.temperature, 1.0)
        self.assertIsNotNone(out.temperature_suggested)
        self.assertLess(out.temperature_suggested, 1.05)


if __name__ == "__main__":
    unittest.main()
