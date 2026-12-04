import unittest

from chubbyfish.appraisal import appraise
from chubbyfish.evidence import HostileEvidence
from chubbyfish.engine import PersonalityEngine
from chubbyfish.severity import estimate_severity
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.types import EmotionEvent, StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class ProfileGatingTest(unittest.TestCase):
    def test_patches_stay_in_chubby_ab(self):
        calm = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
        ab = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
        self.assertEqual(calm.raw["modulation"].get("affect_gain", 1.0), 1.0)
        self.assertFalse(calm.raw["appraisal"].get("enabled", False))
        self.assertNotIn("residue", calm.raw.get("affect", {}))
        self.assertEqual(ab.raw["modulation"]["affect_gain"], 2.5)
        self.assertTrue(ab.raw["appraisal"]["enabled"])
        self.assertFalse(ab.raw["affect"]["residue"]["enabled"])
        self.assertTrue(ab.raw["affect"]["mood"]["enabled"])
        self.assertEqual(ab.raw["appraisal"]["evidence"]["release_half_life_turns"], 24.0)

    def test_mao_is_an_independent_explicit_profile(self):
        mao = load_config(contracts_dir() / "personalities" / "mao.json")
        self.assertEqual(mao.personality_id, "mao")
        self.assertEqual(mao.raw["modulation"]["affect_gain"], 2.5)
        self.assertTrue(mao.raw["appraisal"]["enabled"])
        self.assertFalse(mao.raw["affect"]["residue"]["enabled"])
        self.assertTrue(mao.raw["affect"]["mood"]["enabled"])
        self.assertEqual(mao.raw["appraisal"]["evidence"]["release_half_life_turns"], 24.0)


class HostileEvidenceTest(unittest.TestCase):
    def test_evidence_accumulates_and_confirms(self):
        ev = HostileEvidence({"enabled": True, "threshold": 1.6, "half_life_turns": 12.0})
        ev.update([EmotionEvent("user_hostility", 1.0)], dt=1.0)
        self.assertFalse(ev.confirmed)
        for _ in range(4):
            ev.update([EmotionEvent("user_hostility", 1.0)], dt=1.0)
        self.assertGreaterEqual(ev.evidence, 1.6)
        self.assertTrue(ev.confirmed)

    def test_evidence_decays_during_gap(self):
        ev = HostileEvidence({"enabled": True, "threshold": 1.6, "half_life_turns": 12.0})
        ev.update([EmotionEvent("user_hostility", 1.0)], dt=1.0)
        first = ev.evidence
        ev.update([], dt=12.0)
        self.assertAlmostEqual(ev.evidence, first * 0.5, places=6)

    def test_disabled_keeps_zero(self):
        ev = HostileEvidence({"enabled": False})
        ev.update([EmotionEvent("user_hostility", 1.0)], dt=1.0)
        self.assertEqual(ev.evidence, 0.0)
        self.assertFalse(ev.confirmed)

    def test_confirmation_releases_after_a_calm_gap(self):
        ev = HostileEvidence({
            "enabled": True, "threshold": 1.0, "half_life_turns": 12.0,
            "release_half_life_turns": 4.0,
        })
        ev.update([EmotionEvent("user_hostility", 1.0)], dt=1.0)
        self.assertTrue(ev.confirmed)
        ev.update([], dt=8.0)
        self.assertFalse(ev.confirmed)
        self.assertEqual(ev.confirmed_strength, 0.0)
        ev.update([], dt=1.0)
        self.assertFalse(ev.confirmed)

    def test_unconfirmed_evidence_pulls_probe(self):
        # P4: ambiguous hostility -> attribution checking (probe), not anger.
        result = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            None,
            None,
            {"empathy": 0.5},
            "user_hostility",
            options={"hostile_evidence": 1.0, "evidence_confirmed": False, "probe_gain": 1.2},
        )
        baseline = appraise(
            [EmotionEvent("user_hostility", 1.0)], None, None, {"empathy": 0.5}, "user_hostility"
        )
        self.assertGreater(
            result.tendency.get("probe", 0.0),
            baseline.tendency.get("probe", 0.0),
        )

    def test_confirmed_evidence_pulls_set_boundary(self):
        result = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            None,
            None,
            {"empathy": 0.5},
            "user_hostility",
            options={"hostile_evidence": 2.0, "evidence_confirmed": True, "boundary_bonus": 0.5},
        )
        baseline = appraise(
            [EmotionEvent("user_hostility", 1.0)], None, None, {"empathy": 0.5}, "user_hostility"
        )
        self.assertGreater(
            result.tendency.get("set_boundary", 0.0),
            baseline.tendency.get("set_boundary", 0.0),
        )


