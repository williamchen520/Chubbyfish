import unittest

from chubbyfish.code_structure import parse_structure


class CodeStructureTest(unittest.TestCase):
    def test_python_imports_symbols_main(self):
        text = '''
import numpy as np
from pandas import DataFrame

class Runner:
    def run(self):
        pass

def main():
    return np.array([])

if __name__ == "__main__":
    main()
'''
        result = parse_structure("run.py", text)
        modules = {(row["module"], row["kind"]) for row in result["imports"]}
        self.assertIn(("numpy", "import"), modules)
        self.assertIn(("pandas", "from"), modules)
        self.assertIn("Runner", {row["name"] for row in result["symbols"]["classes"]})
        self.assertIn("main", {row["name"] for row in result["symbols"]["functions"]})
        self.assertTrue(result["has_main_guard"])

    def test_python_syntax_error_is_reported(self):
        result = parse_structure("bad.py", "def broken(:\n")
        self.assertTrue(result["errors"])
        self.assertEqual(result["imports"], [])

    def test_r_library_source_function(self):
        text = '''
library(dplyr)
require("ggplot2")
source("helpers.R")
fit <- function(x) {
  stats::lm(y ~ x)
}
'''
        result = parse_structure("analysis.R", text)
        modules = {row["module"] for row in result["imports"]}
        self.assertIn("dplyr", modules)
        self.assertIn("ggplot2", modules)
        self.assertIn("stats", modules)
        self.assertIn("helpers.R", {row["path"] for row in result["sources"]})
        self.assertIn("fit", {row["name"] for row in result["symbols"]["functions"]})

    def test_shell_source_commands_function(self):
        text = '''#!/usr/bin/env bash
set -euo pipefail
source env.sh
python analysis.py
run() {
  echo ok
}
'''
        result = parse_structure("run.sh", text)
        self.assertIn("env.sh", {row["path"] for row in result["sources"]})
        self.assertIn("python", {row["name"] for row in result["commands"]})
        self.assertIn("run", {row["name"] for row in result["symbols"]["functions"]})

    def test_unknown_file(self):
        result = parse_structure("README.md", "# hi")
        self.assertEqual(result["parser"], "none")
        self.assertEqual(result["imports"], [])


if __name__ == "__main__":
    unittest.main()
