import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from chubbyfish.code_sources import parse_tree, safe_extract
from service.code_curator import CodeCurator


class CodeCuratorTest(unittest.TestCase):
    def test_safe_extract_and_parse_tree(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "repo.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("pkg/pyproject.toml", '[project]\nrequires-python = ">=3.10"\n')
                handle.writestr("pkg/main.py", "import numpy as np\n")
            destination = root / "out"
            safe_extract(archive, destination, 1024 * 1024)
            self.assertTrue((destination / "pkg" / "main.py").exists())
            files = parse_tree(destination)
            self.assertEqual({item["path"] for item in files}, {"pkg/main.py", "pkg/pyproject.toml"})

    def test_zip_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("../escape.py", "x")
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "out", 1024)

    def test_curator_uses_fallback_and_ingests(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            curator = CodeCurator({
                "topics": [{"name": "HBV", "query": "HBV"}],
                "db": str(root / "code.db"),
                "work_dir": str(root / "work"),
                "max_results": 2,
            })
            try:
                with mock.patch("service.code_curator.github_search", return_value=[
                    {"identifier": "owner/repo", "size_kb": 1, "default_branch": "main"},
                ]), mock.patch("service.code_curator.zenodo_search", return_value=[]), \
                        mock.patch.object(curator, "_github_repo", return_value={"duplicate": False}):
                    result = curator.curate_topic({"name": "HBV", "query": "HBV"})
                self.assertEqual(result["ingested"], 1)
                self.assertEqual(result["planner"], "fallback")
                self.assertEqual(curator.index.stats()["code_parse_runs"], 0)
            finally:
                curator.close()


if __name__ == "__main__":
    unittest.main()
