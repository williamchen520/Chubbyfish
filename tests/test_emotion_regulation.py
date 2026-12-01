import unittest

from chubbyfish import emotion
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import EmotionEvent, StepInput

CFG = load_config(contracts_dir() / "personalities" / "mao.json")


class EmotionRegulationTest(unittest.TestCase):
    def test_discrete_emotion_has_object_and_cause(self):
        episodes = emotion.derive(
            {"anger": 0.7},
            scenario="user_hostility",
            events=[EmotionEvent("user_hostility", 1.0)],
        )
        anger = [row for row in episodes if row["name"] == "anger"][0]
        self.assertEqual(anger["object"], "user")
        self.assertEqual(anger["cause"], "user_hostility")
        self.assertEqual(anger["action_tendency"], "set_boundary")

    def test_suppression_reduces_expression_not_feeling(self):
        episodes = emotion.derive({"anger": 0.8}, scenario="user_hostility")
        result = emotion.regulate(episodes, "suppression")
        anger = result["episodes"][0]
        self.assertAlmostEqual(anger["felt_intensity"], 0.8, places=4)
        self.assertLess(anger["expressed_intensity"], anger["felt_intensity"])
        self.assertGreater(result["cost"]["tension"], 0)

    def test_emotion_reaches_prompt(self):
        engine = PersonalityEngine(CFG, seed=6, audit=False)
        try:
            out = engine.step(StepInput(
                "user_hostility", turn=0,
                events=[EmotionEvent("user_hostility", 1.0)],
                regulation="reappraisal",
                body_state={"energy": 0.8, "sleep_debt": 0.2, "tension": 0.2},
                elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        self.assertIsNotNone(out.emotion_regulation)
        text = render_chat_anchor(out, CFG)
        self.assertIn("【情绪】", text)
        self.assertIn("调节方式：reappraisal", text)


if __name__ == "__main__":
    unittest.main()
