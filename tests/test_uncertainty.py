import unittest

from chubbyfish import uncertainty
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class UncertaintyTest(unittest.TestCase):
    def test_default_states_prefer_normal(self):
        info = uncertainty.analyze({"safety": 0.7, "trust": 0.5, "rapport": 0.0,
                                    "fatigue": 0.2, "engagement": 0.6}, "normal")
        self.assertEqual(info["top_mode"], "normal")

    def test_defensive_when_safety_and_trust_low(self):
        info = uncertainty.analyze({"safety": 0.1, "trust": 0.2, "rapport": 0.0,
                                    "fatigue": 0.2, "engagement": 0.5}, "normal")
        self.assertEqual(info["top_mode"], "defensive")
        self.assertAlmostEqual(sum(info["mode_probs"].values()), 1.0, places=3)

    def test_warm_when_rapport_high(self):
        info = uncertainty.analyze({"safety": 0.8, "trust": 0.8, "rapport": 0.9,
                                    "fatigue": 0.1, "engagement": 0.8}, "normal")
        self.assertEqual(info["top_mode"], "warm")

    def test_withdrawn_when_fatigue_high(self):
        info = uncertainty.analyze({"safety": 0.7, "trust": 0.5, "rapport": 0.0,
                                    "fatigue": 0.9, "engagement": 0.1}, "normal")
        self.assertEqual(info["top_mode"], "withdrawn")
        self.assertGreater(info["entropy"], 0.0)

    def test_engine_audits_without_changing_hard_mode(self):
        from chubbyfish.audit import AuditLogger
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            with PersonalityEngine(CFG, seed=9, audit_path=path) as engine:
                out = engine.step(StepInput("casual_chat", turn=0))
            self.assertTrue(out.uncertainty)
            self.assertIn(out.mode, out.uncertainty["mode_probs"])
            row = AuditLogger.read(path)[0]
            self.assertIn("uncertainty", row)
            self.assertEqual(row["uncertainty"]["mode_hard"], out.mode)

    def test_soft_mix_is_observation_only(self):
        cfg_on = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
        cfg_off = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
        cfg_on.raw["uncertainty"]["soft_mix"] = True
        cfg_off.raw["uncertainty"]["soft_mix"] = False
        with PersonalityEngine(cfg_on, seed=11, audit=False) as on:
            a = on.step(StepInput("casual_chat", turn=0))
        with PersonalityEngine(cfg_off, seed=11, audit=False) as off:
            b = off.step(StepInput("casual_chat", turn=0))
        self.assertEqual(a.behavior, b.behavior)
        self.assertIsNotNone(a.soft_mix)
        self.assertIsNone(b.soft_mix)
        self.assertAlmostEqual(sum(a.soft_mix["probs"]), 1.0, places=3)


if __name__ == "__main__":
    unittest.main()
