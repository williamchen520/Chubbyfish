import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from service.core import ChubbyService


class IntentionTest(unittest.TestCase):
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

    def tearDown(self):
        self.service.store.close()
        self.tmp.cleanup()

    def test_due_intention_persists_and_reaches_prompt(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
        created = self.service.intention_update({
            "personality": "mao",
            "action": "create",
            "text": "提醒主人交报告",
            "due_at": past,
        })
        self.assertEqual(created["intention"]["status"], "open")
        listed = self.service.intention_list({"personality": "mao"})
        self.assertEqual(len(listed["intentions"]), 1)
        self.assertEqual(len(listed["due"]), 1)

        result = self.service.decide({
            "personality": "mao",
            "text": "我回来了",
        })
        self.assertEqual(len(result["intentions_due"]), 1)
        self.assertIn("提醒主人交报告", result["chat_directive"])

    def test_complete_intention_removes_it_from_due(self):
        created = self.service.intention_update({
            "personality": "mao",
            "action": "create",
            "text": "帮主人查资料",
            "due_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds"),
        })
        intention_id = created["intention"]["id"]
        done = self.service.intention_update({
            "personality": "mao",
            "action": "complete",
            "id": intention_id,
        })
        self.assertEqual(done["intention"]["status"], "done")
        self.assertEqual(self.service.intention_list({"personality": "mao"})["due"], [])

    def test_intention_survives_service_restart(self):
        self.service.intention_update({
            "personality": "mao",
            "action": "create",
            "text": "三天后提醒主人",
            "due_at": "2030-01-01T09:00:00+08:00",
        })
        self.service.store.close()
        reopened = ChubbyService(
            db_path=Path(self.tmp.name) / "sessions.db",
            audit_path=Path(self.tmp.name) / "audit.jsonl",
            memory_path=Path(self.tmp.name) / "memory.jsonl",
            rate_limit_per_minute=0,
            global_per_minute=0,
            auth_token="test-token",
        )
        try:
            rows = reopened.intention_list({"personality": "mao"})["intentions"]
            self.assertEqual(rows[0]["text"], "三天后提醒主人")
            self.assertEqual(rows[0]["due_at"], "2030-01-01T09:00:00+08:00")
        finally:
            reopened.store.close()


if __name__ == "__main__":
    unittest.main()
