import unittest

from chubbyfish.appraisal import appraise, sequence_for
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import EmotionEvent, StepInput

CFG_AB = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class AppraisalTest(unittest.TestCase):
    def test_hostility_produces_anger_and_boundary_tendency(self):
        result = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            {"explicit": -1.0, "text": -0.8},
            {"trust": 0.6, "rapport": 0.3, "patience": 0.7, "fatigue": 0.2, "safety": 0.6, "engagement": 0.6},
            {"empathy": 0.8, "tact": 0.7},
            "user_hostility",
        )
        self.assertGreater(result.emotions["anger"], 0.0)
        self.assertGreater(result.tendency.get("set_boundary", 0.0), 0.0)
        self.assertGreater(result.norm_violation, 0.0)

    def test_praise_produces_joy_and_banter_tendency(self):
        result = appraise(
            [EmotionEvent("user_praise", 1.0)],
            {"explicit": 1.0},
            {"trust": 0.6, "rapport": 0.5, "patience": 0.7, "fatigue": 0.1, "safety": 0.8, "engagement": 0.7},
            {"empathy": 0.8},
            "user_praise",
        )
        self.assertGreater(result.emotions["joy"], 0.0)
        self.assertGreater(result.tendency.get("banter", 0.0), 0.0)

    def test_two_act_sequence_boundary_then_soothe(self):
        result = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            {"explicit": -1.0},
            {"trust": 0.5, "rapport": 0.3, "patience": 0.6, "fatigue": 0.2, "safety": 0.6, "engagement": 0.6},
            {"empathy": 0.8},
            "user_hostility",
        )
        sequence = sequence_for("set_boundary", result, {"rapport": 0.3}, {"empathy": 0.8})
        self.assertEqual(sequence, ["set_boundary", "soothe"])

    def test_engine_audits_appraisal_and_sequence(self):
        engine = PersonalityEngine(CFG_AB, seed=7, audit=False)
        try:
            out = engine.step(StepInput(
                "user_hostility",
                turn=0,
                events=[EmotionEvent("user_hostility", 1.0)],
                feedback={"explicit": -1.0, "text": -0.8},
            ))
            self.assertIn("anger", out.appraisal["emotions"])
            self.assertTrue(out.sequence)
            self.assertEqual(out.sequence[0], out.behavior)
        finally:
            engine.close()


if __name__ == "__main__":
    unittest.main()
