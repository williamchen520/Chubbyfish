import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "metrics"))

import rare_choices  # noqa: E402


class RareChoicesFilterTest(unittest.TestCase):
    def test_upstream_safety_markers(self):
        self.assertTrue(rare_choices.is_upstream_safety_refusal({
            "error": "This turn failed DeepSeek refused to answer under its content safety review",
        }))
        self.assertTrue(rare_choices.is_upstream_safety_refusal({
            "alerts": ["upstream_safety: content policy"],
        }))
        self.assertFalse(rare_choices.is_upstream_safety_refusal({
            "states": {"safety": 0.3},
            "error": "timeout",
        }))

    def test_safety_rows_are_excluded_from_rare_queue(self):
        with tempfile.TemporaryDirectory() as td:
            audit = Path(td) / "audit.jsonl"
            out = Path(td) / "rare.md"
            rows = [
                {"run_id": "a", "turn": 0, "scenario": "casual_chat", "sampled": "banter",
                 "probs": {"banter": 0.01}},
                {"run_id": "b", "turn": 0, "scenario": "casual_chat", "sampled": "probe",
                 "probs": {"probe": 0.01},
                 "error": "This turn failed DeepSeek refused to answer under its content safety review"},
            ]
            audit.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            old = sys.argv
            try:
                sys.argv = ["rare_choices.py", "--audit", str(audit), "--out", str(out)]
                self.assertEqual(rare_choices.main(), 0)
            finally:
                sys.argv = old
            data = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(data["total"], 2)
            self.assertEqual(data["eligible"], 1)
            self.assertEqual(data["excluded_upstream_safety"], 1)
            self.assertEqual(data["rare"], 1)
            self.assertEqual(len(data["records"]), 1)


if __name__ == "__main__":
    unittest.main()
