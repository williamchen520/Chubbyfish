import unittest

from chubbyfish import body_state, future, morality, self_model
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import EventEnvelope, StepInput

CFG = load_config(contracts_dir() / "personalities" / "mao.json")


class AffectDriverTest(unittest.TestCase):
    def test_body_and_future_bias_affect(self):
        body = body_state.empty("mao")
        body.update({"energy": 0.1, "sleep_debt": 0.9, "tension": 0.8})
        drive = body_state.affect_bias(body)
        self.assertLess(drive["dv"], 0)
        self.assertGreater(drive["da"], 0)
        fear = future.affect_bias({"hope": 0.0, "fear": 0.8, "dread": 0.8})
        self.assertLess(fear["dv"], 0)

    def test_morality_bias_direction(self):
        model = self_model.empty("mao", "Mao")
        model = self_model.apply_patch(model, {
            "values": ["照顾对方"], "boundaries": ["不接受辱骂"],
        }, source="stated")
        guilt = morality.evaluate("terse", "user_distress", model)
        self.assertLess(morality.affect_bias(guilt)["dv"], 0)
        pride = morality.evaluate("soothe", "user_distress", model)
        self.assertGreater(morality.affect_bias(pride)["dv"], 0)

    def test_engine_audits_ambient_drivers(self):
        engine = PersonalityEngine(CFG, seed=5, audit=False)
        try:
            out = engine.step(StepInput(
                "casual_chat", turn=0,
                body_state={"energy": 0.1, "sleep_debt": 0.9, "tension": 0.8},
                future={"hope": 0.0, "fear": 0.8, "dread": 0.8, "upcoming": []},
                events=[EventEnvelope("user_hostility", 1.0)],
                elapsed_seconds=0.0,
            ))
        finally:
            engine.close()
        sources = {row["source"] for row in out.affect_drivers}
        self.assertIn("body", sources)
        self.assertIn("future", sources)


if __name__ == "__main__":
    unittest.main()
