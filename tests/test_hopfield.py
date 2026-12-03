import unittest

from chubbyfish.memory.hopfield import HopfieldIndex, fragment_hit_rate


class HopfieldTest(unittest.TestCase):
    def test_exact_pattern_completion(self):
        index = HopfieldIndex(beta=8.0, steps=4)
        index.add("a", [1.0, 0.0, 0.0, 0.0])
        index.add("b", [0.0, 1.0, 0.0, 0.0])
        hits = index.retrieve([1.0, 0.0, 0.0, 0.0], k=2)
        self.assertEqual(hits[0].memory_id, "a")

    def test_fragment_cue_can_be_completed(self):
        patterns = {
            "a": [1.0, 1.0, 0.0, 0.0, 0.2, 0.1],
            "b": [1.0, -1.0, 0.0, 0.0, 0.1, 0.2],
            "c": [0.0, 0.0, 1.0, 1.0, 0.2, 0.1],
        }
        index = HopfieldIndex(beta=8.0, steps=4)
        for memory_id, vector in patterns.items():
            index.add(memory_id, vector)
        hits = index.retrieve([1.0, 1.0, 0.0, 0.0, 0.0, 0.0], k=3)
        self.assertTrue(hits)
        self.assertEqual(hits[0].memory_id, "a")

    def test_fragment_hit_rate_reports_baseline(self):
        patterns = {
            "a": [1.0, 1.0, 0.0, 0.0, 0.2, 0.1],
            "b": [1.0, -1.0, 0.0, 0.0, 0.1, 0.2],
            "c": [0.0, 0.0, 1.0, 1.0, 0.2, 0.1],
        }
        result = fragment_hit_rate(patterns, fragment_ratio=0.5)
        self.assertEqual(result["total"], 3.0)
        self.assertGreaterEqual(result["hopfield_top1"], result["cosine_top1"])


if __name__ == "__main__":
    unittest.main()
