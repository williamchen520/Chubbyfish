"""Observation-only sequence metrics: run lengths and lag-1 dependence."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence


def sequence_stats(sequence: Sequence[str]) -> Dict[str, float]:
    values = [str(v) for v in sequence if v]
    n = len(values)
    if n == 0:
        return {"n": 0, "switches": 0, "switch_rate": 0.0, "mean_run": 0.0,
                "max_run": 0, "lag1_same": 0.0, "chance_same": 0.0, "lag1_lift": 0.0}
    switches = sum(1 for a, b in zip(values, values[1:]) if a != b)
    pairs = max(1, n - 1)
    same = sum(1 for a, b in zip(values, values[1:]) if a == b)
    lag1_same = same / pairs
    freq = Counter(values)
    chance_same = sum((count / n) ** 2 for count in freq.values())
    lift = 0.0 if chance_same >= 1.0 else (lag1_same - chance_same) / (1.0 - chance_same)

    runs = []
    current = 1
    for a, b in zip(values, values[1:]):
        if a == b:
            current += 1
        else:
            runs.append(current)
            current = 1
    runs.append(current)
    return {
        "n": n,
        "switches": switches,
        "switch_rate": round(switches / pairs, 4),
        "mean_run": round(sum(runs) / len(runs), 4),
        "max_run": max(runs),
        "lag1_same": round(lag1_same, 4),
        "chance_same": round(chance_same, 4),
        "lag1_lift": round(lift, 4),
    }


def aggregate(sessions: Sequence[Dict[str, float]]) -> Dict[str, float]:
    total = sum(int(s.get("n", 0)) for s in sessions)
    if not total:
        return {"sessions": len(sessions), "n": 0}
    weighted = {}
    for key in ("switch_rate", "mean_run", "lag1_same", "chance_same", "lag1_lift"):
        weighted[key] = round(
            sum(float(s.get(key, 0.0)) * int(s.get("n", 0)) for s in sessions) / total, 4
        )
    weighted["sessions"] = len(sessions)
    weighted["n"] = total
    return weighted
