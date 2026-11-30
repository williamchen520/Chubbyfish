"""CI guard for the upstream-pet isolation boundary."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BLOCKED_DIRS = ("dsh-whale-girl-live2d", "dsh-chatting-pet", "dsh-dafeiyu", "dsh-pet-live2-d")


def check() -> list[str]:
    problems = []

    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for blocked in BLOCKED_DIRS:
        if f"/{blocked}/" not in ignore:
            problems.append(f".gitignore missing /{blocked}/")
        if (ROOT / blocked).exists():
            tracked = subprocess.run(
                ["git", "ls-files", "--", blocked],
                cwd=ROOT, capture_output=True, text=True,
            ).stdout.strip()
            if tracked:
                problems.append(f"tracked files under {blocked}: {tracked.splitlines()[0]}")

    # The upstream bundle itself must never be vendored.
    for path in ROOT.rglob("lib/index.js"):
        if "node_modules" in path.parts:
            continue
        if any(part in BLOCKED_DIRS for part in path.parts):
            continue
        problems.append(f"vendored upstream bundle: {path.relative_to(ROOT)}")

    anchor = ROOT / "integrations" / "chatting-pet" / "chubby-anchor.mjs"
    if not anchor.exists():
        problems.append("missing integrations/chatting-pet/chubby-anchor.mjs")
    else:
        for line in anchor.read_text(encoding="utf-8").splitlines():
            match = re.match(r'import\s+.*from\s+"([^"]+)"', line)
            if match and not match.group(1).startswith("node:"):
                problems.append(f"anchor imports non-builtin module: {match.group(1)}")

    patch = ROOT / "integrations" / "chatting-pet" / "patch-chatting-pet.mjs"
    if patch.exists():
        text = patch.read_text(encoding="utf-8")
        if "index.js.bak" not in text and ".bak" not in text:
            problems.append("patch script no longer keeps a backup")
        if "ISOLATION.md" not in text:
            problems.append("patch script does not point at ISOLATION.md")
    else:
        problems.append("missing patch-chatting-pet.mjs")

    notice = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    if "dsh-chatting-pet" not in notice or "ISOLATION.md" not in notice:
        problems.append("THIRD_PARTY_NOTICES missing chatting-pet isolation entry")
    if "PC2005-cloud" not in notice:
        problems.append("THIRD_PARTY_NOTICES missing upstream copyright holder")
    if "Chubbyfish contributors" not in notice:
        problems.append("THIRD_PARTY_NOTICES missing our copyright holder")

    isolation = (ROOT / "integrations" / "chatting-pet" / "ISOLATION.md").read_text(encoding="utf-8")
    for marker in ("PC2005-cloud", "Chubbyfish contributors", "LICENSE"):
        if marker not in isolation:
            problems.append(f"ISOLATION.md missing {marker}")

    return problems


def main() -> int:
    problems = check()
    print("\n== isolation check ==")
    if problems:
        for problem in problems:
            print("FAIL:", problem)
        return 1
    print("upstream-pet boundary intact")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
