import tempfile
import time
import unittest
from pathlib import Path

from chubbyfish.memory import PersonalityMemory, StructMem
from service.app import ChubbyService


def extractor(text: str):
    if "谢谢" in text:
        return {
            "factual": [{"text": "主人帮了阿微", "occurred_at": "2026-12-04"}],
            "relational": ["阿微感谢主人"],
        }
    return {"factual": [{"text": text}]}


class StructMemTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.memory = PersonalityMemory(Path(self.td.name) / "memory.jsonl")
        self.struct = StructMem(
            self.memory,
            extractor=extractor,
            summary_window_seconds=60,
            min_events=1,
        )

    def tearDown(self):
        self.td.cleanup()

    def _set_time(self, session_id, event_id, when):
        with self.memory._lock:
            self.memory._ensure_loaded()
            for row in self.memory._cache.get(session_id, []):
                if str(row.get("event_id")) == str(event_id):
                    row["created_at"] = float(when)

    def test_record_binds_fact_and_relation_to_one_event(self):
        result = self.struct.record("s1", 0, "谢谢，你帮我查资料", source_message_id="m1")
        self.assertTrue(result["event_id"].startswith("sm_"))
        self.assertEqual(len(result["entries"]), 2)
        self.assertEqual(result["counts"], {"factual": 1, "relational": 1})

        rows = self.struct.event_rows("s1", result["event_id"])
        self.assertEqual({row["entry_type"] for row in rows}, {"factual", "relational"})
        self.assertEqual({row["event_id"] for row in rows}, {result["event_id"]})
        self.assertEqual({row["source_message_id"] for row in rows}, {"m1"})
        self.assertTrue(any(row.get("occurred_at") == "2026-12-04" for row in rows))

    def test_record_is_idempotent(self):
        first = self.struct.record("s1", 0, "同一句话")
        second = self.struct.record("s1", 0, "同一句话")
        self.assertEqual(first["event_id"], second["event_id"])
        self.assertEqual(second["reason"], "already_recorded")
        self.assertEqual(len(self.struct.event_rows("s1", first["event_id"])), 1)

    def test_summary_uses_only_historical_seeds(self):
        old = self.struct.record("s1", 0, "旧事件：资料在邮箱")
        now = time.time()
        self._set_time("s1", old["event_id"], now - 100)
        self.struct.consolidate("s1")

        current = self.struct.record("s1", 1, "当前事件：资料还没找到")
        future = self.struct.record("s1", 2, "未来事件：资料后来找到了")
        self._set_time("s1", current["event_id"], now)
        self._set_time("s1", future["event_id"], now + 100)

        captured = {}

        def summarizer(buffer_events, seed_events):
            captured["buffer"] = [row["event_id"] for row in buffer_events]
            captured["seeds"] = [row["event_id"] for row in seed_events]
            return "当前事件和旧资料有关"

        result = self.struct.consolidate("s1", summarizer=summarizer)
        self.assertEqual(result["created"], 1)
        summary = result["summary"]
        self.assertEqual(summary["event_ids"], [current["event_id"]])
        self.assertIn(old["event_id"], summary["seed_event_ids"])
        self.assertNotIn(future["event_id"], summary["seed_event_ids"])
        self.assertEqual(captured["buffer"], [current["event_id"]])
        self.assertIn(old["event_id"], captured["seeds"])
        self.assertNotIn(future["event_id"], captured["seeds"])

    def test_consolidate_is_idempotent(self):
        first = self.struct.record("s1", 0, "第一件事")
        second = self.struct.record("s1", 1, "第二件事")
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(self.struct.consolidate("s1")["created"], 1)
        self.assertEqual(self.struct.consolidate("s1")["created"], 0)
        self.assertEqual(len(self.struct.summary_store.list("s1")), 1)

    def test_event_binding_is_covered_by_payload_mac(self):
        result = self.struct.record("s1", 0, "一条事件")
        self.assertTrue(self.memory.verify("s1")["ok"])
        for row in self.memory._cache["s1"]:
            if row.get("event_id") == result["event_id"]:
                row["event_id"] = "sm_tampered"
        self.memory._flush()
        self.assertFalse(self.memory.verify("s1")["ok"])

    def test_recall_expands_event_neighbors_and_summaries(self):
        result = self.struct.record("s1", 0, "谢谢，你帮我查资料")
        self.struct.consolidate("s1")
        recalled = self.struct.recall("s1", "主人", k=1)
        self.assertTrue(recalled["entries"])
        self.assertEqual(
            {row["entry_type"] for row in recalled["entries"]},
            {"factual", "relational"},
        )
        self.assertTrue(all(row["event_id"] == result["event_id"] for row in recalled["entries"]))
        self.assertIn("事件记忆", self.struct.format_context(recalled))


if __name__ == "__main__":
    unittest.main()


class StructMemServiceTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        root = Path(self.td.name)
        self.service = ChubbyService(
            db_path=root / "sessions.db",
            audit_path=root / "audit.jsonl",
            memory_path=root / "memory.jsonl",
            auth_token="",
        )
        cfg = self.service.config("chubby_calm")
        cfg.raw.setdefault("memory", {}).setdefault("structmem", {})["enabled"] = True
        cfg.raw["memory"]["structmem"].update({
            "summary_gap_seconds": 60,
            "min_events": 2,
            "summary_window_seconds": 3600,
        })

    def tearDown(self):
        self.service.store.close()
        self.td.cleanup()

    def test_decide_records_event_and_consolidates(self):
        first = self.service.decide({
            "personality": "chubby_calm",
            "text": "谢谢，你帮我查资料",
            "context_summary": "谢谢，你帮我查资料",
            "message_id": "m1",
        })
        self.assertIsNotNone(first["structmem"])
        self.assertTrue(first["structmem"]["event"]["event_id"].startswith("sm_"))
        self.assertEqual(first["structmem"]["event"]["counts"]["relational"], 1)

        second = self.service.decide({
            "session_id": first["session_id"],
            "text": "资料还没找到",
            "context_summary": "资料还没找到",
            "elapsed_seconds": 120,
            "message_id": "m2",
        })
        self.assertIsNotNone(second["structmem"]["summary"])
        self.assertEqual(second["structmem"]["summary"]["created"], 1)
        self.assertEqual(self.service.memory.size(first["session_id"]), 3)
