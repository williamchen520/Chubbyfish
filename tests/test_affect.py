import math
import unittest

from chubbyfish.affect import AffectModel, AffectState, analytic_half_life
from chubbyfish.config import contracts_dir, load_config

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
AB_CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


def _residue_off_cfg():
    cfg = dict(CFG.affect_cfg)
    cfg["residue"] = {"enabled": False}
    return cfg


class AffectTest(unittest.TestCase):
    def setUp(self):
        self.model = AffectModel(CFG.affect_cfg)

    def test_decay_factor_matches_half_life(self):
        self.assertAlmostEqual(self.model.decay_factor("valence", 6.0), 0.5, places=9)
        self.assertAlmostEqual(self.model.decay_factor("arousal", 3.0), 0.5, places=9)
        self.assertAlmostEqual(self.model.decay_factor("valence", 0.0), 1.0, places=9)

    def test_single_pulse_then_exponential_decay(self):
        # The pure decay law needs the static reference: residue drifts the
        # reference on purpose, so disable it for this analytic check.
        model = AffectModel(_residue_off_cfg())
        state = model.initial()
        state = model.advance(state, [(-0.55, 0.35)], dt=1.0)
        peak = state.valence
        self.assertLess(peak, 0)
        ref = float(model.ref["valence"])
        series = [peak - ref]
        for _ in range(30):
            state = model.advance(state, [], dt=1.0)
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

    def test_noise_moves_off_baseline_without_events(self):
        cfg = dict(CFG.affect_cfg)
        cfg["noise"] = {"enabled": True, "sigma_valence": 0.02,
                        "sigma_arousal": 0.015, "seed": 7}
        cfg["residue"] = {"enabled": False}
        model = AffectModel(cfg)
        state = model.initial()
        values = []
        for _ in range(6):
            state = model.advance(state, [])
            values.append((state.valence, state.arousal))
        self.assertGreater(len(set(values)), 1)
        for v, a in values:
            self.assertGreaterEqual(v, -1.0)
            self.assertLessEqual(v, 1.0)
            self.assertGreaterEqual(a, 0.0)
            self.assertLessEqual(a, 1.0)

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

    def test_circadian_peak_raises_positive_reference(self):
        cfg = dict(CFG.affect_cfg)
        cfg["circadian"] = {"enabled": True, "peak_hour": 17.0, "amplitude": 0.06}
        model = AffectModel(cfg)
        peak = model.advance(model.initial(), [], dt=100.0, local_hour=17.0)
        trough = model.advance(model.initial(), [], dt=100.0, local_hour=5.0)
        self.assertGreater(peak.valence, trough.valence)
        self.assertAlmostEqual(peak.valence - trough.valence, 0.12, places=2)

    def test_residue_drifts_reference_down_after_hostility(self):
        # P6 is enabled only in the chubby_ab profile after the profile gate.
        cfg = dict(AB_CFG.affect_cfg)
        cfg["residue"] = {"enabled": True, "rate": 0.02, "max_shift": 0.30}
        model = AffectModel(cfg)
        state = model.initial()
        ref0 = float(model.ref["valence"])
        state = model.advance(state, [(-0.55, 0.35)], dt=1.0)
        self.assertLess(state.ref_valence, ref0)
        for _ in range(40):
            state = model.advance(state, [(-0.55, 0.35)], dt=1.0)
        max_shift = model.residue_max_shift
        self.assertGreaterEqual(state.ref_valence, ref0 - max_shift - 1e-9)
        self.assertLess(state.ref_valence, ref0)
        self.assertGreaterEqual(state.valence, -1.0)  # absolute bound holds
        self.assertLessEqual(state.valence, 1.0)

    def test_residue_disabled_keeps_static_reference(self):
        model = AffectModel(_residue_off_cfg())
        state = model.initial()
        self.assertIsNone(state.ref_valence)
        state = model.advance(state, [(-0.55, 0.35)], dt=1.0)
        self.assertIsNone(state.ref_valence)

    def test_state_roundtrip_keeps_reference(self):
        cfg = dict(AB_CFG.affect_cfg)
        cfg["residue"] = {"enabled": True, "rate": 0.02, "max_shift": 0.30}
        model = AffectModel(cfg)
        state = model.advance(model.initial(), [(-0.55, 0.35)], dt=1.0)
        restored = AffectState(
            state.valence, state.arousal, state.t,
            ref_valence=state.ref_valence, ref_arousal=state.ref_arousal,
            mood_valence=state.mood_valence, mood_arousal=state.mood_arousal,
        )
        self.assertEqual(restored.as_dict(), state.as_dict())
        self.assertIn("ref_valence", state.as_dict())

    def test_mood_is_slower_than_fast_affect(self):
        cfg = dict(CFG.affect_cfg)
        cfg["mood"] = {"enabled": True, "half_life_minutes": 360,
                       "gain": 0.3, "readout": True}
        model = AffectModel(cfg)
        state = model.advance(model.initial(), [(-0.55, 0.35)], dt=1.0)
        self.assertLess(state.valence, 0)
        self.assertLess(state.mood_valence, 0)
        self.assertGreater(abs(state.mood_valence), 0)
        first_mood = state.mood_valence
        for _ in range(360):
            state = model.advance(state, [], dt=1.0)
        self.assertLess(abs(state.mood_valence), abs(first_mood))

    def test_mood_readout_enters_features(self):
        cfg = dict(CFG.affect_cfg)
        cfg["mood"] = {"enabled": True, "half_life_minutes": 360,
                       "gain": 0.3, "readout": True}
        model = AffectModel(cfg)
        state = AffectState(0.0, 0.25, mood_valence=0.4, mood_arousal=0.1)
        values = model.features(state, ["valence", "arousal"])
        self.assertAlmostEqual(values[0], 0.4, places=6)
        self.assertAlmostEqual(values[1], 0.35, places=6)


if __name__ == "__main__":
    unittest.main()
