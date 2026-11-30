import math
import unittest

from chubbyfish.affect import AffectModel, AffectState, analytic_half_life
from chubbyfish.config import contracts_dir, load_config

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")


class AffectTest(unittest.TestCase):
    def setUp(self):
        self.model = AffectModel(CFG.affect_cfg)

    def test_decay_factor_matches_half_life(self):
        self.assertAlmostEqual(self.model.decay_factor("valence", 6.0), 0.5, places=9)
        self.assertAlmostEqual(self.model.decay_factor("arousal", 3.0), 0.5, places=9)
        self.assertAlmostEqual(self.model.decay_factor("valence", 0.0), 1.0, places=9)

    def test_single_pulse_then_exponential_decay(self):
        state = self.model.initial()
        state = self.model.advance(state, [(-0.55, 0.35)], dt=1.0)
        peak = state.valence
        self.assertLess(peak, 0)
        ref = float(self.model.ref["valence"])
        series = [peak - ref]
        for _ in range(30):
            state = self.model.advance(state, [], dt=1.0)
            series.append(state.valence - ref)
        # analytic: delta(t) = delta0 * 0.5 ** (t / half_life)
        for t, delta in enumerate(series):
            expected = series[0] * 0.5 ** (t / 6.0)
            self.assertAlmostEqual(delta, expected, places=5)
        self.assertAlmostEqual(analytic_half_life(series, 1.0), 6.0, places=2)

    def test_max_delta_clamps_escalation(self):
        state = self.model.initial()
        for _ in range(20):
            state = self.model.advance(state, [(-0.9, 0.5)], dt=1.0)
        self.assertGreaterEqual(state.valence, -1.0)
        self.assertLessEqual(abs(state.valence), self.model.max_delta["valence"] + 1e-9)

    def test_arousal_bounds(self):
        state = self.model.initial()
        for _ in range(20):
            state = self.model.advance(state, [(0.0, 1.0)], dt=1.0)
            self.assertLessEqual(state.arousal, 1.0)
            self.assertGreaterEqual(state.arousal, 0.0)

    def test_style_modifiers_are_configured_and_bounded(self):
        calm = self.model.style_modifiers(self.model.initial())
        self.assertEqual(set(calm), {"warmth", "energy", "verbosity", "directness", "caution"})
        happy = self.model.style_modifiers(AffectState(0.9, 0.8))
        self.assertGreater(happy["warmth"], calm["warmth"])
        self.assertGreater(happy["energy"], calm["energy"])
        for value in happy.values():
            self.assertGreaterEqual(value, 0.5)
            self.assertLessEqual(value, 1.8)

    def test_events_do_not_mutate_traits(self):
        # affect is a fast variable; the model has no reference to traits at all
        self.assertFalse(hasattr(self.model, "traits"))


if __name__ == "__main__":
    unittest.main()
