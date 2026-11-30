import json
import tempfile
import unittest
from pathlib import Path

from chubbyfish.audit import AuditLogger


class AuditChainTest(unittest.TestCase):
    def test_chain_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            logger = AuditLogger(path, run_id="r1", config_digest="d", personality_id="p")
            logger.write({"turn": 0, "sampled": "soothe"})
            logger.write({"turn": 1, "sampled": "terse"})
            logger.close()
            result = AuditLogger.verify_chain(path)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["hashed"], 2)
            rows = AuditLogger.read(path)
            self.assertEqual(rows[1]["prev_hash"], rows[0]["hash"])

    def test_tampering_breaks_chain(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            logger = AuditLogger(path, run_id="r1", config_digest="d", personality_id="p")
            logger.write({"turn": 0, "sampled": "soothe"})
            logger.close()
            row = json.loads(path.read_text(encoding="utf-8").strip())
            row["sampled"] = "banter"
            path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            result = AuditLogger.verify_chain(path)
            self.assertFalse(result["ok"])
            self.assertEqual(result["reason"], "digest mismatch")

    def test_legacy_rows_are_counted(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            path.write_text(json.dumps({"run_id": "old", "turn": 0}) + "\n", encoding="utf-8")
            logger = AuditLogger(path, run_id="r1", config_digest="d", personality_id="p")
            logger.write({"turn": 1, "sampled": "soothe"})
            logger.close()
            result = AuditLogger.verify_chain(path)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["legacy"], 1)
            self.assertEqual(result["hashed"], 1)


if __name__ == "__main__":
    unittest.main()
