"""LLM pilot annotator (A/B) for the C-stage protocol.

    python research/annotation/llm_annotate.py --batch out/pet_annotation_batch.csv --style a --out out/a.csv

Two styles deliberately differ in wording/temperature; they are an inter-rater
pilot, not a substitute for two humans.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chubbyfish.config import contracts_dir, load_config
from integrations.llm import client_from_env, llm_status

STATES = ("trust", "rapport", "patience", "fatigue", "safety", "engagement")


def behavior_menu():
    cfg = load_config(contracts_dir() / "personalities" / "chubby_ab.json")
    return [(b, cfg.raw["behaviors"]["definitions"][b].get("label", b)) for b in cfg.behaviors]


def prompt(style, behaviors, row):
    menu = "\n".join(f"- {b}：{label}" for b, label in behaviors)
    rules = (
        "你是严格的标注员。先读上下文，再只根据文本判断角色此刻的状态。"
        if style == "a"
        else "你是凭第一印象的标注员。读完对话后给出你认为最自然的状态判断，不要过度推理。"
    )
    return [
        {"role": "system", "content": (
            f"{rules}\n"
            "角色是桌面上的小肥鱼。状态用 1-5 整数：trust 信任、rapport 好感、patience 耐心、"
            "fatigue 疲劳、safety 安全感、engagement 投入。\n"
            "姿态只能选一个：\n" + menu +
            "\n两段式：如果这句话之后还该接一个动作，写成第二个姿态；否则留空。\n"
            "记忆相关性：这句话是否包含应长期记住的边界/承诺/偏好（是/否）。\n"
            "只输出 JSON：{\"trust\":..,\"rapport\":..,\"patience\":..,\"fatigue\":..,\"safety\":..,"
            "\"engagement\":..,\"behavior\":\"..\",\"second_act\":\"..\",\"memory_relevant\":\"是|否\"}。"
        )},
        {"role": "user", "content": (
            f"上下文：\n{row['context']}\n\n用户：{row['user_text']}\n角色回复：{row['agent_reply']}"
        )},
    ]


def parse(reply):
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(reply[start:end + 1])
    except json.JSONDecodeError:
        return None
    out = {}
    for state in STATES:
        try:
            out[f"label_{state}"] = max(1, min(5, int(data.get(state, 3))))
        except (TypeError, ValueError):
            out[f"label_{state}"] = 3
    out["label_behavior"] = str(data.get("behavior", ""))
    out["label_second_act"] = str(data.get("second_act", ""))
    out["label_memory_relevant"] = str(data.get("memory_relevant", "否"))
    return out


def main() -> int:
    status = llm_status()
    if not status["ready"]:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 2
    client = client_from_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default="out/pet_annotation_batch.csv")
    ap.add_argument("--style", choices=("a", "b"), default="a")
    ap.add_argument("--out", default="out/annotation_a.csv")
    args = ap.parse_args()

    with Path(args.batch).open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    behaviors = behavior_menu()
    for row in rows:
        reply = client.complete(prompt(args.style, behaviors, row), temperature=0.0 if args.style == "a" else 0.3)
        labels = parse(reply)
        if labels:
            row.update(labels)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"rows": len(rows), "style": args.style, "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
