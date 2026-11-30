import unittest

from chubbyfish.adaptive import AdaptiveModel
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_adaptive.json")
CFG_AB = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


def model():
    return AdaptiveModel(CFG.adaptive_cfg, CFG.initial_traits())


class AdaptiveModelTest(unittest.TestCase):
    def test_initial_state_has_no_bias(self):
        m = model()
        self.assertEqual(m.mode, "normal")
        delta = m.logit_delta()
        self.assertTrue(all(abs(v) < 1e-12 for v in delta.values()))

    def test_hostility_enters_defensive_mode(self):
        m = model()
        for _ in range(20):
            m.observe({"explicit": -1.0, "text": -1.0})
        self.assertEqual(m.mode, "defensive")
        self.assertGreater(m.logit_delta().get("set_boundary", 0.0), 0.0)

    def test_states_stay_inside_bounds(self):
        m = model()
        for _ in range(200):
            m.observe({"explicit": -1.0, "task": -1.0, "text": -1.0})
        for name, spec in CFG.adaptive_cfg["states"].items():
            value = m.states[name]
            self.assertGreaterEqual(value, float(spec["bounds"][0]) - 1e-9)
            self.assertLessEqual(value, float(spec["bounds"][1]) + 1e-9)

    def test_exit_shifts_setpoint_not_back_to_origin(self):
        m = model()
        for _ in range(25):
            m.observe({"explicit": -1.0, "text": -1.0})
        self.assertEqual(m.mode, "defensive")
        for _ in range(30):
            m.observe({"explicit": 1.0, "text": 1.0})
        self.assertNotEqual(m.mode, "defensive")
        self.assertLess(m.setpoints["safety"], CFG.adaptive_cfg["states"]["safety"]["setpoint"])

    def test_praise_enters_warm_mode(self):
        m = model()
        for _ in range(20):
            m.observe({"explicit": 1.0, "task": 1.0, "text": 1.0})
        self.assertEqual(m.mode, "warm")
        self.assertGreater(m.logit_delta().get("banter", 0.0), 0.0)

    def test_fatigue_and_low_engagement_enters_withdrawn(self):
        m = model()
        # text-only stress: fatigue rises while safety stays above the defensive threshold
        for _ in range(40):
            m.observe({"text": -1.0})
        self.assertEqual(m.mode, "withdrawn")

    def test_export_restore_roundtrip(self):
        m = model()
        for _ in range(10):
            m.observe({"explicit": -0.8, "text": -0.8})
        state = m.export_state()
        restored = model()
        restored.restore_state(state)
        self.assertEqual(restored.mode, m.mode)
        for name in m.states:
            self.assertAlmostEqual(restored.states[name], m.states[name], places=6)
            self.assertAlmostEqual(restored.setpoints[name], m.setpoints[name], places=6)


class WeightSelectionTest(unittest.TestCase):
    def test_policy_is_default(self):
        model = AdaptiveModel(CFG_AB.adaptive_cfg, CFG_AB.initial_traits())
        self.assertEqual(model.weights_key, "policy")
        self.assertEqual(model.weights_version, "ab-1.5-v1")
        self.assertAlmostEqual(model.weights["trust"]["explicit"], 0.3, places=3)

    def test_model_can_be_selected(self):
        model = AdaptiveModel(CFG_AB.adaptive_cfg, CFG_AB.initial_traits(), weights_key="model")
        self.assertEqual(model.weights_key, "model")
        self.assertEqual(model.weights_version, "sim-48p-v1")
        self.assertAlmostEqual(model.weights["trust"]["explicit"], 0.2, places=3)

    def test_engine_reports_weights_version(self):
        engine = PersonalityEngine(CFG_AB, seed=1, audit=False, weights="model")
        out = engine.step(StepInput("casual_chat", turn=0))
        self.assertEqual(out.weights_version, "sim-48p-v1")
        engine.close()


class AdaptiveEngineTest(unittest.TestCase):
    def test_engine_reports_mode_and_states(self):
        engine = PersonalityEngine(CFG, seed=3, audit=False)
        out = engine.step(StepInput("user_hostility", turn=0, feedback={"explicit": -1.0, "text": -1.0}))
        self.assertIsNotNone(out.mode)
        self.assertIn("safety", out.states)
        engine.close()

    def test_defensive_mode_raises_boundary_probability(self):
        engine = PersonalityEngine(CFG, seed=5, audit=False)
        neutral = []
        for turn in range(20):
            neutral.append(engine.step(StepInput("user_hostility", turn=turn)).probs["set_boundary"])
        hostile = []
        for turn in range(20, 45):
            out = engine.step(StepInput("user_hostility", turn=turn,
                                        feedback={"explicit": -1.0, "text": -1.0}))
            if out.mode == "defensive":
                hostile.append(out.probs["set_boundary"])
        self.assertTrue(hostile, "defensive mode never engaged")
        self.assertGreater(sum(hostile) / len(hostile), sum(neutral) / len(neutral))
        engine.close()

    def test_export_restore_keeps_mode(self):
        engine = PersonalityEngine(CFG, seed=7, audit=False)
        for turn in range(15):
            engine.step(StepInput("user_hostility", turn=turn, feedback={"explicit": -1.0, "text": -1.0}))
        state = engine.export_state()
        engine.close()
        restored = PersonalityEngine(CFG, seed=7, audit=False)
        restored.restore_state(state)
        self.assertEqual(restored.adaptive.mode, "defensive")
        restored.close()


if __name__ == "__main__":
    unittest.main()
