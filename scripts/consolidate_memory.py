"""Offline sleep consolidation: merge co-activated memories into a higher-level fact.

    python scripts/consolidate_memory.py --session s1 --dry-run
    python scripts/consolidate_memory.py --session s1 --apply

Source rows stay in the store with `consolidated_into`; recall gives them a
penalty instead of deleting them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config
from chubbyfish.memory import PersonalityMemory


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", default="out/personality_memory.jsonl")
    ap.add_argument("--session", required=True)
    ap.add_argument("--current-turn", type=int, default=0)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    cfg = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
    consolidation = cfg.memory_cfg.get("consolidation", {})
    memory = PersonalityMemory(args.memory)
    current = args.current_turn or (memory.max_turn(args.session) + 1)
    groups = memory.plan_consolidation(args.session, current, consolidation)
    preview = [
        {"entity": g["entity"], "turns": [r.get("turn") for r in g["rows"]],
         "texts": [str(r.get("text"))[:80] for r in g["rows"]]}
        for g in groups
    ]
    if not args.apply:
        print(json.dumps({"dry_run": True, "current_turn": current, "groups": preview}, ensure_ascii=False, indent=2))
        return 0
    result = memory.consolidate(args.session, current, consolidation)
    print(json.dumps({"dry_run": False, "current_turn": current, "result": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
