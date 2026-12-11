import tempfile
import unittest
from pathlib import Path

from chubbyfish.session_memory import SessionMemoryStore
from service.core import ChubbyService


class SessionMemoryTest(unittest.TestCase):
    def test_update_inherits_and_increments(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionMemoryStore(Path(td) / "sessions.jsonl")
            first = store.update("mao", "s1", {
                "agenda": ["梳理这周"],
                "homework": ["每天散步十分钟"],
            })
            second = store.update("mao", "s1", {"topics": ["工作压力"]})
            self.assertEqual(first["version"], 1)
            self.assertEqual(second["version"], 2)
            self.assertEqual(second["agenda"], ["梳理这周"])
            self.assertEqual(second["homework"][0]["status"], "open")
            self.assertTrue(second["not_a_diagnosis"])

    def test_close_writes_capsule_and_status(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionMemoryStore(Path(td) / "sessions.jsonl")
            closed = store.close(
                "mao", "s1", "这次主要谈了工作压力。",
                next_steps=["下次确认睡眠"],
            )
            self.assertEqual(closed["status"], "closed")
            self.assertEqual(closed["capsule"], "这次主要谈了工作压力。")
            self.assertEqual(closed["next_steps"], ["下次确认睡眠"])
            self.assertIn("closed_at", closed)
            self.assertEqual(len(store.history("mao", "s1")), 1)

    def test_empty_capsule_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionMemoryStore(Path(td) / "sessions.jsonl")
            with self.assertRaises(ValueError):
                store.close("mao", "s1", "   ")

    def test_unknown_homework_status_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionMemoryStore(Path(td) / "sessions.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {
                    "homework": [{"text": "x", "status": "later"}],
                })

    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            row = service.session_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"agenda": ["聊聊今天"]},
            })
            self.assertEqual(row["version"], 1)
            closed = service.session_close({
                "personality": "mao", "session_id": "s1",
                "capsule": "短会话", "next_steps": ["继续"],
            })
            self.assertEqual(closed["status"], "closed")
            got = service.session_get({"personality": "mao", "session_id": "s1"})
            self.assertEqual(got["session_memory"]["capsule"], "短会话")
            service.store.close()


if __name__ == "__main__":
    unittest.main()
