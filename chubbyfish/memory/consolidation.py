"""Offline consolidation: cluster co-activated rows into a higher-level fact."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from .tokens import _tokens


def plan(rows: List[Dict], cfg: Optional[Dict] = None) -> List[Dict]:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True):
        return []
    source_rows = [
        row for row in rows
        if not row.get("consolidated_into")
        and not row.get("candidate_into")
        and row.get("kind") != "consolidated"
        and str(row.get("status", "active")) == "active"
        and not str(row.get("text", "")).startswith("【你脑子里的记忆】")
    ]
    buckets: Dict[str, List[Dict]] = {}
    stop = {
        "这个", "那个", "什么", "我们", "你们", "自己", "现在", "一个", "不是", "可以", "就是",
        "帮你", "给我", "你的", "我的", "答应", "还是", "没有", "知道", "觉得", "真的",
        "然后", "因为", "所以", "但是", "如果", "已经", "这样", "那样", "一下", "一点",
    }
    stop_leading = set("我你他她它这那就还也很是有要会能去来想说想看好对给帮答做用在和跟把被让从到为与或但而所之其上下中外前后时")
    for row in source_rows:
        for token in set(_tokens(row.get("text", ""))):
            if len(token) < 2 or token in stop or token.isdigit():
                continue
            if token[0] in stop_leading:
                continue
            buckets.setdefault(token, []).append(row)
    candidates = sorted(
        buckets.items(),
        key=lambda item: (len(item[1]), sum(float(r.get("importance", 5)) for r in item[1])),
        reverse=True,
    )
    used = set()
    groups = []
    min_group = int(cfg.get("min_group", 2))
    min_access = int(cfg.get("min_access", 2))
    for token, bucket in candidates:
        picked = [row for row in bucket if id(row) not in used]
        if len(picked) < min_group:
            continue
        accesses = sum(len(row.get("access_turns") or [row.get("turn", 0)]) for row in picked)
        if accesses < min_access:
            continue
        groups.append({"entity": token, "rows": picked})
        used.update(id(row) for row in picked)
        if len(groups) >= int(cfg.get("max_groups", 3)):
            break
    return groups


def apply(rows: List[Dict], session_id: str, current_turn: int,
          cfg: Optional[Dict] = None, summarizer=None) -> Dict:
    cfg = dict(cfg or {})
    candidate_mode = bool(cfg.get("candidate_mode", False))
    groups = plan(rows, cfg)
    if not groups:
        return {"created": 0, "groups": []}
    next_turn = max([int(current_turn)] + [int(r.get("turn", 0)) + 1 for r in rows])
    created = []
    for group in groups:
        texts = []
        for row in group["rows"]:
            text = str(row.get("text", ""))
            if text and text not in texts:
                texts.append(text)
        template = f"关于「{group['entity']}」：" + "；".join(texts)
        max_chars = int(cfg.get("max_summary_chars", 240))
        summary = ""
        if summarizer is not None:
            try:
                summary = str(summarizer(group["entity"], texts)).strip()
            except Exception:
                summary = ""
        if not summary:
            summary = template
        summary = summary[:max_chars]
        behaviors = [row.get("behavior", "deliberate") for row in group["rows"]]
        behavior = max(set(behaviors), key=behaviors.count)
        importance = min(10.0, max(float(r.get("importance", 5)) for r in group["rows"]) + 1.0)
        tagged = [
            row for row in group["rows"]
            if isinstance(row.get("affect_tag"), dict)
        ]
        affect_tag_value = None
        if tagged:
            weights = [max(0.1, float(row.get("importance", 5.0))) for row in tagged]
            total = sum(weights)
            affect_tag_value = {
                "v": round(sum(w * float(row["affect_tag"].get("v", 0.0)) for w, row in zip(weights, tagged)) / total, 6),
                "a": round(sum(w * float(row["affect_tag"].get("a", 0.0)) for w, row in zip(weights, tagged)) / total, 6),
            }
        source_turns = [int(r.get("turn", 0)) for r in group["rows"]]
        source_memory_ids = [str(r.get("memory_id")) for r in group["rows"] if r.get("memory_id")]
        new_row = {
            "session_id": session_id,
            "turn": next_turn,
            "text": summary,
            "behavior": behavior,
            "tags": ["consolidated", group["entity"]],
            "importance": importance,
            "access_turns": [next_turn],
            "source_turns": source_turns,
            "source_memory_ids": source_memory_ids,
            "kind": "consolidated",
            "gist": {
                "version": 1,
                "method": "summarizer" if summarizer is not None else "extractive",
                "entity": group["entity"],
                "affect": affect_tag_value or {"v": 0.0, "a": 0.0},
                "source_turns": source_turns,
            },
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if candidate_mode:
            new_row["status"] = "candidate"
        if affect_tag_value:
            new_row["affect_tag"] = affect_tag_value
        for row in group["rows"]:
            if candidate_mode:
                row["candidate_into"] = next_turn
            else:
                row["consolidated_into"] = next_turn
        rows.append(new_row)
        created.append({"turn": next_turn, "entity": group["entity"], "sources": new_row["source_turns"]})
        next_turn += 1
    return {"created": len(created), "groups": created}
