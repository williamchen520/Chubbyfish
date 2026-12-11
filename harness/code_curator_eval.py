#!/usr/bin/env python3
"""Real-fixture quality pass for the code curator.

Default: ggplot2 + ohmyzsh + local Python fixtures.
Optional live GitHub/Zenodo metadata smoke with --live.

No code is executed.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.code_index import CodeIndex
from chubbyfish.code_sources import parse_tree, zenodo_search
from chubbyfish.code_structure import parse_structure
from chubbyfish.code_versions import parse_file


def _fixture_files() -> list:
    fixture = ROOT / "tests" / "fixtures" / "code"
    r_desc = fixture / "real_r" / "DESCRIPTION"
    r_code = fixture / "real_r" / "R" / "ggplot2-package.R"
    shell = fixture / "real_shell" / "install.sh"
    return [
        {
            "source": "fixture", "identifier": "tidyverse/ggplot2", "commit": "fixture-ggplot2",
            "files": [
                {"path": "DESCRIPTION", "version": parse_file(r_desc)},
                {"path": "R/ggplot2-package.R", "structure": parse_structure(r_code)},
            ],
        },
        {
            "source": "fixture", "identifier": "ohmyzsh/ohmyzsh", "commit": "fixture-ohmyzsh",
            "files": [{"path": "tools/install.sh", "structure": parse_structure(shell)}],
        },
        {
            "source": "fixture", "identifier": "local/chubbyfish-parsers", "commit": "fixture-python",
            "files": parse_tree(ROOT / "chubbyfish", max_files=50) + [{
                "path": "pyproject.toml",
                "version": parse_file(fixture / "real_python" / "pyproject.toml"),
            }],
        },
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="also try one GitHub topic")
    parser.add_argument("--zenodo", action="store_true", help="metadata-only Zenodo search")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as td:
        index = CodeIndex(Path(td) / "code.db")
        try:
            ingested = []
            for repo in _fixture_files():
                result = index.ingest_repository(
                    source=repo["source"], identifier=repo["identifier"],
                    commit_sha=repo["commit"], files=repo["files"],
                )
                ingested.append({"identifier": repo["identifier"], **result})
            quality = index.quality_report()
        finally:
            index.close()

    live = None
    if args.live:
        from service.code_curator import CodeCurator
        with tempfile.TemporaryDirectory() as td:
            curator = CodeCurator({
                "topics": [{"name": "bioinformatics-python", "query": "bioinformatics language:python"}],
                "max_results": 1, "max_repo_mb": 8, "max_artifact_mb": 10,
                "db": str(Path(td) / "live.db"), "work_dir": str(Path(td) / "work"),
            })
            try:
                live = curator.run_once()
            finally:
                curator.close()

    zenodo = None
    if args.zenodo:
        try:
            rows = zenodo_search("bioinformatics", 1)
            zenodo = [{"id": row["identifier"], "title": row["title"][:80]} for row in rows]
        except Exception as exc:
            zenodo = {"error": str(exc)[:200]}

    passed = (
        quality["repos_with_facts"] >= 2
        and quality["files_with_errors"] == 0
        and quality["code_version_facts"] >= 3
        and quality["code_symbols"] >= 5
    )
    report = {
        "suite": "code_curator_quality",
        "ingested": ingested,
        "quality": quality,
        "live": live,
        "zenodo": zenodo,
        "pass": passed,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
