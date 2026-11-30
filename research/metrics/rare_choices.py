"""List historical rare choices (observation only).

    python research/metrics/rare_choices.py --audit out/*.jsonl --threshold 0.08

A rare choice is not an error: the sampler deliberately keeps every available
branch above the floor. The list is a review queue for "was this exception
appropriate?", not a rule trigger.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", nargs="+", default=[
        "out/live_audit.jsonl", "out/plugin_audit.jsonl",
        "out/demo_audit.jsonl", "out/dialogue_audit.jsonl",
    ])
    ap.add_argument("--threshold", type=float, default=0.08)
    ap.add_argument("--out", default="out/rare_choices.md")
    args = ap.parse_args()

    total = 0
    rare = []
    sources = {}
    for path in args.audit:
        p = Path(path)
        if not p.exists():
            print(f"skip missing {p}")
            continue
        rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
        sources[p.name] = len(rows)
        total += len(rows)
        for row in rows:
            probability = (row.get("probs") or {}).get(row.get("sampled"))
            if isinstance(probability, (int, float)) and probability < args.threshold:
                rare.append({
                    "source": p.name,
                    "run_id": row.get("run_id"),
                    "turn": row.get("turn"),
                    "scenario": row.get("scenario"),
                    "behavior": row.get("sampled"),
                    "p": round(float(probability), 4),
                    "context": str(row.get("context_summary", ""))[:80],
                })

    by_scenario = Counter((r["scenario"], r["behavior"]) for r in rare)
    lines = [
        "# 历史 rare choices",
        "",
        f"- 阈值：p < {args.threshold}",
        f"- 总轮次：{total}；rare：{len(rare)}（{len(rare) / max(1, total):.2%}）",
        f"- 来源：{sources}",
        "",
        "| 场景 | 行为 | 次数 |",
        "|---|---|---:|",
    ]
    for (scenario, behavior), count in by_scenario.most_common():
        lines.append(f"| {scenario} | {behavior} | {count} |")
    lines += ["", "| 来源 | run | turn | 场景 | 行为 | p |", "|---|---|---:|---|---|---:|"]
    for r in rare[:30]:
        lines.append(f"| {r['source']} | {r['run_id']} | {r['turn']} | {r['scenario']} | {r['behavior']} | {r['p']} |")
    lines += ["", "说明：rare 是采样例外，不是错误；用来复盘“这次例外是否合适”。"]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({
        "threshold": args.threshold,
        "total": total,
        "rare": len(rare),
        "sources": sources,
        "by_scenario": {f"{s}/{b}": c for (s, b), c in by_scenario.items()},
        "records": rare,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"total": total, "rare": len(rare), "sources": sources}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
