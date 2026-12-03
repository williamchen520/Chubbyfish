import unittest

from chubbyfish.memory.fok import (
    FokModel, build_samples, features_from_hit, tau_effective, train_from_ledger,
)


class FokTest(unittest.TestCase):
    def test_features_include_level_and_gap(self):
        values = features_from_hit(
            {"activation": 1.2, "probability": 0.7, "level": "working"}, turn_gap=3
        )
        self.assertEqual(values, [1.2, 0.7, 1.0, 0.0, 3.0])

    def test_train_learns_a_signal(self):
        samples = []
        for index in range(120):
            activation = index / 120.0
            features = features_from_hit({
                "activation": activation,
                "probability": activation,
                "level": "working" if activation > 0.5 else "cold",
            })
            samples.append((features, 1 if activation > 0.5 else 0))
        model = FokModel()
        result = model.train(samples, epochs=200)
        self.assertTrue(result["ok"])
        self.assertGreater(result["spearman"], 0.3)

    def test_tau_is_bounded(self):
        base = 0.35
        self.assertGreater(tau_effective(base, 1.0, 0.0, gamma=0.1, max_delta=0.05), base)
        self.assertLessEqual(tau_effective(base, 1.0, 0.0, gamma=0.1, max_delta=0.05),
                             base + 0.050001)
        self.assertGreaterEqual(tau_effective(base, 0.0, 1.0, gamma=0.1, max_delta=0.05),
                                base - 0.05)

    def test_insufficient_data_is_reported(self):
        result = train_from_ledger("does-not-exist.jsonl", min_samples=200)
        self.assertFalse(result["ok"])
        self.assertEqual(result["samples"], 0)


if __name__ == "__main__":
    unittest.main()
