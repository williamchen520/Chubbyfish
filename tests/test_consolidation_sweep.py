import json
import sys
import tempfile
import unittest
from pathlib import Path

from chubbyfish.memory import PersonalityMemory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import consolidation_sweep  # noqa: E402


class ConsolidationSweepTest(unittest.TestCase):
    def test_dry_run_reports_without_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            memory_path = Path(td) / "memory.jsonl"
            memory = PersonalityMemory(memory_path)
            memory.add("s1", 0, "答应帮你查资料", "deliberate")
            memory.add("s1", 1, "资料在邮箱里", "probe")
            out = Path(td) / "sweep.md"
            old = sys.argv
            try:
                sys.argv = [
                    "consolidation_sweep.py", "--memory", str(memory_path),
                    "--out", str(out), "--dry-run",
                ]
                self.assertEqual(consolidation_sweep.main(), 0)
            finally:
                sys.argv = old
            data = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["groups"][0]["entity"], "资料")
            self.assertEqual(memory.size("s1"), 2)


if __name__ == "__main__":
    unittest.main()
