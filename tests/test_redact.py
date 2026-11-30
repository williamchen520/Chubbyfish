import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish.audit import AuditLogger
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import PersonalityEngine
from chubbyfish.memory import PersonalityMemory
from chubbyfish.redact import redact_text
from chubbyfish.types import StepInput


class RedactTest(unittest.TestCase):
    def test_masks_credentials_and_direct_identifiers(self):
        text = "key sk-abcdefgh12345678 mail a@b.com phone 13800138000 id 11010519491231002X"
        masked = redact_text(text)
        for raw in ("sk-abcdefgh12345678", "a@b.com", "13800138000", "11010519491231002X"):
            self.assertNotIn(raw, masked)
        self.assertIn("[redacted:api_key]", masked)
        self.assertIn("[redacted:email]", masked)
        self.assertIn("[redacted:phone]", masked)

    def test_ordinary_chinese_is_unchanged(self):
        text = "我答应过帮你查资料，不要催我"
        self.assertEqual(redact_text(text), text)

    def test_can_be_disabled(self):
        self.assertEqual(redact_text("a@b.com", enabled=False), "a@b.com")

    def test_audit_and_memory_store_redacted_text(self):
        cfg = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
        with tempfile.TemporaryDirectory() as td:
            audit_path = Path(td) / "audit.jsonl"
            with PersonalityEngine(cfg, seed=1, audit_path=audit_path) as engine:
                engine.step(StepInput("casual_chat", turn=0, context_summary="mail a@b.com"))
            rows = AuditLogger.read(audit_path)
            self.assertTrue(rows)
            dumped = json.dumps(rows, ensure_ascii=False)
            self.assertNotIn("a@b.com", dumped)
            self.assertIn("[redacted:email]", dumped)

            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add("s1", 0, "答应过发到 a@b.com", "probe")
            stored = (Path(td) / "memory.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("a@b.com", stored)
            from chubbyfish.crypto import decrypt_text

            row = json.loads(stored.strip())
            self.assertIn("[redacted:email]", decrypt_text(row["text"]))


if __name__ == "__main__":
    unittest.main()
