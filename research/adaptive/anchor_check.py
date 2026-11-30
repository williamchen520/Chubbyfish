"""Anchoring check: did the persona hold over a session?

Metrics per session, straight from the audit log:

- posture drift: max TVD between consecutive 10-turn mean distributions
- trait drift: max |trait_T - trait_0|
- mode transitions and their rate
- memory recall rate (records that carried recalled memories)
- alerts and the weight versions used

    python research/adaptive/anchor_check.py out/live_audit.jsonl out/plugin_audit.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.sampler import entropy, tvd


def mean(rows: List[List[float]]) -> List[float]:
    return [sum(r[i] for r in rows) / len(rows) for i in range(len(rows[0]))]


def analyse(records: List[Dict]) -> Dict:
    records.sort(key=lambda r: r.get("turn", 0))
    behaviors = list(records[0]["probs"].keys())
    probs = [[r["probs"][b] for b in behaviors] for r in records]
    traits = [r["traits"] for r in records]
    first, last = traits[0], traits[-1]
    trait_drift = max(abs(float(last[k]) - float(first[k])) for k in first)

    window = 10
    means = [mean(probs[i:i + window]) for i in range(0, max(1, len(probs) - window + 1))]
    drifts = [tvd(means[i], means[i + 1]) for i in range(len(means) - 1)]
    modes = [r.get("adaptive", {}).get("mode") if r.get("adaptive") else None for r in records]
    transitions = sum(1 for i in range(1, len(modes)) if modes[i] != modes[i - 1])
    memory_hits = sum(1 for r in records if r.get("memory_recalled", 0) > 0)
    alerts = sum(len(r.get("alerts") or []) for r in records)
    versions = sorted({r.get("adaptive", {}).get("weights_version") for r in records
                       if r.get("adaptive")} - {None, ""})
    return {
        "turns": len(records),
        "scenario_mix": {s: sum(1 for r in records if r.get("scenario") == s) for s in
                         sorted({r.get("scenario") for r in records})},
        "posture_entropy_mean": round(sum(entropy(p) for p in probs) / len(probs), 4),
        "posture_max_window_tvd": round(max(drifts), 4) if drifts else 0.0,
        "posture_mean_window_tvd": round(sum(drifts) / len(drifts), 4) if drifts else 0.0,
        "trait_drift_max": round(trait_drift, 6),
        "mode_transitions": transitions,
        "memory_recall_rate": round(memory_hits / len(records), 4),
        "alerts": alerts,
        "weights_versions": versions,
    }


def main(paths: List[str]) -> int:
    rows_by_session: Dict[str, List[Dict]] = {}
    files = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"skip missing {p}")
            continue
        files.append(str(p))
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            rows_by_session.setdefault(row.get("run_id", "unknown"), []).append(row)
    result = {session: analyse(rows) for session, rows in rows_by_session.items()}
    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "anchor_check.json").write_text(
        json.dumps({"files": files, "sessions": result}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 锚定检查", ""]
    for session, m in result.items():
        lines += [
            f"## {session}",
            "",
            f"- 轮数：{m['turns']}；场景：{m['scenario_mix']}",
            f"- 姿态熵（均值）：{m['posture_entropy_mean']}；10 轮均值 TVD（最大/均值）："
            f"{m['posture_max_window_tvd']} / {m['posture_mean_window_tvd']}",
            f"- 特质漂移（最大）：{m['trait_drift_max']}",
            f"- 模式切换：{m['mode_transitions']}；记忆命中率：{m['memory_recall_rate']}；告警：{m['alerts']}",
            f"- 权重版本：{m['weights_versions'] or '无'}",
            "",
        ]
    (out / "anchor_check.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"files": files, "sessions": result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["out/live_audit.jsonl"]))
