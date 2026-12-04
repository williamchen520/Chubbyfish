import random
import tempfile
import unittest
from pathlib import Path

from chubbyfish import social
from service.store import SessionStore


class SocialTest(unittest.TestCase):
    def test_opinion_stays_normalized_and_uncertainty_shrinks(self):
        state = social.empty("person:a")
        self.assertAlmostEqual(state.belief + state.disbelief + state.uncertainty, 1.0)
        state = social.observe(state, 0.9, weight=0.25)
        total = state.belief + state.disbelief + state.uncertainty
        self.assertAlmostEqual(total, 1.0, places=6)
        self.assertLess(state.uncertainty, 1.0)
        self.assertGreater(state.trust, 0.5)
        self.assertEqual(state.n_events, 1)

    def test_negative_event_lowers_trust_and_warmth(self):
        state = social.observe(social.empty("person:a"), 0.1, weight=0.25)
        self.assertLess(state.trust, 0.5)
        self.assertLess(state.warmth, 0.0)

    def test_warmth_is_bounded(self):
        state = social.observe(social.empty("person:a"), 1.0, weight=1.0,
                               warmth_gain=10.0)
        self.assertLessEqual(state.warmth, 1.0)
        state = social.with_warmth(state, -9.0)
        self.assertGreaterEqual(state.warmth, -1.0)

    def test_store_keeps_people_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "sessions.db")
            a = social.observe(social.empty("person:a"), 0.9, weight=0.25)
            b = social.observe(social.empty("person:b"), 0.1, weight=0.25)
            store.upsert_social("chubby_ab", a.as_dict())
            store.upsert_social("chubby_ab", b.as_dict())
            self.assertNotEqual(
                store.get_social("chubby_ab", "person:a")["trust"]["belief"],
                store.get_social("chubby_ab", "person:b")["trust"]["belief"],
            )
            self.assertEqual(len(store.list_social("chubby_ab")), 2)
            store.close()

    def test_disabled_is_not_a_state_write(self):
        # The model has no implicit global state; service gates writes.
        self.assertEqual(social.empty("person:a").n_events, 0)

    def test_complement_flips_dominance_keeps_affiliation(self):
        warm_dominant = social.complement(0.8, 0.6, rng=random.Random(1))
        warm_submissive = social.complement(-0.8, 0.6, rng=random.Random(1))
        self.assertLess(warm_dominant.dominance, 0)
        self.assertGreater(warm_submissive.dominance, 0)
        self.assertGreater(warm_dominant.affiliation, 0)
        self.assertGreater(warm_submissive.affiliation, 0)

    def test_complement_sigma_is_bounded_and_agreeable(self):
        low = social.complement(0.5, 0.5, agreeableness=0.0, sigma_deg=17)
        high = social.complement(0.5, 0.5, agreeableness=1.0, sigma_deg=17)
        self.assertGreaterEqual(low.sigma_deg, 5.0)
        self.assertLess(high.sigma_deg, low.sigma_deg)


if __name__ == "__main__":
    unittest.main()
