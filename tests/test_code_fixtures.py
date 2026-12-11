import tempfile
import unittest
from pathlib import Path

from chubbyfish.code_index import CodeIndex
from chubbyfish.code_structure import parse_structure
from chubbyfish.code_versions import parse_file

ROOT = Path(__file__).resolve().parent / "fixtures" / "code"


class RealFixtureTest(unittest.TestCase):
    def test_real_r_description(self):
        result = parse_file(ROOT / "real_r" / "DESCRIPTION")
        runtime = {fact["name"]: fact for fact in result["runtime"]}
        self.assertIn("R", runtime)
        self.assertTrue(runtime["R"]["constraint"].startswith(">="))
        self.assertEqual(result["package_version"]["name"], "ggplot2")
        self.assertGreater(len(result["dependencies"]), 3)
        self.assertFalse(result["errors"])

    def test_real_r_structure(self):
        result = parse_structure(ROOT / "real_r" / "R" / "ggplot2-package.R")
        self.assertEqual(result["parser"], "r-conservative")
        self.assertFalse(result["errors"])

    def test_real_shell_structure_and_ingest(self):
        result = parse_structure(ROOT / "real_shell" / "install.sh")
        self.assertGreaterEqual(len(result["symbols"]["functions"]), 5)
        self.assertFalse(result["errors"])
        with tempfile.TemporaryDirectory() as td:
            index = CodeIndex(Path(td) / "code.db")
            try:
                ingested = index.ingest_repository(
                    source="fixture",
                    identifier="ohmyzsh/tools/install.sh",
                    commit_sha="fixture",
                    files=[{
                        "path": "install.sh",
                        "structure": result,
                    }],
                )
                self.assertFalse(ingested["duplicate"])
                self.assertGreaterEqual(ingested["symbols"], 5)
                self.assertEqual(index.stats()["code_repositories"], 1)
            finally:
                index.close()


if __name__ == "__main__":
    unittest.main()
