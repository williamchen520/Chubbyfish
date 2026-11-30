"""Offline mapping check: appraisal emotions vs EmoBank V/A.

This is not a model benchmark. It checks whether the appraisal layer's
joy/anger/sadness/anxiety move in the direction EmoBank's human ratings say
they should, and whether the mapping is calibrated by valence.

    python research/external/emobank_check.py --csv out/emobank.csv

Download (CC BY-SA 4.0): https://github.com/JULIELab/EmoBank
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.appraisal import appraise

STATES = {
    "trust": 0.5, "rapport": 0.0, "patience": 0.7,
    "fatigue": 0.2, "safety": 0.7, "engagement": 0.6,
}
TRAITS = {"empathy": 0.65, "tact": 0.65, "prudence": 0.55, "inquiry": 0.5, "liveliness": 0.5}

POSITIVE = ("谢谢", "喜欢", "厉害", "棒", "可爱", "辛苦", "乖", "聪明", "温柔", "好听", "开心", "good", "great", "love", "happy", "nice")
NEGATIVE = ("不喜欢", "笨", "蠢", "滚", "烦", "讨厌", "闭嘴", "没用", "生气", "凶", "坏", "sad", "angry", "hate", "bad", "awful")


def lexicon_score(text):
    """Same weak text channel the chat bridge uses (English words added for EmoBank)."""
    positive = sum(1 for word in POSITIVE if word in text.lower())
    negative = sum(1 for word in NEGATIVE if word in text.lower())
    if not positive and not negative:
        return 0.0
    return max(-1.0, min(1.0, (positive - negative) / 2.0))


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return num / (dx * dy) if dx and dy else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="out/emobank.csv")
    ap.add_argument("--limit", type=int, default=3000)
    ap.add_argument("--out", default="out/emobank_check.md")
    args = ap.parse_args()

    rows = []
    with Path(args.csv).open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                v = (float(row["V"]) - 3.0) / 2.0
                a = (float(row["A"]) - 1.0) / 4.0
                text = row["text"]
            except (KeyError, TypeError, ValueError):
                continue
            rows.append((v, a, text))
            if len(rows) >= args.limit:
                break

    predictions = []
    scores = []
    for v, a, text in rows:
        score = lexicon_score(text)
        scores.append(score)
        result = appraise([], {"explicit": score}, STATES, TRAITS, "casual_chat", arousal=a)
        predictions.append(result.emotions)

    targets = {
        "joy": [max(v, 0.0) for v, _, _ in rows],
        "anger": [max(-v, 0.0) * a for v, a, _ in rows],
        "sadness": [max(-v, 0.0) * (1.0 - a) for v, a, _ in rows],
        "anxiety": [max(-v, 0.0) * a for v, a, _ in rows],
    }
    correlations = {
        name: round(pearson([p[name] for p in predictions], target), 4)
        for name, target in targets.items()
    }
    valence = [v for v, _, _ in rows]
    coverage = sum(1 for s in scores if s != 0) / max(1, len(scores))
    sign_pairs = [(s, v) for s, v in zip(scores, valence) if s != 0 and abs(v) > 0.2]
    sign_accuracy = (
        sum(1 for s, v in sign_pairs if (s > 0) == (v > 0)) / len(sign_pairs)
        if sign_pairs else None
    )

    # calibration of the text score against valence: 4 quantile bins
    pairs = sorted(zip(scores, valence))
    bins = []
    size = max(1, len(pairs) // 4)
    for i in range(0, len(pairs), size):
        chunk = pairs[i:i + size]
        if not chunk:
            continue
        bins.append({
            "score_mean": round(sum(x for x, _ in chunk) / len(chunk), 4),
            "valence_mean": round(sum(y for _, y in chunk) / len(chunk), 4),
        })

    result = {
        "samples": len(rows),
        "lexicon": {
            "coverage": round(coverage, 4),
            "corr_with_valence": round(pearson(scores, valence), 4),
            "sign_accuracy": None if sign_accuracy is None else round(sign_accuracy, 4),
        },
        "appraisal_correlations": correlations,
        "calibration": bins,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# EmoBank 映射检查",
        "",
        f"- 样本：{len(rows)}（EmoBank CC BY-SA 4.0）",
        f"- 弱文本词表覆盖率：{result['lexicon']['coverage']}",
        f"- 词表分数与 valence 相关：{result['lexicon']['corr_with_valence']}",
        f"- 非零分数符号准确率：{result['lexicon']['sign_accuracy']}",
        "",
        "| 情绪 | 与目标的相关 |",
        "|---|---:|",
    ]
    for name, value in correlations.items():
        lines.append(f"| {name} | {value} |")
    lines += ["", "| 文本分数分箱均值 | valence 均值 |", "|---:|---:|"]
    for item in bins:
        lines.append(f"| {item['score_mean']} | {item['valence_mean']} |")
    lines += [
        "",
        "说明：这是弱词表 + 规则映射的方向性检查，不是文本理解或真人情绪验证；"
        "覆盖率低意味着大部分 EmoBank 句子没有被词表命中。",
    ]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
