import math
import random
import tempfile
import unittest
from pathlib import Path

from chubbyfish.activation import (
    activation_score, base_activation, base_activation_time,
    edge_weight, level, recall_probability,
)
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

    def test_base_activation_time_uses_real_seconds(self):
        fresh = base_activation_time([0.0], 0.0, 0.5)
        old = base_activation_time([0.0], 3600.0, 0.5)
        self.assertGreater(fresh, old)
        self.assertAlmostEqual(old, math.log((3600.0 / 86400.0) ** -0.5), places=6)

    def test_time_activation_uses_day_scale(self):
        day = base_activation_time([0.0], 86400.0, 0.5)
        month = base_activation_time([0.0], 30 * 86400.0, 0.5)
        self.assertGreater(day, month)
        self.assertAlmostEqual(day, math.log(1.0 ** -0.5), places=6)
        self.assertAlmostEqual(month, math.log(30.0 ** -0.5), places=6)

    def test_mood_congruence_biases_activation(self):
        cfg = dict(CFG)
        cfg["mood_weight"] = 0.3
        positive = activation_score(
            [0], 1, 1.0, 5.0, cfg,
            access_times=[100.0], current_time=100.0,
            mood_dev=[0.8, 0.0], affect_tag={"v": 0.9, "a": 0.0},
        )
        negative = activation_score(
            [0], 1, 1.0, 5.0, cfg,
            access_times=[100.0], current_time=100.0,
            mood_dev=[0.8, 0.0], affect_tag={"v": -0.9, "a": 0.0},
        )
        self.assertGreater(positive["activation"], negative["activation"])
        self.assertGreater(positive["mood"], 0)
        self.assertLess(negative["mood"], 0)

    def test_time_activation_is_not_turn_activation(self):
        turns = activation_score([0, 9], 10, 1.0, 5.0, CFG)
        seconds = activation_score(
            [0, 9], 10, 1.0, 5.0, CFG,
            access_times=[100.0, 100.0], current_time=100.0,
        )
        self.assertGreater(seconds["base"], turns["base"])

    def test_probability_and_levels(self):
        self.assertGreater(recall_probability(2.0, 0.35, 0.25), recall_probability(0.0, 0.35, 0.25))
        self.assertEqual(level(2.0), "working")
        self.assertEqual(level(0.2), "archival")
        self.assertEqual(level(-1.0), "cold")

    def test_sleep_offset_lowers_activation(self):
        cfg = {"decay": 0.5, "threshold": 0.35, "scale": 0.25, "noise": 0.0}
        base = activation_score([1], 1, 0.5, 5, cfg, rng=None)
        slept = activation_score([1], 1, 0.5, 5, cfg, rng=None, sleep_offset=-1.0)
        self.assertLess(slept["activation"], base["activation"])
        self.assertEqual(slept["sleep_offset"], -1.0)

    def test_edge_weight_rewards_shared_tokens_and_recency(self):
        cfg = {"time_window": 10, "same_behavior_bonus": 0.1}
        close = edge_weight(["资料", "网站"], ["网站", "好用"], False, 1, cfg)
        far = edge_weight(["资料", "网站"], ["网站", "好用"], False, 100, cfg)
        self.assertGreater(close, far)
        self.assertGreater(close, 0.0)

    def test_score_has_components(self):
        info = activation_score([5], 5, 1.0, 9.0, CFG, random.Random(1))
        self.assertGreater(info["probability"], 0.5)
        self.assertEqual(set(info), {"activation", "base", "mood", "sleep_offset", "loop_boost", "context_boost", "suppression", "semantic", "importance", "noise", "probability", "level"})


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
            self.assertTrue(rows[0]["access_times"])
            self.assertIn("created_at", rows[0])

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

    def test_semantic_edge_weight_can_bridge_lexical_zero(self):
        cfg = {"time_window": 20, "same_behavior_bonus": 0.1}
        lexical = edge_weight(["a"], ["b"], False, 0, cfg)
        semantic = edge_weight(
            ["a"], ["b"], False, 0, cfg,
            semantic_similarity=0.8, use_semantic=True,
        )
        self.assertEqual(lexical, 0.0)
        self.assertGreater(semantic, 0.5)

    def test_spreading_activation_pulls_neighbor(self):
        cfg = dict(CFG)
        cfg["spread"] = {"enabled": True, "gain": 5.0, "max_neighbors": 5,
                         "min_edge": 0.05, "time_window": 20}
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 2, "资料网站很好用", "probe")
            memory.add("s1", 1, "那个网站是上次的", "probe")
            recalled = memory.recall_activated("s1", "资料", 2, activation_cfg=cfg, rng=random.Random(3))
            texts = [row["text"] for row in recalled]
            self.assertIn("资料网站很好用", texts)
            self.assertIn("那个网站是上次的", texts)
            neighbor = next(row for row in recalled if row["text"] == "那个网站是上次的")
            self.assertEqual(neighbor["spread_from"], 2)

    def test_spreading_can_be_disabled(self):
        cfg = dict(CFG)
        cfg["spread"] = {"enabled": False}
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "资料网站很好用", "probe")
            memory.add("s1", 1, "那个网站是上次的", "probe")
            recalled = memory.recall_activated("s1", "资料", 2, activation_cfg=cfg, rng=random.Random(3))
            self.assertNotIn("那个网站是上次的", [row["text"] for row in recalled])

    def test_two_hop_path_is_audited(self):
        cfg = dict(CFG)
        cfg["spread"] = {
            "enabled": True, "gain": 5.0, "max_neighbors": 8,
            "min_edge": 0.05, "time_window": 20, "max_hops": 2,
            "hop_decay": 1.0, "beam": 8, "min_activation": 0.0,
        }
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 3, "资料网站很好用", "probe")
            memory.add("s1", 2, "那个网站是上次的", "probe")
            memory.add("s1", 1, "上次那个网页有记录", "probe")
            recalled = memory.recall_activated("s1", "资料", 3, activation_cfg=cfg, rng=random.Random(5))
            texts = [row["text"] for row in recalled]
            self.assertIn("上次那个网页有记录", texts)
            third = next(row for row in recalled if row["text"] == "上次那个网页有记录")
            self.assertEqual(third["spread_hops"], 2)
            self.assertEqual(len(third["spread_path"]), 2)

    def test_one_hop_does_not_reach_two_hops(self):
        cfg = dict(CFG)
        cfg["spread"] = {
            "enabled": True, "gain": 5.0, "max_neighbors": 8,
            "min_edge": 0.05, "time_window": 20, "max_hops": 1,
            "hop_decay": 1.0, "beam": 8, "min_activation": 0.0,
        }
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 3, "资料网站很好用", "probe")
            memory.add("s1", 2, "那个网站是上次的", "probe")
            memory.add("s1", 1, "上次那个网页有记录", "probe")
            recalled = memory.recall_activated("s1", "资料", 3, activation_cfg=cfg, rng=random.Random(5))
            self.assertNotIn("上次那个网页有记录", [row["text"] for row in recalled])


if __name__ == "__main__":
    unittest.main()
