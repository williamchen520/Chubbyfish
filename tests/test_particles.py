import tempfile
import unittest
from pathlib import Path

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.particles import StateParticleFilter
from chubbyfish.types import StepInput

BASE = contracts_dir()
CFG = load_config(BASE / "personalities" / "chubby_ab.json")
STATES = {"trust": 0.5, "rapport": 0.3, "patience": 0.6,
          "fatigue": 0.2, "safety": 0.7, "engagement": 0.6}


class ParticleTest(unittest.TestCase):
    def test_mean_tracks_target(self):
        pf = StateParticleFilter(STATES, {"count": 128}, seed=1)
        for _ in range(10):
            out = pf.update({"safety": 0.2, "trust": 0.3, **{k: v for k, v in STATES.items() if k not in ("safety", "trust")}})
        self.assertAlmostEqual(out["states"]["safety"]["mean"], 0.2, delta=0.1)
        self.assertLess(out["states"]["safety"]["std"], 0.2)
        self.assertGreater(out["ess"], 0)
        self.assertLessEqual(out["ess"], 128)

    def test_export_restore(self):
        pf = StateParticleFilter(STATES, {"count": 32}, seed=2)
        pf.update(STATES)
        state = pf.export_state()
        other = StateParticleFilter(STATES, {"count": 32}, seed=3)
        other.restore_state(state)
        self.assertEqual(other.export_state()["count"], 32)

    def test_engine_audits_particles_without_changing_behavior(self):
        cfg_on = load_config(BASE / "personalities" / "chubby_ab.json")
        cfg_off = load_config(BASE / "personalities" / "chubby_ab.json")
        cfg_on.raw["uncertainty"]["particles"]["enabled"] = True
        cfg_off.raw["uncertainty"]["particles"]["enabled"] = False
        with PersonalityEngine(cfg_on, seed=11, audit=False) as on:
            first = on.step(StepInput("casual_chat", turn=0))
            state = on.export_state()
        with PersonalityEngine(cfg_off, seed=11, audit=False) as off:
            second = off.step(StepInput("casual_chat", turn=0))
        self.assertEqual(first.behavior, second.behavior)
        self.assertIn("particles", first.uncertainty)
        self.assertIsNotNone(state["state_particles"])

    def test_audit_contains_particles(self):
        from chubbyfish.audit import AuditLogger

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            with PersonalityEngine(CFG, seed=4, audit_path=path) as engine:
                engine.step(StepInput("casual_chat", turn=0))
            row = AuditLogger.read(path)[0]
            self.assertIn("particles", row["uncertainty"])
            self.assertIn("ess", row["uncertainty"]["particles"])


if __name__ == "__main__":
    unittest.main()
