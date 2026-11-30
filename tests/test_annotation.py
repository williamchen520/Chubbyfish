import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "annotation"))

import make_batch  # noqa: E402
import score  # noqa: E402


class AnnotationToolsTest(unittest.TestCase):
    def test_cohen_kappa_perfect_and_none(self):
        self.assertEqual(score.cohen_kappa(["a", "b", "a"], ["a", "b", "a"]), 1.0)
        self.assertIsNone(score.cohen_kappa([], []))
        self.assertLess(score.cohen_kappa(["a", "a", "b"], ["b", "b", "a"]), 0.0)

    def test_icc_perfect_agreement(self):
        value = score.icc21([(1, 1), (2, 2), (3, 3), (4, 4)])
        self.assertAlmostEqual(value, 1.0, places=6)

    def test_batch_writer_hides_model_fields(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "audit.jsonl"
            source.write_text(
                "\n".join(json.dumps({
                    "run_id": "s1", "turn": i, "context_summary": f"第{i}轮",
                    "sampled": "probe", "reply": f"回复{i}",
                }) for i in range(3)) + "\n",
                encoding="utf-8",
            )
            out = Path(td) / "batch.csv"
            sys.argv = ["make_batch.py", "--input", str(source), "--out", str(out), "--sessions", "1"]
            self.assertEqual(make_batch.main(), 0)
            with out.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["label_behavior"], "")
            self.assertNotIn("sampled", rows[0])


if __name__ == "__main__":
    unittest.main()
