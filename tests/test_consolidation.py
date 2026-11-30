import tempfile
import unittest
from pathlib import Path

from chubbyfish.memory import PersonalityMemory

CFG = {"enabled": True, "min_group": 2, "min_access": 2,
       "penalty": 0.75, "max_groups": 3, "max_summary_chars": 240}


class ConsolidationTest(unittest.TestCase):
    def test_plan_merges_shared_entity(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            memory.add("s1", 1, "资料在邮箱里", "probe")
            groups = memory.plan_consolidation("s1", 2, CFG)
            self.assertEqual(len(groups), 1)
            self.assertEqual(groups[0]["entity"], "资料")
            self.assertEqual(memory.size("s1"), 2)

    def test_consolidate_creates_summary_and_marks_sources(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            memory.add("s1", 1, "资料在邮箱里", "probe")
            result = memory.consolidate("s1", 2, CFG)
            self.assertEqual(result["created"], 1)
            rows = memory._cache["s1"]
            summary = [row for row in rows if row.get("kind") == "consolidated"]
            self.assertEqual(len(summary), 1)
            self.assertIn("关于「资料」", summary[0]["text"])
            self.assertEqual(summary[0]["source_turns"], [0, 1])
            sources = [row for row in rows if row.get("consolidated_into")]
            self.assertEqual(len(sources), 2)
            self.assertEqual(memory.consolidate("s1", 3, CFG)["created"], 0)

    def test_custom_summarizer_is_used(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            memory.add("s1", 1, "资料在邮箱里", "probe")
            result = memory.consolidate(
                "s1", 2, CFG,
                summarizer=lambda entity, texts: f"主人托我查「{entity}」",
            )
            self.assertEqual(result["created"], 1)
            summary = [row for row in memory._cache["s1"] if row.get("kind") == "consolidated"][0]
            self.assertEqual(summary["text"], "主人托我查「资料」")

    def test_recall_keeps_source_but_penalized(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            memory.add("s1", 1, "资料在邮箱里", "probe")
            memory.consolidate("s1", 2, CFG)
            cfg = {"enabled": True, "threshold": -5.0, "scale": 0.25,
                   "decay": 0.5, "noise": 0.0, "semantic_weight": 1.0,
                   "importance_weight": 0.15, "max_accesses": 20,
                   "consolidation": {"penalty": 0.75}}
            recalled = memory.recall_activated("s1", "资料", 3, activation_cfg=cfg)
            self.assertTrue(any(row.get("kind") == "consolidated" for row in recalled))
            self.assertTrue(any(row.get("consolidated_into") for row in recalled))


if __name__ == "__main__":
    unittest.main()
