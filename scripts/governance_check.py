"""Governance checks for Chubbyfish.

This is deliberately dependency-free and fast enough for local pre-commit and
CI.  It does not run the test suite; it checks that the rules in GOVERNANCE.md
still have machine-verifiable artifacts.

    python scripts/governance_check.py
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "contracts" / "module_registry.json"
CODEMAP = ROOT / "contracts" / "behavior_codemap.json"
SCHEMA = ROOT / "contracts" / "config.schema.json"

STATUS = {"experimental", "stable", "legacy", "deprecated"}
BLAST = {"L0", "L1", "L2", "L3"}
REQUIRED = {
    "id", "path", "status", "owner", "blast_radius", "tests",
    "kill_switch", "falsification", "layer", "diagram_group", "depends_on",
}
LAYERS = {"affect", "emotion", "memory", "state", "attention", "engine", "service", "research"}
CARD_FIELDS = ("claim", "prediction", "measurement", "pass", "kill", "ablation", "rollback")

failures: list[str] = []


def fail(message: str) -> None:
    failures.append(message)


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read {path.relative_to(ROOT)}: {exc}")
        return {}


def resolve(data: dict, dotted: str):
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def count_tests() -> int:
    total = 0
    for path in sorted((ROOT / "tests").glob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError) as exc:
            fail(f"cannot parse {path.relative_to(ROOT)}: {exc}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    total += 1
    return total


def check_readme_count(count: int) -> None:
    for name in ("README.md", "docs/README.md"):
        path = ROOT / name
        if not path.exists():
            fail(f"missing {name}")
            continue
        text = path.read_text(encoding="utf-8")
        match = re.search(r"(\d+)\s*个\s*Python", text)
        if not match:
            fail(f"{name}: no 'N 个 Python' count found")
        elif int(match.group(1)) != count:
            fail(f"{name}: test count {match.group(1)} != AST count {count}")


def check_registry() -> int:
    registry = load_json(REGISTRY)
    modules = registry.get("modules")
    if not isinstance(modules, list) or not modules:
        fail("module_registry.json has no modules")
        return 0
    codemap = load_json(CODEMAP)
    load_json(SCHEMA)
    ids = set()
    for index, row in enumerate(modules):
        if not isinstance(row, dict):
            fail(f"module[{index}] is not an object")
            continue
        missing = REQUIRED - set(row)
        if missing:
            fail(f"{row.get('id', index)}: missing fields {sorted(missing)}")
            continue
        module_id = str(row["id"])
        if module_id in ids:
            fail(f"duplicate module id {module_id}")
        ids.add(module_id)
        if row.get("layer") not in LAYERS:
            fail(f"{module_id}: bad layer {row.get('layer')!r}")
        if not row.get("diagram_group"):
            fail(f"{module_id}: empty diagram_group")
        if not isinstance(row.get("depends_on"), list):
            fail(f"{module_id}: depends_on must be a list")
        if row["status"] not in STATUS:
            fail(f"{module_id}: bad status {row['status']!r}")
        if row["blast_radius"] not in BLAST:
            fail(f"{module_id}: bad blast_radius {row['blast_radius']!r}")
        path = ROOT / str(row["path"])
        if not path.is_file():
            fail(f"{module_id}: path does not exist: {row['path']}")
        for test in row.get("tests") or []:
            if not (ROOT / str(test)).is_file():
                fail(f"{module_id}: test does not exist: {test}")
        if row["blast_radius"] == "L3":
            switch = row.get("kill_switch")
            if not switch:
                fail(f"{module_id}: L3 needs kill_switch")
            elif resolve(codemap, str(switch)) is None:
                fail(f"{module_id}: kill_switch not in codemap: {switch}")
            card = row.get("falsification")
            if not card:
                fail(f"{module_id}: L3 needs falsification card")
            else:
                check_card(Path(ROOT / str(card)), module_id)
        for contract in row.get("contracts") or []:
            if resolve(codemap, str(contract)) is None:
                fail(f"{module_id}: contract not in codemap: {contract}")
    by_id = {str(row.get("id")): row for row in modules if isinstance(row, dict)}
    for module_id, row in by_id.items():
        for dep in row.get("depends_on") or []:
            if dep not in by_id:
                fail(f"{module_id}: unknown dependency {dep}")
    # DFS cycle check over module dependencies.
    visiting, visited = set(), set()
    def visit(node: str, path: list[str]) -> None:
        if node in visiting:
            fail("dependency cycle: " + " -> ".join(path + [node]))
            return
        if node in visited:
            return
        visiting.add(node)
        for dep in by_id.get(node, {}).get("depends_on") or []:
            visit(str(dep), path + [node])
        visiting.remove(node)
        visited.add(node)
    for module_id in by_id:
        visit(module_id, [])
    return len(modules)


def check_card(path: Path, module_id: str) -> None:
    if not path.is_file():
        fail(f"{module_id}: falsification card missing: {path.relative_to(ROOT)}")
        return
    text = path.read_text(encoding="utf-8").lower()
    missing = [field for field in CARD_FIELDS if f"## {field}" not in text]
    if missing:
        fail(f"{module_id}: card {path.name} missing sections {missing}")


def main() -> int:
    count = count_tests()
    check_readme_count(count)
    modules = check_registry()
    if not (ROOT / "docs/architecture.json").is_file():
        fail("missing generated docs/architecture.json")
    for asset in ("docs/assets/architecture.png", "docs/assets/routing.png"):
        if not (ROOT / asset).is_file():
            fail(f"missing diagram: {asset}")
    for doc in ("GOVERNANCE.md", "docs/adr/0001-record-architecture-decisions.md"):
        if not (ROOT / doc).is_file():
            fail(f"missing governance doc: {doc}")
    if failures:
        print("governance: FAILED")
        for item in failures:
            print(f"  - {item}")
        return 1
    print(f"governance: OK ({modules} modules, {count} tests)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
