import tempfile
import unittest
from pathlib import Path

from chubbyfish import goal
from chubbyfish.appraisal import appraise
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.prompting import render_chat_anchor
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class GoalTest(unittest.TestCase):
    def test_scenario_goals(self):
        task = goal.infer("task_request", "帮我查一下")
        self.assertGreater(task["task"], task["relationship"])
        face = goal.infer("user_hostility", "闭嘴")
        self.assertGreater(face["face"], face["task"])
        comfort = goal.infer("user_distress", "好累")
        self.assertGreater(comfort["relationship"], comfort["task"])

    def test_smoothing_keeps_prior(self):
        first = goal.infer("user_hostility", "闭嘴")
        second = goal.infer("casual_chat", "你好", first)
        self.assertGreater(second["face"], goal.infer("casual_chat", "你好")["face"])

    def test_bias_maps_goals(self):
        bias = goal.bias({"task": 1.0, "relationship": 0.0, "face": 0.0}, {"gain": 0.5})
        self.assertGreater(bias["probe"], 0)
        face_bias = goal.bias({"task": 0.0, "relationship": 0.0, "face": 1.0}, {"gain": 0.5})
        self.assertGreater(face_bias["set_boundary"], 0)

    def test_appraisal_momentum(self):
        first = appraise([], {"explicit": -1.0}, {}, {"empathy": 0.7}, "user_hostility")
        second = appraise(
            [], {"explicit": 0.8}, {}, {"empathy": 0.7}, "user_praise",
            previous=first.as_dict(), momentum=0.5,
        )
        self.assertGreater(second.emotions["anger"], 0.0)
        self.assertTrue(second.trend)

    def test_engine_exports_goals_and_prompt_contains_it(self):
        with PersonalityEngine(CFG, seed=7, audit=False) as engine:
            out = engine.step(StepInput("task_request", turn=0, context_summary="帮我查资料"))
            state = engine.export_state()
        self.assertGreater(out.goals["task"], 0)
        self.assertIn("【目标】", render_chat_anchor(out, CFG))
        self.assertIn("goals", state)


if __name__ == "__main__":
    unittest.main()
