"""Scenario -> sampled behavior distribution from audit logs.

    python research/metrics/scenario_behavior.py --audit out/live_audit.jsonl out/plugin_audit.jsonl

Used before turning on `masking.safety` / `masking.scenario`: it shows whether a
forbidden branch actually occurs often enough to matter.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def load(paths):
    rows = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"skip missing {p}")
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", nargs="+", default=["out/live_audit.jsonl", "out/plugin_audit.jsonl"])
    ap.add_argument("--out", default="out/scenario_behavior.md")
    args = ap.parse_args()

    rows = load(args.audit)
    by_scenario = defaultdict(Counter)
    for row in rows:
        by_scenario[str(row.get("scenario", "?"))][str(row.get("sampled", "?"))] += 1

    lines = ["# 场景 × 行为分布", "", f"- 总轮次：{len(rows)}", ""]
    summary = {}
    for scenario in sorted(by_scenario):
        counts = by_scenario[scenario]
        total = sum(counts.values())
        summary[scenario] = {"total": total, "counts": dict(counts)}
        lines.append(f"## {scenario}（{total}）")
        lines.append("")
        lines.append("| 行为 | 次数 | 占比 |")
        lines.append("|---|---:|---:|")
        for behavior, count in counts.most_common():
            lines.append(f"| {behavior} | {count} | {count / total:.2%} |")
        lines.append("")

    hostile = by_scenario.get("user_hostility", Counter())
    hostile_total = sum(hostile.values())
    banter = hostile.get("banter", 0)
    lines += [
        "## 结论",
        "",
        f"- `user_hostility` 共 {hostile_total} 轮，`banter` {banter} 轮"
        f"（{banter / hostile_total:.1%}）" if hostile_total else "- 没有 `user_hostility` 样本",
        "- 若 `banter` 占比很低，不建议一刀切禁掉；它可能是缓和气氛的例外。",
        "- 这份表只描述现有日志，不是因果结论。",
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
