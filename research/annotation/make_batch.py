"""Build a blind annotation batch from audit/transcript JSONL.

    python research/annotation/make_batch.py --input out/demo_audit.jsonl --out out/annotation_batch.csv

Only the user text and optional agent reply are exported; model states and the
sampled behaviour stay hidden so annotators label independently.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

STATES = ("trust", "rapport", "patience", "fatigue", "safety", "engagement")


def load_rows(paths):
    rows = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"skip missing {p}")
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            run_id = row.get("run_id") or row.get("session_id")
            if not run_id:
                continue
            rows.append({
                "session": str(run_id),
                "turn": int(row.get("turn", 0)),
                "user": row.get("context_summary") or row.get("user") or "",
                "reply": row.get("reply") or row.get("assistant") or "",
            })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", nargs="+", default=["out/demo_audit.jsonl"])
    ap.add_argument("--out", default="out/annotation_batch.csv")
    ap.add_argument("--sessions", type=int, default=20)
    ap.add_argument("--window", type=int, default=5)
    ap.add_argument("--seed", type=int, default=20261130)
    args = ap.parse_args()

    rows = load_rows(args.input)
    grouped = {}
    for row in rows:
        grouped.setdefault(row["session"], []).append(row)

    sessions = [s for s in grouped if any(r["user"] for r in grouped[s])]
    random.Random(args.seed).shuffle(sessions)
    sessions = sessions[: args.sessions]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    header = ["item_id", "session", "turn", "user_text", "agent_reply"]
    header += [f"label_{s}" for s in STATES]
    header += ["label_behavior", "label_second_act", "label_memory_relevant"]

    count = 0
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        for session in sessions:
            ordered = sorted(grouped[session], key=lambda r: r["turn"])
            for row in ordered[: args.window]:
                writer.writerow({
                    "item_id": f"{session}:{row['turn']}",
                    "session": session,
                    "turn": row["turn"],
                    "user_text": row["user"],
                    "agent_reply": row["reply"],
                    "label_behavior": "",
                    "label_second_act": "",
                    "label_memory_relevant": "",
                    **{f"label_{s}": "" for s in STATES},
                })
                count += 1
    print(json.dumps({"rows": count, "sessions": len(sessions), "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
