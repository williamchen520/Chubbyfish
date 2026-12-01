import unittest

from chubbyfish import morality, self_model
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import EmotionEvent, StepInput

CFG = load_config(contracts_dir() / "personalities" / "mao.json")


def model_with_values():
    model = self_model.empty("mao", "Mao")
    return self_model.apply_patch(model, {
        "values": ["照顾对方", "保持诚实"],
        "boundaries": ["不接受辱骂"],
    }, source="stated", confidence=0.9)


class MoralityTest(unittest.TestCase):
    def test_aligned_care_produces_pride(self):
        result = morality.evaluate("soothe", "user_distress", model_with_values())
        self.assertFalse(result["norm_conflict"])
        self.assertEqual(result["emotions"][0]["name"], "pride")

    def test_care_conflict_produces_guilt(self):
        result = morality.evaluate(
            "terse", "user_distress", model_with_values(),
            events=[EmotionEvent("user_distress", 1.0)],
        )
        self.assertTrue(result["norm_conflict"])
        self.assertIn("guilt", [row["name"] for row in result["emotions"]])

    def test_boundary_conflict_produces_shame(self):
        result = morality.evaluate(
            "banter", "user_hostility", model_with_values(),
            events=[EmotionEvent("user_hostility", 1.0)],
        )
        self.assertTrue(result["norm_conflict"])
        self.assertIn("shame", [row["name"] for row in result["emotions"]])

    def test_morality_is_in_engine_output(self):
        engine = PersonalityEngine(CFG, seed=3, audit=False)
        try:
            out = engine.step(StepInput(
                "user_hostility", turn=0,
                events=[EmotionEvent("user_hostility", 1.0)],
                self_model=model_with_values(),
                elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        self.assertIn("morality", out.as_dict())
        self.assertIn("emotions", out.morality)


if __name__ == "__main__":
    unittest.main()
