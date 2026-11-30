"""Score two independent annotation sheets.

    python research/annotation/score.py --a a.csv --b b.csv --out out/annotation_score.md

Categorical fields use Cohen's kappa; 1-5 state ratings use ICC(2,1).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

STATES = ("trust", "rapport", "patience", "fatigue", "safety", "engagement")
CATEGORICAL = ("label_behavior", "label_second_act", "label_memory_relevant")


def cohen_kappa(left, right):
    pairs = [(a, b) for a, b in zip(left, right) if a and b]
    if not pairs:
        return None
    total = len(pairs)
    observed = sum(1 for a, b in pairs if a == b) / total
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    expected = 0.0
    for label in labels:
        p_a = sum(1 for a, _ in pairs if a == label) / total
        p_b = sum(1 for _, b in pairs if b == label) / total
        expected += p_a * p_b
    if expected >= 1.0:
        return 1.0
    return (observed - expected) / (1.0 - expected)


def icc21(matrix):
    """matrix: n subjects x k raters (k=2)."""
    n = len(matrix)
    if n < 2:
        return None
    k = len(matrix[0])
    grand = sum(sum(row) for row in matrix) / (n * k)
    row_means = [sum(row) / k for row in matrix]
    col_means = [sum(row[j] for row in matrix) / n for j in range(k)]
    ssr = k * sum((m - grand) ** 2 for m in row_means)
    ssc = n * sum((m - grand) ** 2 for m in col_means)
    sst = sum((x - grand) ** 2 for row in matrix for x in row)
    sse = sst - ssr - ssc
    msr = ssr / (n - 1)
    msc = ssc / (k - 1)
    mse = sse / ((n - 1) * (k - 1))
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    return (msr - mse) / denom if denom else None


def read_sheet(path):
    with Path(path).open(encoding="utf-8", newline="") as fh:
        return {row["item_id"]: row for row in csv.DictReader(fh)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--out", default="out/annotation_score.md")
    args = ap.parse_args()

    a, b = read_sheet(args.a), read_sheet(args.b)
    shared = sorted(set(a) & set(b))
    result = {"items": len(shared), "categorical": {}, "states": {}}
    for field in CATEGORICAL:
        result["categorical"][field] = cohen_kappa(
            [a[i].get(field, "") for i in shared],
            [b[i].get(field, "") for i in shared],
        )
    for state in STATES:
        key = f"label_{state}"
        pairs = []
        for item in shared:
            try:
                left = float(a[item].get(key, ""))
                right = float(b[item].get(key, ""))
            except (TypeError, ValueError):
                continue
            pairs.append((left, right))
        result["states"][state] = icc21(pairs) if pairs else None

    lines = ["# 标注一致性", "", f"- 共同条目：{len(shared)}", "", "| 字段 | 一致性 |", "|---|---:|"]
    for field, value in result["categorical"].items():
        lines.append(f"| {field}（kappa） | {'—' if value is None else round(value, 3)} |")
    for state, value in result["states"].items():
        lines.append(f"| {state}（ICC） | {'—' if value is None else round(value, 3)} |")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    Path(args.out).with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
