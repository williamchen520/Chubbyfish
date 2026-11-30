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
from integrations.llm import client_from_env, llm_status


def make_summarizer():
    client = client_from_env()
    def summarize(entity, texts):
        reply = client.complete([
            {"role": "system", "content": (
                "把同一实体的多条记忆归纳成一句角色会记住的话。保留承诺、边界、偏好；"
                "不要编造，不要解释，不超过 80 字。"
            )},
            {"role": "user", "content": f"实体：{entity}\n事实：\n" + "\n".join(f"- {t}" for t in texts)},
        ], temperature=0.2)
        return reply.strip().strip('"')
    return summarize


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", default="out/personality_memory.jsonl")
    ap.add_argument("--session", required=True)
    ap.add_argument("--current-turn", type=int, default=0)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--llm", action="store_true", help="use the configured LLM to summarize each cluster")
    args = ap.parse_args()

    cfg = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
    if args.llm and not llm_status()["ready"]:
        print(json.dumps(llm_status(), ensure_ascii=False, indent=2))
        return 2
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
    result = memory.consolidate(
        args.session, current, consolidation,
        summarizer=make_summarizer() if args.llm else None,
    )
    print(json.dumps({"dry_run": False, "current_turn": current, "result": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
