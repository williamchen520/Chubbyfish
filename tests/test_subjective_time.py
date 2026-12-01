import unittest

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.subjective_time import estimate
from chubbyfish.types import EmotionEvent, StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")


class SubjectiveTimeTest(unittest.TestCase):
    def test_negative_wait_feels_longer_than_positive(self):
        negative = estimate(3600, -0.8, 0.8)
        positive = estimate(3600, 0.8, 0.3)
        self.assertGreater(negative["ratio"], positive["ratio"])
        self.assertGreater(negative["subjective_seconds"], positive["subjective_seconds"])

    def test_short_interval_is_just_now(self):
        value = estimate(10, 0.0, 0.2)
        self.assertEqual(value["label"], "just_now")
        self.assertEqual(value["objective_human"], "几乎同时")

    def test_engine_exposes_and_prompts_subjective_time(self):
        engine = PersonalityEngine(CFG, seed=13, audit=False)
        try:
            out = engine.step(StepInput(
                "user_hostility", turn=0,
                events=[EmotionEvent("user_hostility", 1.0)],
                elapsed_seconds=3600.0,
            ))
        finally:
            engine.close()
        self.assertIsNotNone(out.subjective_time)
        self.assertIn("subjective_seconds", out.subjective_time)
        text = render_chat_anchor(out, CFG)
        self.assertIn("主观时间", text)


if __name__ == "__main__":
    unittest.main()
