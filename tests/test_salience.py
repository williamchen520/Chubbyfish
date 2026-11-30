import random
import tempfile
import unittest
from pathlib import Path

from chubbyfish import salience
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.types import StepInput

CFG = load_config(contracts_dir() / "personalities" / "chubby_ab.json")


class SalienceTest(unittest.TestCase):
    def test_score_and_probability(self):
        low = salience.calc_salience({"is_trivial": True, "novelty": 0.0})
        high = salience.calc_salience({
            "explicit_remember": True, "repeat_count": 3,
            "affect_intensity": 1.0, "is_preference_or_commit": True, "novelty": 1.0,
        })
        self.assertLess(low, high)
        self.assertLess(salience.probability(low), salience.probability(high))
        self.assertGreaterEqual(salience.probability(0.0), 0.02)
        self.assertLessEqual(salience.probability(1.0), 0.98)

    def test_forced_bypasses_roll(self):
        store, record = salience.decide({}, {}, random.Random(1), forced_reason="explicit_remember")
        self.assertTrue(store)
        self.assertTrue(record["forced"])
        self.assertIsNone(record["roll"])
        self.assertEqual(record["probability"], 1.0)

    def test_engine_forced_memory_and_dedup(self):
        with tempfile.TemporaryDirectory() as td:
            from chubbyfish.memory import PersonalityMemory

            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            with PersonalityEngine(CFG, seed=4, audit=False, memory=memory) as engine:
                run_id = engine.run_id
                first = engine.step(StepInput("task_request", turn=0,
                                              context_summary="我答应帮你查资料"))
                engine.step(StepInput("task_request", turn=1,
                                      context_summary="我答应帮你查资料"))
            self.assertEqual(first.memories, [])
            self.assertEqual(memory.size(run_id), 1)

    def test_audit_records_admission(self):
        with tempfile.TemporaryDirectory() as td:
            from chubbyfish.audit import AuditLogger
            from chubbyfish.memory import PersonalityMemory

            path = Path(td) / "audit.jsonl"
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            with PersonalityEngine(CFG, seed=5, audit_path=path, memory=memory) as engine:
                engine.step(StepInput("task_request", turn=0, context_summary="记住，我不喜欢被催"))
            row = AuditLogger.read(path)[0]
            self.assertEqual(row["memory_admission"]["decision"], "STORE")
            self.assertTrue(row["memory_admission"]["forced"])
            self.assertEqual(row["memory_admission"]["forced_reason"], "explicit_remember")


if __name__ == "__main__":
    unittest.main()
