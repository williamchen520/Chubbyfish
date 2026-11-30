"""Build a pilot annotation batch from a real pet chat memory.json.

    python research/annotation/build_pet_batch.py --out out/pet_annotation_batch.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

STATES = ("trust", "rapport", "patience", "fatigue", "safety", "engagement")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", default=str(Path.home() / ".dsh" / "dsh-pet" / "memory.json"))
    ap.add_argument("--out", default="out/pet_annotation_batch.csv")
    args = ap.parse_args()

    data = json.loads(Path(args.memory).read_text(encoding="utf-8"))
    messages = data["main"]["main"]["messages"]

    header = ["item_id", "session", "turn", "context", "user_text", "agent_reply"]
    header += [f"label_{s}" for s in STATES]
    header += ["label_behavior", "label_second_act", "label_memory_relevant"]

    rows = []
    for index, message in enumerate(messages):
        if message.get("role") != "user":
            continue
        text = str(message.get("content", "")).strip()
        if not text or text.startswith("【你脑子里的记忆】"):
            continue
        reply = ""
        if index + 1 < len(messages) and messages[index + 1].get("role") == "assistant":
            reply = str(messages[index + 1].get("content", "")).strip()
        history = []
        for prev in messages[max(0, index - 4):index]:
            history.append(f"{prev['role']}：{prev.get('content', '')}")
        rows.append({
            "item_id": f"pet-main:{len(rows)}",
            "session": "pet-main",
            "turn": len(rows),
            "context": "\n".join(history),
            "user_text": text,
            "agent_reply": reply,
            "label_behavior": "",
            "label_second_act": "",
            "label_memory_relevant": "",
            **{f"label_{s}": "" for s in STATES},
        })

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"rows": len(rows), "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
