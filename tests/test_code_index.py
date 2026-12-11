import tempfile
import unittest
from pathlib import Path

from chubbyfish.code_index import CodeIndex
from chubbyfish.code_structure import parse_structure
from chubbyfish.code_versions import parse_file


PYPROJECT = '''
[project]
requires-python = ">=3.10"
dependencies = ["numpy>=1.20", "pandas==2.2.1"]
'''
MAIN = '''
import numpy as np
from pandas import DataFrame

def main():
    return DataFrame()

if __name__ == "__main__":
    main()
'''


class CodeIndexTest(unittest.TestCase):
    def _files(self):
        return [
            {"path": "pkg/pyproject.toml", "version": parse_file("pkg/pyproject.toml", text=PYPROJECT)},
            {"path": "pkg/main.py", "structure": parse_structure("pkg/main.py", text=MAIN)},
        ]

    def test_ingest_and_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            index = CodeIndex(Path(td) / "code.db")
            try:
                first = index.ingest_repository(
                    source="github", identifier="owner/pkg", commit_sha="abc123",
                    files=self._files(),
                )
                self.assertFalse(first["duplicate"])
                self.assertGreaterEqual(first["version_facts"], 2)
                self.assertGreaterEqual(first["imports"], 2)
                stats = index.stats()
                self.assertEqual(stats["code_repositories"], 1)
                self.assertEqual(stats["code_parse_runs"], 1)
                self.assertEqual(stats["code_files"], 2)
                quality = index.quality_report()
                self.assertEqual(quality["repos_with_facts"], 1)
                self.assertIn("pypi", quality["facts_by_ecosystem"])
                second = index.ingest_repository(
                    source="github", identifier="owner/pkg", commit_sha="abc123",
                    files=self._files(),
                )
                self.assertTrue(second["duplicate"])
                self.assertEqual(index.stats()["code_files"], 2)
            finally:
                index.close()

    def test_cursor_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            index = CodeIndex(Path(td) / "code.db")
            try:
                index.cursor_set("github", "topic/hbv", "2026-12-11T00:00:00Z")
                self.assertEqual(index.cursor_get("github", "topic/hbv"), "2026-12-11T00:00:00Z")
                index.record_failure("github", "owner/bad", "deadbeef", "rate limited")
                self.assertEqual(index.stats()["code_ingest_failures"], 1)
            finally:
                index.close()

    def test_requires_identity(self):
        with tempfile.TemporaryDirectory() as td:
            index = CodeIndex(Path(td) / "code.db")
            try:
                with self.assertRaises(ValueError):
                    index.ingest_repository(source="github", identifier="", commit_sha="x", files=[])
            finally:
                index.close()


if __name__ == "__main__":
    unittest.main()
