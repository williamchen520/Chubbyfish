import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import redact_history  # noqa: E402


class RedactHistoryTest(unittest.TestCase):
    def test_dry_run_reports_but_does_not_change_files(self):
        with tempfile.TemporaryDirectory() as td:
            audit = Path(td) / "audit.jsonl"
            memory = Path(td) / "memory.jsonl"
            audit.write_text(
                json.dumps({"context_summary": "mail a@b.com"}, ensure_ascii=False) + "\n"
                + json.dumps({"context_summary": "普通对话"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            memory.write_text(
                json.dumps({"text": "电话 13800138000"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            results = [
                redact_history._redact_rows(audit, redact_history.AUDIT_FIELDS, False, Path(td) / "bak"),
                redact_history._redact_rows(memory, ("text",), False, Path(td) / "bak"),
            ]
            self.assertEqual([item["changed"] for item in results], [1, 1])
            self.assertIn("a@b.com", audit.read_text(encoding="utf-8"))
            self.assertIn("13800138000", memory.read_text(encoding="utf-8"))

    def test_apply_redacts_and_keeps_backup(self):
        with tempfile.TemporaryDirectory() as td:
            audit = Path(td) / "audit.jsonl"
            memory = Path(td) / "memory.jsonl"
            audit.write_text(
                json.dumps({"context_summary": "mail a@b.com"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            memory.write_text(
                json.dumps({"text": "电话 13800138000"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            backup = Path(td) / "bak"
            redact_history._redact_rows(audit, redact_history.AUDIT_FIELDS, True, backup)
            redact_history._redact_rows(memory, ("text",), True, backup)
            self.assertNotIn("a@b.com", audit.read_text(encoding="utf-8"))
            self.assertNotIn("13800138000", memory.read_text(encoding="utf-8"))
            self.assertTrue(list(backup.glob("audit.jsonl.*.bak")))
            self.assertTrue(list(backup.glob("memory.jsonl.*.bak")))


if __name__ == "__main__":
    unittest.main()
