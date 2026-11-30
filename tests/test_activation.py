import random
import tempfile
import unittest
from pathlib import Path

from chubbyfish.activation import activation_score, base_activation, level, recall_probability
from chubbyfish.memory import PersonalityMemory

CFG = {"decay": 0.5, "noise": 0.0, "threshold": -5.0, "scale": 0.25,
       "semantic_weight": 1.0, "importance_weight": 0.15,
       "working": 1.0, "archival": -0.5, "max_accesses": 20}


class ActivationTest(unittest.TestCase):
    def test_base_activation_decays_and_reinforces(self):
        young = base_activation([9], 10, 0.5)
        old = base_activation([0], 10, 0.5)
        self.assertGreater(young, old)
        reinforced = base_activation([0, 9], 10, 0.5)
        self.assertGreater(reinforced, young)

    def test_probability_and_levels(self):
        self.assertGreater(recall_probability(2.0, 0.35, 0.25), recall_probability(0.0, 0.35, 0.25))
        self.assertEqual(level(2.0), "working")
        self.assertEqual(level(0.2), "archival")
        self.assertEqual(level(-1.0), "cold")

    def test_score_has_components(self):
        info = activation_score([5], 5, 1.0, 9.0, CFG, random.Random(1))
        self.assertGreater(info["probability"], 0.5)
        self.assertEqual(set(info), {"activation", "base", "semantic", "importance", "noise", "probability", "level"})


class ActivatedMemoryTest(unittest.TestCase):
    def test_strong_cue_recalls_and_reinforces(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            recalled = memory.recall_activated("s1", "资料查到了吗", 1, activation_cfg=CFG, rng=random.Random(1))
            self.assertEqual(len(recalled), 1)
            self.assertEqual(recalled[0]["text"], "答应帮你查资料")
            self.assertIn(recalled[0]["activation_level"], ("working", "archival"))
            rows = memory._cache["s1"]
            self.assertEqual(rows[0]["access_turns"], [0, 1])

    def test_weak_cue_returns_nothing_but_keeps_memory(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            self.assertEqual(memory.recall_activated("s1", "天气", 1, activation_cfg=CFG), [])
            self.assertEqual(memory.size("s1"), 1)

    def test_high_threshold_makes_it_latent(self):
        cfg = dict(CFG)
        cfg["threshold"] = 99.0
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            self.assertEqual(memory.recall_activated("s1", "资料", 1, activation_cfg=cfg), [])
            self.assertEqual(memory.size("s1"), 1)


if __name__ == "__main__":
    unittest.main()
