import random
import unittest

from chubbyfish import sampler


class SamplerTest(unittest.TestCase):
    def test_softmax_normalises(self):
        probs = sampler.softmax([0.0, 1.0, -1.0, 3.0], temperature=1.0)
        self.assertAlmostEqual(sum(probs), 1.0, places=12)
        self.assertEqual(max(range(4), key=lambda i: probs[i]), 3)

    def test_mask_forces_zero(self):
        probs = sampler.finalize([1.0, 1.0, 1.0], [True, False, True], temperature=1.0, floor=0.0)
        self.assertEqual(probs[1], 0.0)
        self.assertAlmostEqual(sum(probs), 1.0, places=12)

    def test_floor_keeps_exceptions_alive(self):
        probs = sampler.finalize([6.0, 0.0, 0.0], [True, True, True], temperature=1.0, floor=0.05)
        for p in probs:
            self.assertGreaterEqual(p, 0.05 - 1e-12)
        self.assertAlmostEqual(sum(probs), 1.0, places=12)

    def test_floor_too_large_is_rejected(self):
        with self.assertRaises(sampler.SamplingError):
            sampler.apply_floor([0.5, 0.5], 0.6, [True, True])

    def test_no_allowed_branch_is_rejected(self):
        with self.assertRaises(sampler.SamplingError):
            sampler.finalize([1.0, 1.0], [False, False])

    def test_sampling_is_seed_reproducible(self):
        probs = [0.1, 0.2, 0.3, 0.4]
        a = [sampler.sample(probs, random.Random(42)) for _ in range(200)]
        b = [sampler.sample(probs, random.Random(42)) for _ in range(200)]
        self.assertEqual(a, b)

    def test_empirical_frequency_matches_probs(self):
        probs = [0.05, 0.15, 0.3, 0.5]
        rng = random.Random(7)
        counts = [0] * 4
        n = 40000
        for _ in range(n):
            counts[sampler.sample(probs, rng)] += 1
        for p, c in zip(probs, counts):
            self.assertAlmostEqual(c / n, p, delta=0.012)

    def test_divergences(self):
        self.assertEqual(sampler.tvd([1.0, 0.0], [1.0, 0.0]), 0.0)
        self.assertEqual(sampler.tvd([1.0, 0.0], [0.0, 1.0]), 1.0)
        self.assertAlmostEqual(sampler.js_divergence([0.5, 0.5], [0.5, 0.5]), 0.0, places=12)
        self.assertGreater(sampler.entropy([0.5, 0.5]), sampler.entropy([1.0, 0.0]))


if __name__ == "__main__":
    unittest.main()
