"""Convert audit logs into adaptive-training rows.

Real sessions become useful only when the record carries both `feedback` and
`adaptive` (states). This script reports coverage so we know when there is
enough data to refit weights.

    python research/adaptive/from_audit.py out/audit.jsonl [more.jsonl ...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(paths: list[str]) -> int:
    total = 0
    with_feedback = 0
    with_adaptive = 0
    usable = 0
    sessions = set()
    out_rows = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"skip missing {p}")
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            total += 1
            feedback = row.get("feedback") or {}
            adaptive = row.get("adaptive") or {}
            if feedback:
                with_feedback += 1
            if adaptive:
                with_adaptive += 1
            if feedback and adaptive and adaptive.get("states"):
                usable += 1
                sessions.add(row.get("run_id"))
                out_rows.append({
                    "session": row.get("run_id"),
                    "turn": row.get("turn"),
                    "feedback": feedback,
                    "states": adaptive["states"],
                    "setpoints": adaptive.get("setpoints"),
                    "mode": adaptive.get("mode"),
                    "behavior": row.get("sampled"),
                })
    out = Path("out/audit_feedback_rows.jsonl")
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows), encoding="utf-8")
    summary = {
        "files": paths,
        "records": total,
        "with_feedback": with_feedback,
        "with_adaptive": with_adaptive,
        "usable_rows": usable,
        "sessions": len(sessions),
        "rows_out": str(out),
    }
    Path("out/audit_feedback_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["out/dialogue_audit.jsonl"]))
