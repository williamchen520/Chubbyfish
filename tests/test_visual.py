import tempfile
import unittest
from pathlib import Path

from chubbyfish import visual
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput

BASE = contracts_dir()
CFG = load_config(BASE / "personalities" / "chubby_ab.json")


class VisualTest(unittest.TestCase):
    def test_eight_postures_have_mapping(self):
        expected = {
            "deliberate": "focus", "terse": "neutral", "probe": "curious",
            "soothe": "gentle", "banter": "smile", "tool_report": "working",
            "set_boundary": "serious", "handoff": "apologetic",
        }
        for behavior, expression in expected.items():
            out = visual.build(behavior, [behavior])
            self.assertEqual(out["expression"], expression)
            self.assertEqual(out["queue"][0]["behavior"], behavior)

    def test_emotion_modulates_expression(self):
        out = visual.build("banter", ["banter"], appraisal={"emotions": {"sadness": 0.8}})
        self.assertEqual(out["expression"], "gentle")

    def test_regulation_reduces_visual_intensity(self):
        affect = {"valence": -0.5, "arousal": 0.8}
        appraisal = {"emotions": {"anger": 0.8}}
        plain = visual.build("set_boundary", ["set_boundary"], affect, {}, "normal", appraisal)
        regulated = visual.build(
            "set_boundary", ["set_boundary"], affect, {}, "normal", appraisal,
            regulation={
                "strategy": "suppression",
                "episodes": [{
                    "name": "anger", "felt_intensity": 0.8, "expressed_intensity": 0.24,
                }],
            },
        )
        self.assertLess(regulated["intensity"], plain["intensity"])
        self.assertEqual(regulated["source"]["regulation"], "suppression")
        self.assertLess(regulated["source"]["regulation_ratio"], 1.0)

    def test_two_act_sequence_has_delay(self):
        out = visual.build("set_boundary", ["set_boundary", "soothe"])
        self.assertEqual(len(out["queue"]), 2)
        self.assertEqual(out["queue"][0]["at_ms"], 0)
        self.assertGreater(out["queue"][1]["at_ms"], 0)
        self.assertEqual(out["priority"], 4)

    def test_disabled_returns_none(self):
        self.assertIsNone(visual.build("banter", ["banter"], cfg={"enabled": False}))

    def test_engine_audits_visual(self):
        from chubbyfish.audit import AuditLogger

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            with PersonalityEngine(CFG, seed=3, audit_path=path) as engine:
                out = engine.step(StepInput("casual_chat", turn=0))
            self.assertIsNotNone(out.visual)
            self.assertIn("expression", out.visual)
            self.assertIn("visual", AuditLogger.read(path)[0])


if __name__ == "__main__":
    unittest.main()
