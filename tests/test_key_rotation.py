import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet

from chubbyfish import crypto
from chubbyfish.audit import AuditLogger
from chubbyfish.memory import PersonalityMemory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import rotate_data_key  # noqa: E402


class KeyRotationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.key_path = self.root / "data.key"
        self.env = mock.patch.dict(os.environ, {
            "CHUBBYFISH_DATA_KEY_FILE": str(self.key_path),
        }, clear=False)
        self.env.start()
        os.environ.pop("CHUBBYFISH_DATA_KEY", None)
        crypto.reset_cache()

    def tearDown(self):
        self.env.stop()
        crypto.reset_cache()
        self.tmp.cleanup()

    def test_rotation_reencrypts_and_rebuilds_chain(self):
        old_key = crypto.load_key(create=True)
        audit_path = self.root / "audit.jsonl"
        memory_path = self.root / "memory.jsonl"
        logger = AuditLogger(audit_path, run_id="r1", config_digest="d", personality_id="p")
        logger.write({"turn": 0, "context_summary": "秘密"})
        logger.close()
        PersonalityMemory(memory_path).add("s1", 0, "答应帮你查资料", "deliberate")

        old = sys.argv
        try:
            sys.argv = [
                "rotate_data_key.py",
                "--audit", str(audit_path),
                "--memory", str(memory_path),
                "--backup-dir", str(self.root / "backups"),
                "--apply",
            ]
            self.assertEqual(rotate_data_key.main(), 0)
        finally:
            sys.argv = old

        crypto.reset_cache()
        new_key = crypto.load_key(create=False)
        self.assertNotEqual(old_key, new_key)
        self.assertEqual(AuditLogger.read(audit_path)[0]["context_summary"], "秘密")
        self.assertTrue(AuditLogger.verify_chain(audit_path)["ok"])
        raw = memory_path.read_text(encoding="utf-8")
        row = json.loads(raw.strip())
        self.assertEqual(crypto.decrypt_text_with(row["text"], new_key), "答应帮你查资料")
        with self.assertRaises(crypto.CryptoError):
            crypto.decrypt_text_with(row["text"], old_key)
        self.assertTrue((self.root / "backups").exists())


if __name__ == "__main__":
    unittest.main()
