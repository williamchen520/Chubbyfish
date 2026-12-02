import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from chubbyfish import attention, perception
from service.core import ChubbyService


class PerceptionTest(unittest.TestCase):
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

    def test_redaction_consent_and_ttl(self):
        row = perception.normalize({
            "app": "Code", "title": "engine.py",
            "text": "token=sk-abcdefghijklmnop",
            "consent": "explicit", "ttl_seconds": 60,
        })
        self.assertIn("[REDACTED]", row["text"])
        with self.assertRaises(ValueError):
            perception.normalize({"app": "Code", "consent": "implicit"})
        old = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat(timespec="seconds")
        self.assertEqual(perception.active([{**row, "captured_at": old}]), [])

    def test_screen_reaches_attention_and_prompt(self):
        self.service.perception_update({
            "session_id": "screen-session",
            "observation": {
                "app": "Code", "title": "engine.py",
                "text": "Traceback KeyError", "consent": "explicit",
            },
        })
        candidates = attention.candidates(percepts=self.service.perception_get({
            "session_id": "screen-session",
        })["percepts"])
        self.assertIn("screen", [row["kind"] for row in candidates])
        result = self.service.decide({
            "session_id": "screen-session", "personality": "mao", "text": "看看这个",
        })
        self.assertIn("【屏幕】", result["chat_directive"])
        self.assertTrue(result["percepts"])


if __name__ == "__main__":
    unittest.main()
