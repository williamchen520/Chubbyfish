import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet

from chubbyfish import crypto
from chubbyfish.audit import AuditLogger
from chubbyfish.memory import PersonalityMemory


class CryptoTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        self.env = mock.patch.dict(os.environ, {"CHUBBYFISH_DATA_KEY": self.key}, clear=False)
        self.env.start()
        crypto.reset_cache()

    def tearDown(self):
        self.env.stop()
        crypto.reset_cache()

    def test_roundtrip_and_prefix(self):
        token = crypto.encrypt_text("秘密")
        self.assertTrue(token.startswith(crypto.PREFIX))
        self.assertEqual(crypto.decrypt_text(token), "秘密")
        self.assertEqual(crypto.decrypt_text("plain"), "plain")
        self.assertEqual(crypto.encrypt_text(token), token)

    def test_wrong_key_raises(self):
        token = crypto.encrypt_text("秘密")
        other = Fernet.generate_key().decode("ascii")
        with mock.patch.dict(os.environ, {"CHUBBYFISH_DATA_KEY": other}):
            crypto.reset_cache()
            with self.assertRaises(crypto.CryptoError):
                crypto.decrypt_text(token)

    def test_memory_encrypted_on_disk(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "memory.jsonl"
            memory = PersonalityMemory(path)
            memory.add("s1", 1, "答应帮你查资料", "deliberate")
            raw = path.read_text(encoding="utf-8")
            self.assertIn(crypto.PREFIX, raw)
            self.assertNotIn("答应帮你查资料", raw)
            self.assertEqual(memory.recall("s1", "资料")[0]["text"], "答应帮你查资料")

    def test_audit_encrypted_on_disk_and_readable(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            logger = AuditLogger(path, run_id="r1", config_digest="d", personality_id="p")
            logger.write({"turn": 0, "context_summary": "用户说了秘密"})
            logger.close()
            raw = path.read_text(encoding="utf-8")
            self.assertIn(crypto.PREFIX, raw)
            self.assertNotIn("用户说了秘密", raw)
            self.assertEqual(AuditLogger.read(path)[0]["context_summary"], "用户说了秘密")
            self.assertTrue(AuditLogger.verify_chain(path)["ok"])


if __name__ == "__main__":
    unittest.main()
