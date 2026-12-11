#!/usr/bin/env python3
"""Real-fixture pass for R/Python/Shell parsers and SQLite ingest.

Uses unmodified excerpts from ggplot2 and ohmyzsh plus local Python files.
No code is executed.

    python harness/code_fixture_eval.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.code_index import CodeIndex
from chubbyfish.code_structure import parse_structure
from chubbyfish.code_versions import parse_file


def main() -> int:
    fixtures = ROOT / "tests" / "fixtures" / "code"
    files = []
    errors = []

    def add_parse(relative: str, source: Path) -> None:
        version = parse_file(source)
        structure = parse_structure(source)
        if version.get("errors") or structure.get("errors"):
            errors.extend(version.get("errors") or [])
            errors.extend(structure.get("errors") or [])
        files.append({
            "path": relative,
            "version": version,
            "structure": structure,
        })

    add_parse("real_r/DESCRIPTION", fixtures / "real_r" / "DESCRIPTION")
    add_parse("real_r/R/ggplot2-package.R", fixtures / "real_r" / "R" / "ggplot2-package.R")
    add_parse("real_shell/install.sh", fixtures / "real_shell" / "install.sh")
    for relative in (
        "local_python/code_versions.py",
        "local_python/code_structure.py",
        "local_python/plugin_api.py",
    ):
        source = ROOT / "chubbyfish" / Path(relative).name
        add_parse(relative, source)

    with tempfile.TemporaryDirectory() as td:
        index = CodeIndex(Path(td) / "code_fixture.db")
        try:
            result = index.ingest_repository(
                source="fixture",
                identifier="chubbyfish/parsers",
                commit_sha="fixture-2026-12-11",
                files=files,
            )
            stats = index.stats()
        finally:
            index.close()

    r_description = files[0]["version"]
    shell = files[2]["structure"]
    report = {
        "suite": "code_repository_fixture",
        "files": len(files),
        "ingest": result,
        "stats": stats,
        "errors": errors,
        "r_runtime": r_description.get("runtime"),
        "r_package": r_description.get("package_version"),
        "shell_functions": len(shell.get("symbols", {}).get("functions", [])),
        "pass": not errors and stats["code_repositories"] == 1,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
