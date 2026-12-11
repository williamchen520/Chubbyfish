import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chubbyfish.memory import PersonalityMemory, StructMem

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


    def test_tiered_recall_honours_quota(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "资料旧记忆", "probe")
            memory.add("s1", 1, "资料短期", "probe", tier="stm")
            memory.add("s1", 2, "资料长期", "probe", tier="ltm")
            cfg = {
                "enabled": True, "threshold": -10.0, "scale": 0.25,
                "decay": 0.5, "noise": 0.0, "semantic_weight": 1.0,
                "importance_weight": 0.15, "max_accesses": 20,
                "tiers": {
                    **TIERS,
                    "quota": {"stm": 1, "ltm": 1, "legacy": 1},
                },
            }
            rows = memory.recall_tiered("s1", "资料", 3, k=3, activation_cfg=cfg)
            self.assertEqual(len(rows), 3)
            self.assertEqual({row.get("tier") for row in rows}, {"stm", "ltm", None})


    def test_ltm_survives_session_cap(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl", max_per_session=3)
            steady = memory.add("s1", 0, "长期承诺", "deliberate", tier="ltm")
            for turn in range(1, 7):
                memory.add("s1", turn, f"短期闲聊 {turn}", "probe", tier="stm")
            texts = [row["text"] for row in memory._cache["s1"]]
            self.assertIn("长期承诺", texts)
            self.assertEqual(len(texts), 3)
            self.assertIn(steady["memory_id"], {row["memory_id"] for row in memory._cache["s1"]})


    def test_explicit_correction_supersedes_old_fact(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            old = memory.add("s1", 0, "用户的电话是 123", "probe", tier="ltm")
            new = memory.add("s1", 1, "用户的电话改成 456", "probe", tier="ltm")
            result = memory.resolve_conflicts(
                "s1", {"enabled": True, "min_overlap": 0.15}, [new["memory_id"]]
            )
            self.assertEqual(result["superseded"], 1)
            self.assertEqual(old["status"], "superseded")
            self.assertEqual(old["superseded_by"], new["memory_id"])
            self.assertTrue(memory.verify("s1")["ok"])


    def test_provenance_fields_round_trip_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            row = memory.add(
                "s1", 0, "用户亲口说的偏好", "probe", tier="ltm",
                source_kind="user", confidence=1.0, validated=True,
                autobio_level="specific",
            )
            self.assertEqual(row["source_kind"], "user")
            self.assertEqual(row["confidence"], 1.0)
            self.assertTrue(row["validated"])
            self.assertEqual(row["autobio_level"], "specific")
            self.assertTrue(memory.verify("s1")["ok"])

    def test_legacy_row_has_no_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            row = memory.add("s1", 0, "旧记忆", "probe")
            self.assertNotIn("source_kind", row)
            self.assertTrue(memory.verify("s1")["ok"])

    def test_summary_is_invalidated_when_source_event_archives(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            struct = StructMem(
                memory,
                extractor=lambda text: {"factual": [text], "relational": []},
                summary_window_seconds=3600,
                min_events=1,
                default_tier="stm",
                stm_ttl_seconds=3600,
            )
            event = struct.record("s1", 0, "临时事件")
            self.assertEqual(struct.consolidate("s1")["created"], 1)
            old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
            with memory._lock:
                memory._ensure_loaded()
                for row in memory._cache["s1"]:
                    if row.get("event_id") == event["event_id"]:
                        row["expires_at"] = old
            result = memory.tier_maintenance("s1", TIERS)
            self.assertEqual(result["archived"], 1)
            self.assertIn(event["event_id"], result["archived_event_ids"])
            struct.invalidate_summaries("s1", result["archived_event_ids"], "stm_expired")
            summaries = struct.summary_store.list("s1")
            self.assertEqual(summaries[0]["status"], "stale")
            self.assertEqual(struct.summary_store.covered_event_ids("s1"), set())
            self.assertEqual(struct.summary_store.search("s1", "临时事件"), [])


if __name__ == "__main__":
    unittest.main()
