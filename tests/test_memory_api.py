import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from service.core import ChubbyService


class MemoryApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            rate_limit_per_minute=0,
            global_per_minute=0,
            auth_token="test-token",
        )
        cfg = self.service.config("chubby_calm")
        cfg.raw["memory"]["activation"]["enabled"] = False

    def tearDown(self):
        self.service.store.close()
        self.tmp.cleanup()

    def test_admit_forced_memory_then_recall(self):
        result = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "记住，我不喜欢被催",
            "turn": 1,
        })
        self.assertEqual(result["decision"], "STORE")
        self.assertTrue(result["stored"])
        self.assertEqual(result["admission"]["forced_reason"], "explicit_remember")

        recalled = self.service.memory_recall({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "被催",
            "turn": 2,
        })
        self.assertGreaterEqual(recalled["count"], 1)
        self.assertIn("被催", recalled["memories"][0]["text"])

    def test_duplicate_reinforces_instead_of_adding(self):
        payload = {
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "记住，我不喜欢被催",
            "turn": 1,
        }
        self.assertTrue(self.service.memory_admit(payload)["stored"])
        second = self.service.memory_admit({**payload, "turn": 2})
        self.assertEqual(second["decision"], "STORE")
        self.assertFalse(second["stored"])
        self.assertEqual(second["duplicate_of"], 1)
        self.assertEqual(self.service.memory.size("s1"), 1)

    def test_non_memorable_is_skipped(self):
        result = self.service.memory_admit({
            "session_id": "s1",
            "text": "今天天气不错",
            "turn": 1,
        })
        self.assertEqual(result["decision"], "SKIP")
        self.assertFalse(result["stored"])

    def test_missing_fields_are_rejected(self):
        with self.assertRaises(Exception):
            self.service.memory_recall({"session_id": "s1"})
        with self.assertRaises(Exception):
            self.service.memory_admit({"text": "记住"})

    def test_affect_tick_advances_without_a_decision(self):
        first = self.service.affect_tick({"session_id": "s1", "dt_turns": 1})
        self.assertIn("valence", first["affect"])
        self.assertEqual(first["label"], "neutral")
        self.assertIn("warmth", first["style"])
        self.assertIn("trust", first["relationship"])
        self.assertIn("mode", first)

    def test_decide_persists_extended_engine_state(self):
        self.service.decide({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "帮我查资料",
            "context_summary": "帮我查资料",
        })
        stored = self.service.store.get("s1")
        self.assertIsNotNone(stored)
        state = stored["state"]
        self.assertIn("goals", state)
        self.assertIn("last_appraisal", state)
        self.assertIn("state_particles", state)

    def test_decide_consolidates_memories_after_a_long_gap(self):
        first = self.service.decide({
            "session_id": "s-gap",
            "personality": "chubby_calm",
            "text": "你好",
        })
        self.service.memory.add("s-gap", 0, "alpha beta", "probe")
        self.service.memory.add("s-gap", 1, "alpha gamma", "probe")
        old = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat(timespec="seconds")
        self.service.store._conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE session_id = ?", (old, "s-gap")
        )
        self.service.store._conn.commit()
        second = self.service.decide({
            "session_id": "s-gap",
            "personality": "chubby_calm",
            "text": "又见面了",
        })
        self.assertIsNotNone(second["consolidation"])
        self.assertGreaterEqual(second["consolidation"]["created"], 1)
        self.assertTrue(
            any(row.get("kind") == "consolidated" for row in self.service.memory._cache["s-gap"])
        )

    def test_decide_accepts_event_envelope_timestamps(self):
        result = self.service.decide({
            "session_id": "s-envelope",
            "personality": "chubby_calm",
            "text": "你不必理我",
            "events": [{
                "type": "user_hostility",
                "intensity": 1.0,
                "occurred_at": "2026-12-01T09:00:00+08:00",
                "recorded_at": "2026-12-01T10:00:00+08:00",
                "source": "import",
                "sequence": 3,
                "event_id": "evt-api",
            }],
        })
        rows = self.service.audit(result["session_id"], limit=1)
        event = rows[0]["events"][0]
        self.assertEqual(event["event_id"], "evt-api")
        self.assertEqual(event["occurred_at"], "2026-12-01T09:00:00+08:00")
        self.assertEqual(event["recorded_at"], "2026-12-01T10:00:00+08:00")

    def test_decide_fast_forwards_from_updated_at(self):
        first = self.service.decide({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "你真是个废物",
            "events": [{"type": "user_hostility", "intensity": 1.0}],
        })
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
        self.service.store._conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE session_id = ?", (old, "s1")
        )
        self.service.store._conn.commit()
        second = self.service.decide({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "帮我查资料",
        })
        self.assertGreaterEqual(second["elapsed_seconds"], 3500)
        self.assertLessEqual(second["elapsed_seconds"], 3700)
        self.assertLess(abs(second["affect"]["valence"]), abs(first["affect"]["valence"]))

    def test_correct_supersedes_old_memory(self):
        first = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "记住，我喜欢咖啡",
            "turn": 1,
            "memory_key": "preferred_drink",
        })
        self.assertTrue(first["stored"])
        corrected = self.service.memory_correct({
            "session_id": "s1",
            "personality": "chubby_calm",
            "memory_key": "preferred_drink",
            "text": "记住，我现在喜欢茶",
            "turn": 2,
        })
        self.assertEqual(corrected["decision"], "CORRECTED")
        recalled = self.service.memory_recall({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "咖啡",
            "turn": 3,
        })
        self.assertEqual(recalled["count"], 0)

    def test_force_imports_non_memorable_and_key_conflicts(self):
        first = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "用户偏好简洁回复",
            "turn": 1,
            "memory_key": "reply_style",
            "force": True,
            "memory_reason": "migration",
        })
        self.assertEqual(first["decision"], "STORE")
        self.assertTrue(first["stored"])
        same = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "用户偏好简洁回复",
            "turn": 2,
            "memory_key": "reply_style",
        })
        self.assertFalse(same["stored"])
        conflict = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "用户偏好长回复",
            "turn": 3,
            "memory_key": "reply_style",
        })
        self.assertEqual(conflict["decision"], "CONFLICT")

    def test_delete_by_key(self):
        first = self.service.memory_admit({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "记住，我不喜欢被催",
            "turn": 1,
            "memory_key": "no_rush",
        })
        self.assertTrue(first["stored"])
        deleted = self.service.memory_delete({
            "session_id": "s1",
            "memory_key": "no_rush",
        })
        self.assertTrue(deleted["deleted"])
        recalled = self.service.memory_recall({
            "session_id": "s1",
            "personality": "chubby_calm",
            "text": "被催",
            "turn": 2,
        })
        self.assertEqual(recalled["count"], 0)

    def test_delete_and_correct_write_sync_outbox(self):
        self.service.memory_admit({
            "session_id": "s1",
            "text": "记住，我喜欢咖啡",
            "turn": 1,
            "memory_key": "drink",
        })
        self.service.memory_correct({
            "session_id": "s1",
            "memory_key": "drink",
            "text": "记住，我现在喜欢茶",
            "turn": 2,
        })
        self.service.memory_delete({"session_id": "s1", "memory_key": "drink"})
        lines = [json.loads(line) for line in self.service.memory_sync_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([line["action"] for line in lines], ["correct", "delete"])
        self.assertEqual(lines[0]["memory_key"], "drink")
        self.assertTrue(lines[1]["event_id"])


if __name__ == "__main__":
    unittest.main()
