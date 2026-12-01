"""Generate the machine-readable architecture view from the module registry.

`contracts/module_registry.json` is the only source of truth.  This script
derives `docs/architecture.json`; never hand-edit the generated file.

    python scripts/build_architecture.py
    python scripts/build_architecture.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "contracts" / "module_registry.json"
OUT = ROOT / "docs" / "architecture.json"

LAYERS = ("affect", "emotion", "memory", "state", "attention", "engine", "service", "research")


def build() -> dict:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    modules = registry.get("modules") or []
    nodes = []
    edges = []
    for row in modules:
        module_id = str(row["id"])
        deps = [str(item) for item in row.get("depends_on") or []]
        nodes.append({
            "id": module_id,
            "path": row.get("path"),
            "layer": row.get("layer"),
            "diagram_group": row.get("diagram_group"),
            "status": row.get("status"),
            "blast_radius": row.get("blast_radius"),
            "depends_on": deps,
        })
        for dep in deps:
            edges.append({"from": dep, "to": module_id})
    return {
        "schema_version": 1,
        "generated_from": "contracts/module_registry.json",
        "layers": list(LAYERS),
        "modules": nodes,
        "edges": edges,
        "stats": {
            "modules": len(nodes),
            "edges": len(edges),
            "layers": len({row.get("layer") for row in nodes if row.get("layer")}),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="fail if docs/architecture.json is stale")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    out = Path(args.out)
    text = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not out.exists():
            print(f"architecture: missing {out.relative_to(ROOT)}")
            return 1
        current = out.read_text(encoding="utf-8")
        if current != text:
            print(f"architecture: stale {out.relative_to(ROOT)}; run scripts/build_architecture.py")
            return 1
        print(f"architecture: OK ({out.relative_to(ROOT)})")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
