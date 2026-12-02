"""Local CI baseline: compile, test, Node checks, optional patch check.

    python scripts/check.py

On CI `node` is on PATH. Locally you can point at a bundled runtime:

    NODE_BIN=/path/to/node python scripts/check.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
failures: list[str] = []

SECRET_PATTERNS = "|".join([
    r"sk-[A-Za-z0-9]{20,}",
    r"gh[pousr]_[A-Za-z0-9]{20,}",
    r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
])


def scan_secrets() -> bool:
    """Scan tracked files; tests/docs are excluded because they contain fixtures."""
    print("\n== secret scan ==")
    command = [
        "git", "grep", "-n", "-I", "-E", SECRET_PATTERNS, "--",
        ".", ":!tests/**", ":!docs/**", ":!out/**",
    ]
    print("$", " ".join(command))
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode == 1:
        print("no tracked secrets found")
        return True
    if result.returncode != 0:
        print(result.stderr.strip())
        return False
    print(result.stdout.strip())
    return False


def run(name: str, command: list[str]) -> None:
    print(f"\n== {name} ==")
    print("$", " ".join(command))
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode != 0:
        failures.append(name)
        print(f"FAILED: {name} (exit {result.returncode})")


def main() -> int:
    if "--secrets-only" in sys.argv:
        return 0 if scan_secrets() else 1
    python = sys.executable
    if not scan_secrets():
        failures.append("secret scan")
    run("isolation check", [python, "scripts/check_isolation.py"])
    run("governance", [python, "scripts/governance_check.py"])
    run("architecture", [python, "scripts/build_architecture.py", "--check"])
    run("compileall", [python, "-m", "compileall", "-q", "chubbyfish", "service", "tests", "scripts"])
    run("unittest", [python, "-m", "unittest", "discover", "-s", "tests"])

    node = os.environ.get("NODE_BIN") or shutil.which("node")
    if node:
        run("node anchor tests", [node, "--test", "integrations/chatting-pet/chubby-anchor.test.mjs"])
        run("node observation gateway tests", [node, "--test", "integrations/chatting-pet/observation-gateway.test.cjs"])
        run("node dafeiyu animation tests", [node, "--test", "integrations/dafeiyu/animation-map.test.mjs"])
        run("node dafeiyu bridge tests", [node, "integrations/dafeiyu/test-bridge.mjs"])
        for path in (
            "dsh-plugin/index.js",
            "dsh-plugin/lib/client.js",
            "integrations/chatting-pet/chubby-anchor.mjs",
            "integrations/chatting-pet/patch-chatting-pet.mjs",
            "integrations/chatting-pet/ensure-patch.mjs",
        ):
            run(f"node --check {path}", [node, "--check", path])
    else:
        print("\n== node ==\nnode not found; set NODE_BIN to run JS checks")

    home = Path(os.environ.get("USERPROFILE") or os.path.expanduser("~"))
    package = home / ".dsh" / "profiles" / "desktop" / "node_modules" / "dsh-chatting-pet"
    if package.exists() and node:
        run("ensure-patch --check", [node, "integrations/chatting-pet/ensure-patch.mjs", "--check"])
    else:
        print("\n== ensure-patch ==\nskipped (dsh-chatting-pet not installed)")

    print("\n== summary ==")
    if failures:
        print("FAILED:", ", ".join(failures))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
