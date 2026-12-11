import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chubbyfish.memory import PersonalityMemory

TIERS = {
    "enabled": True,
    "default": "stm",
    "stm_ttl_seconds": 3600,
    "promote_min_importance": 7.0,
    "promote_min_accesses": 2,
    "promote_loop": True,
    "boosts": {"working": 0.4, "stm": 0.15, "ltm": 0.0, "archive": -100.0, "legacy": 0.0},
}


class MemoryTierTest(unittest.TestCase):
    def test_new_rows_carry_tier_and_expiry(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
            row = memory.add(
                "s1", 0, "答应帮你查资料", "deliberate",
                tier="stm", expires_at=expires,
            )
            self.assertEqual(row["tier"], "stm")
            self.assertEqual(row["expires_at"], expires)
            self.assertTrue(memory.verify("s1")["ok"])

    def test_legacy_rows_remain_valid(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            row = memory.add("s1", 0, "旧记忆", "probe")
            self.assertNotIn("tier", row)
            self.assertTrue(memory.verify("s1")["ok"])

    def test_expired_stm_is_archived_not_deleted(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
            row = memory.add("s1", 0, "临时事件", "probe", tier="stm", expires_at=old)
            result = memory.tier_maintenance("s1", TIERS)
            self.assertEqual(result["archived"], 1)
            self.assertEqual(memory.size("s1"), 1)
            self.assertEqual(row["tier"], "archive")
            self.assertEqual(row["status"], "archived")
            self.assertTrue(memory.verify("s1")["ok"])

    def test_important_stm_promotes_to_ltm(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
            row = memory.add(
                "s1", 0, "重要承诺", "deliberate", importance=8.5,
                tier="stm", expires_at=expires,
            )
            result = memory.tier_maintenance("s1", TIERS)
            self.assertEqual(result["promoted"], 1)
            self.assertEqual(row["tier"], "ltm")
            self.assertNotIn("expires_at", row)
            self.assertTrue(memory.verify("s1")["ok"])
            self.assertEqual(memory.tier_maintenance("s1", TIERS)["promoted"], 0)

    def test_expired_stm_is_not_recalled(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
            memory.add("s1", 0, "资料放在邮箱", "probe", tier="stm", expires_at=old)
            memory.add("s1", 1, "资料在桌面", "probe", tier="ltm")
            cfg = {
                "enabled": True, "threshold": -10.0, "scale": 0.25,
                "decay": 0.5, "noise": 0.0, "semantic_weight": 1.0,
                "importance_weight": 0.15, "max_accesses": 20,
                "tiers": TIERS,
            }
            recalled = memory.recall_activated("s1", "资料", 2, activation_cfg=cfg)
            texts = [row["text"] for row in recalled]
            self.assertIn("资料在桌面", texts)
            self.assertNotIn("资料放在邮箱", texts)


if __name__ == "__main__":
    unittest.main()
