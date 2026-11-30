"""Daily consolidation sweep: report clusters, optionally apply.

    python scripts/consolidation_sweep.py --dry-run
    python scripts/consolidation_sweep.py --apply

Recommended: run dry-run on a schedule (e.g. 03:00), review the report, then
apply manually. Applying without review is intentionally not the default.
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
    ap.add_argument("--out", default="out/consolidation_sweep.md")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-sessions", type=int, default=200)
    args = ap.parse_args()
    apply = bool(args.apply and not args.dry_run)

    cfg = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
    consolidation = cfg.memory_cfg.get("consolidation", {})
    memory = PersonalityMemory(args.memory)
    sessions = memory.session_ids()[: args.max_sessions]

    result = []
    for session in sessions:
        current = memory.max_turn(session) + 1
        groups = memory.plan_consolidation(session, current, consolidation)
        if not groups:
            continue
        entry = {
            "session": session,
            "current_turn": current,
            "groups": [
                {
                    "entity": group["entity"],
                    "turns": [row.get("turn") for row in group["rows"]],
                    "texts": [str(row.get("text", ""))[:80] for row in group["rows"]],
                }
                for group in groups
            ],
        }
        if apply:
            entry["applied"] = memory.consolidate(session, current, consolidation)
        result.append(entry)

    lines = [
        "# 记忆巩固候选",
        "",
        f"- 会话：{len(sessions)}；有候选：{len(result)}；模式：{'apply' if apply else 'dry-run'}",
        "",
    ]
    for entry in result:
        lines.append(f"## {entry['session']}（turn {entry['current_turn']}）")
        lines.append("")
        for group in entry["groups"]:
            lines.append(f"- **{group['entity']}**：{ ' / '.join(group['texts']) }")
        if "applied" in entry:
            lines.append(f"- 已创建：{entry['applied']['created']}")
        lines.append("")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"sessions": len(sessions), "with_candidates": len(result),
                      "apply": apply, "out": str(out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
