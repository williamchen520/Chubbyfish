"""Report serial dependence from audit logs (observation only).

    python research/metrics/serial_correlation.py --audit out/live_audit.jsonl

Reads `sampled` per run, sorts by turn, and reports switch rate, run length,
and lag-1 same-rate versus chance. It does not change decisions.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.audit import AuditLogger
from chubbyfish.metrics import aggregate, sequence_stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", default="out/live_audit.jsonl")
    ap.add_argument("--out", default="out/serial_correlation.md")
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()

    rows = AuditLogger.read(args.audit)
    grouped = defaultdict(list)
    for row in rows:
        if args.run_id and row.get("run_id") != args.run_id:
            continue
        grouped[str(row.get("run_id", "?"))].append(row)

    sessions = []
    for run_id, items in grouped.items():
        items.sort(key=lambda r: int(r.get("turn", 0)))
        sequence = [str(r.get("sampled", "")) for r in items if r.get("sampled")]
        stats = sequence_stats(sequence)
        stats["run_id"] = run_id
        stats["temperature_mean"] = round(
            sum(float(r.get("temperature", 1.0)) for r in items) / max(1, len(items)), 4
        )
        sessions.append(stats)

    summary = aggregate(sessions)
    result = {"summary": summary, "sessions": sessions}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 序列相关（观察层）",
        "",
        f"- sessions：{summary.get('sessions', 0)}；总轮次：{summary.get('n', 0)}",
        f"- switch_rate：{summary.get('switch_rate', 0)}",
        f"- mean_run：{summary.get('mean_run', 0)}；lag1_same：{summary.get('lag1_same', 0)}；chance：{summary.get('chance_same', 0)}；lift：{summary.get('lag1_lift', 0)}",
        "",
        "| run | n | switch_rate | mean_run | lag1_same | chance | lift | temp |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in sessions[:40]:
        lines.append(
            f"| {s['run_id']} | {s['n']} | {s['switch_rate']} | {s['mean_run']} | "
            f"{s['lag1_same']} | {s['chance_same']} | {s['lag1_lift']} | {s.get('temperature_mean', 1.0)} |"
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
