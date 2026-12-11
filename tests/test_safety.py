import tempfile
import unittest
from pathlib import Path

from chubbyfish import safety
from chubbyfish.safety import SafetyPlanStore
from service.core import ChubbyService


class SafetyTest(unittest.TestCase):
    def test_ordinary_fatigue_is_not_labelled(self):
        result = safety.assess("今天有点累，想早点休息")
        self.assertEqual(result["level"], "none")
        self.assertFalse(result["requires_human"])

    def test_explicit_self_harm_is_high_or_imminent(self):
        high = safety.assess("我不想活了")
        self.assertIn(high["level"], {"high", "imminent"})
        self.assertTrue(high["requires_human"])
        imminent = safety.assess("我现在就自杀")
        self.assertEqual(imminent["level"], "imminent")
        self.assertTrue(imminent["not_a_diagnosis"])

    def test_harm_to_others_requires_human(self):
        result = safety.assess("我想伤害别人")
        self.assertEqual(result["level"], "high")
        self.assertTrue(result["requires_human"])

    def test_plan_versions_and_retains_fields(self):
        with tempfile.TemporaryDirectory() as td:
            store = SafetyPlanStore(Path(td) / "plans.jsonl")
            first = store.update("mao", "s1", {
                "warning_signs": ["睡不着"],
                "contacts": ["朋友小林"],
            })
            second = store.update("mao", "s1", {
                "coping_strategies": ["散步"],
            })
            self.assertEqual(first["version"], 1)
            self.assertEqual(second["version"], 2)
            self.assertEqual(second["warning_signs"], ["睡不着"])
            self.assertEqual(second["coping_strategies"], ["散步"])
            self.assertEqual(len(store.history("mao", "s1")), 2)

    def test_unknown_field_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = SafetyPlanStore(Path(td) / "plans.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"diagnosis": "x"})

    def test_service_round_trip_and_decide_marks_safety(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            result = service.decide({
                "session_id": "s1", "personality": "mao",
                "text": "我现在就自杀",
            })
            self.assertEqual(result["safety"]["level"], "imminent")
            plan = service.safety_plan_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"contacts": ["120"]},
            })
            self.assertEqual(plan["version"], 1)
            self.assertTrue(plan["user_owned"])
            service.store.close()


if __name__ == "__main__":
    unittest.main()
