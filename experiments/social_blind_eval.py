"""Blind evaluation harness for the social layer (SL-08).

This does not call the engine. It takes two already-generated transcripts
(condition A = social off, B = social on), randomizes the per-turn order, and
writes an anonymized packet plus a separate key. Raters never see the key.

The harness is intentionally strict about the failure mode that matters for a
companion: a social layer may become more "human" while also making the user
feel modelled. The analysis therefore reports naturalness and continuity
separately from the modelled-feeling dimension.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

DIMENSIONS = ("naturalness", "continuity", "modelled_feeling")


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def load_turns(path: str | Path) -> List[str]:
    """Read JSONL assistant turns or plain text lines."""
    rows: List[str] = []
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            rows.append(_clean(line))
            continue
        if isinstance(payload, dict):
            text = payload.get("text") or payload.get("assistant") or payload.get("content")
            if text:
                rows.append(_clean(text))
    return rows


def pair_runs(off: Sequence[str], on: Sequence[str]) -> List[Tuple[str, str]]:
    count = min(len(off), len(on))
    return [(off[i], on[i]) for i in range(count)]


def build_packet(off: Sequence[str], on: Sequence[str],
                 seed: int = 17) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (rater_packet, key); the packet never contains A/B."""
    rng = random.Random(seed)
    packet: List[Dict[str, Any]] = []
    key: List[Dict[str, Any]] = []
    for index, (text_off, text_on) in enumerate(pair_runs(off, on), start=1):
        turns = [("social_off", text_off), ("social_on", text_on)]
        rng.shuffle(turns)
        packet.append({
            "pair": index,
            "first": turns[0][1],
            "second": turns[1][1],
        })
        key.append({
            "pair": index,
            "first": turns[0][0],
            "second": turns[1][0],
        })
    return packet, key


def write_packet(packet: Sequence[Dict[str, Any]], path: str | Path) -> None:
    lines = [
        "# 社会层盲评包",
        "",
        "> 不要看 key。每对回答随机排序，请分别评分。",
        "",
        "评分：1–5，1 = 完全不像，5 = 非常像。",
        "",
    ]
    for item in packet:
        lines.extend([
            f"## Pair {item['pair']}",
            "",
            "### 回答一",
            "",
            item["first"],
            "",
            "### 回答二",
            "",
            item["second"],
            "",
            "---",
            "",
        ])
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def write_scores_template(packet: Sequence[Dict[str, Any]], path: str | Path) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=(
            "rater", "pair", "which", *DIMENSIONS,
        ))
        writer.writeheader()
        for item in packet:
            for which in ("first", "second"):
                writer.writerow({
                    "rater": "",
                    "pair": item["pair"],
                    "which": which,
                    "naturalness": "",
                    "continuity": "",
                    "modelled_feeling": "",
                })


def read_scores(path: str | Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                rows.append({
                    "rater": str(row.get("rater") or ""),
                    "pair": int(row.get("pair", 0)),
                    "which": str(row.get("which") or ""),
                    **{name: float(row[name]) for name in DIMENSIONS},
                })
            except (TypeError, ValueError, KeyError):
                continue
    return rows


def analyze(scores: Iterable[Dict[str, Any]],
            key: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    mapping = {}
    for item in key:
        mapping[(int(item["pair"]), "first")] = item["first"]
        mapping[(int(item["pair"]), "second")] = item["second"]
    buckets: Dict[str, Dict[str, List[float]]] = {
        "social_off": {name: [] for name in DIMENSIONS},
        "social_on": {name: [] for name in DIMENSIONS},
    }
    for row in scores:
        condition = mapping.get((int(row["pair"]), str(row["which"])))
        if condition not in buckets:
            continue
        for name in DIMENSIONS:
            buckets[condition][name].append(float(row[name]))
    means = {
        condition: {name: (round(sum(values) / len(values), 4) if values else None)
                    for name, values in dims.items()}
        for condition, dims in buckets.items()
    }
    off = means["social_off"]
    on = means["social_on"]
    naturalness_gain = _delta(on["naturalness"], off["naturalness"])
    continuity_gain = _delta(on["continuity"], off["continuity"])
    modelled_delta = _delta(on["modelled_feeling"], off["modelled_feeling"])
    passed = (
        naturalness_gain is not None and naturalness_gain > 0
        and continuity_gain is not None and continuity_gain > 0
        and (modelled_delta is None or modelled_delta <= 0)
    )
    return {
        "means": means,
        "naturalness_gain": naturalness_gain,
        "continuity_gain": continuity_gain,
        "modelled_feeling_delta": modelled_delta,
        "passed": passed,
        "kill": bool(modelled_delta is not None and modelled_delta > 0
                     and naturalness_gain is not None and naturalness_gain <= 0),
    }


def _delta(on: float | None, off: float | None) -> float | None:
    if on is None or off is None:
        return None
    return round(on - off, 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--off", required=True)
    parser.add_argument("--on", required=True)
    parser.add_argument("--out", default="out/social_blind_eval")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    packet, key = build_packet(load_turns(args.off), load_turns(args.on), seed=args.seed)
    write_packet(packet, out / "rating_packet.md")
    write_scores_template(packet, out / "scores.csv")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    print(json.dumps({"pairs": len(packet), "out": str(out),
                      "packet": str(out / "rating_packet.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
