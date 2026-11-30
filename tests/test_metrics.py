import unittest

from chubbyfish.metrics import aggregate, sequence_stats


class MetricsTest(unittest.TestCase):
    def test_known_sequence(self):
        stats = sequence_stats(["a", "a", "b", "b"])
        self.assertEqual(stats["n"], 4)
        self.assertEqual(stats["switches"], 1)
        self.assertAlmostEqual(stats["switch_rate"], 1 / 3, places=4)
        self.assertAlmostEqual(stats["mean_run"], 2.0, places=4)
        self.assertEqual(stats["max_run"], 2)
        self.assertAlmostEqual(stats["lag1_same"], 2 / 3, places=4)
        self.assertAlmostEqual(stats["chance_same"], 0.5, places=4)
        self.assertAlmostEqual(stats["lag1_lift"], 1 / 3, places=4)

    def test_empty_and_single(self):
        self.assertEqual(sequence_stats([])["n"], 0)
        single = sequence_stats(["a"])
        self.assertEqual(single["n"], 1)
        self.assertEqual(single["switches"], 0)
        self.assertEqual(single["lag1_same"], 0.0)

    def test_aggregate_weights_by_n(self):
        summary = aggregate([
            {"n": 4, "switch_rate": 0.5, "mean_run": 2.0, "lag1_same": 0.5, "chance_same": 0.5, "lag1_lift": 0.0},
            {"n": 6, "switch_rate": 0.8, "mean_run": 1.2, "lag1_same": 0.2, "chance_same": 0.5, "lag1_lift": -0.6},
        ])
        self.assertEqual(summary["n"], 10)
        self.assertAlmostEqual(summary["switch_rate"], 0.68, places=4)
        self.assertAlmostEqual(summary["mean_run"], 1.52, places=4)


if __name__ == "__main__":
    unittest.main()
