"""Verify that the release tag matches the versions declared in the repo.

    python scripts/release_check.py v0.14.0
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> int:
    print(f"release check failed: {message}")
    return 1


def main() -> int:
    if len(sys.argv) != 2:
        return fail("usage: release_check.py v<version>")
    tag = sys.argv[1]
    version = tag[1:] if tag.startswith("v") else tag

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = pyproject["project"]["version"]
    if declared != version:
        return fail(f"pyproject version {declared} != tag {version}")

    init = (ROOT / "chubbyfish" / "__init__.py").read_text(encoding="utf-8")
    marker = '__version__ = "'
    start = init.find(marker)
    if start < 0:
        return fail("chubbyfish.__version__ not found")
    runtime = init[start + len(marker):].split('"', 1)[0]
    if runtime != version:
        return fail(f"chubbyfish.__version__ {runtime} != tag {version}")

    plugin = json.loads((ROOT / "dsh-plugin" / "package.json").read_text(encoding="utf-8"))
    print(f"tag={version} core={runtime} plugin={plugin['name']}@{plugin['version']}")

    if not (ROOT / "contracts" / "behavior_codemap.json").exists():
        return fail("contracts/behavior_codemap.json missing")
    print("release check ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