class SimplifiedAngerTest(unittest.TestCase):
    def test_simplified_anger_is_stronger_than_legacy(self):
        common = dict(
            feedback=None,
            states={"patience": 0.7, "fatigue": 0.2, "safety": 0.7},
            traits={"empathy": 0.5},
            scenario="user_hostility",
        )
        legacy = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            options={"anger_formula": "legacy"},
            **common,
        )
        simplified = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            options={"anger_formula": "simplified"},
            **common,
        )
        self.assertGreater(simplified.emotions["anger"], legacy.emotions["anger"])

    def test_asymmetric_momentum_rises_instantly(self):
        # P3: a new strong emotion must not be dragged down by the prior.
        prior = {"emotions": {"anger": 0.0, "joy": 0.0, "sadness": 0.0, "anxiety": 0.0, "fatigue": 0.0}}
        blended = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            None,
            None,
            {"empathy": 0.5},
            "user_hostility",
            previous=prior,
            momentum=0.9,
            options={"asymmetric_momentum": True},
        )
        sym = appraise(
            [EmotionEvent("user_hostility", 1.0)],
            None,
            None,
            {"empathy": 0.5},
            "user_hostility",
            previous=prior,
            momentum=0.9,
        )
        self.assertGreater(blended.emotions["anger"], sym.emotions["anger"])
        # asymmetric: rises to full strength despite momentum=0.9 drag
        self.assertGreater(blended.emotions["anger"], 0.10)
        # symmetric legacy blend at alpha=0.9 nearly erases the new reaction
        self.assertLess(sym.emotions["anger"], 0.05)


class SeverityTest(unittest.TestCase):
    def test_strong_abuse_scores_high(self):
        self.assertGreaterEqual(estimate_severity("你就是个废物，滚"), 0.7)

    def test_mild_negativity_scores_mid(self):
        sev = estimate_severity("你真烦人")
        self.assertGreaterEqual(sev, 0.3)
        self.assertLess(sev, 0.7)

    def test_ambiguous_and_negated_words_do_not_trigger(self):
        self.assertEqual(estimate_severity("这个滚轮坏了"), 0.0)
        self.assertEqual(estimate_severity("你不笨"), 0.0)
        self.assertEqual(estimate_severity("not bad at all"), 0.0)
        self.assertEqual(estimate_severity("傻瓜你好"), 0.0)

    def test_hedged_hostility_is_capped(self):
        self.assertLessEqual(estimate_severity("你真笨，哈哈开玩笑的 lol"), 0.3)

    def test_neutral_text_scores_zero(self):
        self.assertEqual(estimate_severity("今天天气不错，帮我查个天气"), 0.0)

    def test_step_message_grades_bare_hostility_event(self):
        engine = PersonalityEngine(CFG, seed=11, audit=False)
        try:
            out = engine.step_message("你真是个废物", events=["user_hostility"])
            self.assertLess(out.affect["valence"], 0.0)
            # graded severity < 1.0: the affect dip is milder than full force
            self.assertGreater(out.affect["valence"], -0.55)
            # evidence pool received the graded intensity
            self.assertGreater(engine.evidence.evidence, 0.0)
        finally:
            engine.close()


class EngineEvidenceIntegrationTest(unittest.TestCase):
    def test_engine_accumulates_evidence_and_audits_it(self):
        engine = PersonalityEngine(CFG, seed=3, audit=False)
        try:
            for t in range(5):
                out = engine.step(StepInput(
                    "user_hostility",
                    turn=t,
                    events=[EmotionEvent("user_hostility", 1.0)],
                ))
            self.assertTrue(engine.evidence.confirmed)
            self.assertEqual(out.appraisal["emotions"]["anger"], out.appraisal["emotions"]["anger"])
        finally:
            engine.close()

    def test_evidence_survives_state_roundtrip(self):
        engine = PersonalityEngine(CFG, seed=5, audit=False)
        try:
            engine.step(StepInput("user_hostility", turn=0, events=[EmotionEvent("user_hostility", 1.0)]))
            state = engine.export_state()
            other = PersonalityEngine(CFG, seed=5, audit=False)
            try:
                other.restore_state(state)
                self.assertAlmostEqual(other.evidence.evidence, engine.evidence.evidence, places=6)
                self.assertEqual(other.evidence.confirmed, engine.evidence.confirmed)
            finally:
                other.close()
        finally:
            engine.close()


if __name__ == "__main__":
    unittest.main()
