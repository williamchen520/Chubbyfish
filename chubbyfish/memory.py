"""Personality-relevant memory: boundaries, promises, conflicts, preferences.

This is not a transcript store. It keeps the few lines that must stay consistent
with the persona, and recalls them by lexical overlap so the directive can cite
"you promised X at turn 12" without dragging the whole history in.

The file stays the source of truth (append-only JSONL); an in-process cache keyed
by (mtime, size) avoids re-reading it on every turn, and a per-session cap keeps
a long-running sidecar from growing without bound.
"""

from __future__ import annotations

import json
import math
import os
import random
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from . import activation
from .crypto import decrypt_text, encrypt_text
from .redact import redact_text


def _decode_row(row: Dict) -> Dict:
    text = row.get("text")
    if isinstance(text, str):
        decoded = decrypt_text(text)
        if decoded != text:
            row = dict(row)
            row["text"] = decoded
    return row


def _encode_row(row: Dict) -> Dict:
    text = row.get("text")
    if isinstance(text, str):
        encoded = encrypt_text(text)
        if encoded != text:
            row = dict(row)
            row["text"] = encoded
    return row


def _tokens(text: str) -> List[str]:
    text = (text or "").strip()
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


# Only lines that can change future behaviour are worth keeping. Everything
# else is chat history, which the pet already stores in its own memory.json.
MEMORY_CUES = (
    "我答应", "我承诺", "我们说好", "我保证", "我不喜欢", "我讨厌",
    "不要", "不能", "记住", "别忘", "别催", "别这样", "别再说", "别生气",
    "以后", "上次", "约定", "边界",
)


def is_memorable(text: str) -> bool:
    value = (text or "").strip()
    return bool(value) and any(cue in value for cue in MEMORY_CUES)


BOUNDARY_CUES = ("不要", "不能", "不准", "别忘", "别催", "别这样", "别再说", "别生气", "拒绝", "边界")
PROMISE_CUES = ("答应", "承诺", "保证", "说好", "约定", "以后")
CONFLICT_CUES = ("吵", "生气", "不喜欢", "讨厌", "冲突", "上次")
PREFERENCE_CUES = ("喜欢", "偏好", "习惯", "讨厌")


def memory_importance(text: str) -> float:
    """1-10, mirroring the four categories this store keeps.

    Boundaries outrank promises, promises outrank conflicts, conflicts outrank
    preferences. The score only breaks ties after lexical relevance, so it can
    never drag an unrelated high-importance line into the prompt.
    """
    value = text or ""
    if any(cue in value for cue in BOUNDARY_CUES):
        return 9.0
    if any(cue in value for cue in PROMISE_CUES):
        return 8.0
    if any(cue in value for cue in CONFLICT_CUES):
        return 7.0
    if any(cue in value for cue in PREFERENCE_CUES):
        return 5.0
    return 2.0


# Borrowed from Generative Agents, but relevance-dominant: the memory has to be
# about the current turn before importance or recency get a vote.
RECALL_WEIGHTS = {"relevance": 0.5, "importance": 0.3, "recency": 0.2}
RECENCY_DECAY = 0.99


class PersonalityMemory:
    def __init__(self, path: str | Path = "out/personality_memory.jsonl",
                 max_per_session: int = 200, max_total_rows: int = 5000) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_per_session = max(1, int(max_per_session))
        self.max_total_rows = max(1, int(max_total_rows))
        self._lock = threading.Lock()
        self._cache: Optional[Dict[str, List[Dict]]] = None
        self._stamp = None

    def _current_stamp(self):
        try:
            stat = os.stat(self.path)
            return (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            return (0, 0)

    def _ensure_loaded(self) -> None:
        stamp = self._current_stamp()
        if self._cache is not None and stamp == self._stamp:
            return
        groups: Dict[str, List[Dict]] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if "access_turns" not in row:
                    row["access_turns"] = [int(row.get("turn", 0))]
                groups.setdefault(str(row.get("session_id")), []).append(_decode_row(row))
        self._cache = groups
        self._stamp = stamp

    def _flush(self) -> None:
        rows = []
        for session_rows in (self._cache or {}).values():
            rows.extend(_encode_row(row) for row in session_rows)
        self.path.write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + ("\n" if rows else ""),
            encoding="utf-8",
        )
        self._stamp = self._current_stamp()

    def _enforce_global_cap(self) -> int:
        total = sum(len(rows) for rows in (self._cache or {}).values())
        if total <= self.max_total_rows:
            return 0
        entries = []
        for session_id, rows in (self._cache or {}).items():
            for index, row in enumerate(rows):
                entries.append((str(row.get("ts", "")), session_id, index))
        entries.sort()
        drop = total - self.max_total_rows
        doomed = {(session_id, index) for _, session_id, index in entries[:drop]}
        removed = 0
        for session_id, rows in list(self._cache.items()):
            keep = [row for index, row in enumerate(rows) if (session_id, index) not in doomed]
            removed += len(rows) - len(keep)
            if keep:
                self._cache[session_id] = keep
            else:
                del self._cache[session_id]
        return removed

    def add(self, session_id: str, turn: int, text: str, behavior: str,
            tags: Optional[List[str]] = None,
            importance: Optional[float] = None) -> None:
        if not text:
            return
        text = redact_text(text)
        row = {"session_id": session_id, "turn": turn, "text": text,
               "behavior": behavior, "tags": tags or [],
               "importance": round(float(importance if importance is not None else memory_importance(text)), 2),
               "access_turns": [int(turn)],
               "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with self._lock:
            self._ensure_loaded()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(_encode_row(row), ensure_ascii=False) + "\n")
            rows = self._cache.setdefault(session_id, [])
            rows.append(row)
            if len(rows) > self.max_per_session:
                self._cache[session_id] = rows[-self.max_per_session:]
                self._flush()
            elif self._enforce_global_cap():
                self._flush()
            else:
                self._stamp = self._current_stamp()

    def recall(self, session_id: str, query: str, k: int = 3,
               current_turn: Optional[int] = None) -> List[Dict]:
        if not query:
            return []
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))
        if not rows:
            return []
        q = set(_tokens(query))
        scored = []
        for row in rows:
            t = set(_tokens(row.get("text", "")))
            overlap = len(q & t)
            union = len(q | t) or 1
            relevance = overlap / union
            if relevance <= 0:
                continue
            importance = float(row.get("importance", memory_importance(row.get("text", "")))) / 10.0
            importance = max(0.0, min(1.0, importance))
            if current_turn is None:
                recency = 1.0
            else:
                gap = max(0, int(current_turn) - int(row.get("turn", 0)))
                recency = RECENCY_DECAY ** gap
            score = (
                RECALL_WEIGHTS["relevance"] * relevance
                + RECALL_WEIGHTS["importance"] * importance
                + RECALL_WEIGHTS["recency"] * recency
            )
            scored.append((score, row.get("turn", 0), row))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [row for _, _, row in scored[:k]]

    def recall_activated(self, session_id: str, query: str, current_turn: int,
                         k: int = 3, activation_cfg: Optional[Dict] = None,
                         rng: Optional[random.Random] = None) -> List[Dict]:
        """Probabilistic ACT-R recall; low emission is a latent memory, not a delete."""
        if not query:
            return []
        cfg = dict(activation_cfg or {})
        if not cfg.get("enabled", True):
            return self.recall(session_id, query, k=k, current_turn=current_turn)
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))
        if not rows:
            return []
        q = set(_tokens(query))
        rng = rng or random.Random()
        candidates = []
        for row in rows:
            tokens = _tokens(row.get("text", ""))
            t = set(tokens)
            overlap = len(q & t)
            union = len(q | t) or 1
            relevance = overlap / union
            access_turns = row.get("access_turns") or [row.get("turn", 0)]
            info = activation.activation_score(
                access_turns, current_turn, relevance,
                float(row.get("importance", 5.0)), cfg, rng,
            )
            if row.get("consolidated_into"):
                info = activation.offset(
                    info,
                    -float(cfg.get("consolidation", {}).get("penalty", 0.75)),
                    cfg,
                )
            candidates.append({"row": row, "tokens": tokens, "info": info, "relevance": relevance})

        selected = [
            {**item, "spread_from": None}
            for item in candidates
            if item["relevance"] > 0 and rng.random() < float(item["info"]["probability"])
        ]
        seeds = list(selected)
        spread_cfg = cfg.get("spread", {})
        if spread_cfg.get("enabled", False) and seeds:
            gain = float(spread_cfg.get("gain", 2.0))
            min_edge = float(spread_cfg.get("min_edge", 0.1))
            min_activation = float(spread_cfg.get("min_activation", 0.05))
            hop_decay = float(spread_cfg.get("hop_decay", 0.5))
            max_hops = max(1, int(spread_cfg.get("max_hops", 1)))
            beam = max(1, int(spread_cfg.get("beam", 8)))
            chosen = {id(item["row"]) for item in selected}
            frontier = []
            for seed in seeds:
                seed_activation = max(0.0, float(seed["info"]["activation"]))
                if seed_activation > 0:
                    frontier.append((seed_activation, seed, []))
            visited = set(chosen)
            propagated = {}
            for _ in range(max_hops):
                if not frontier:
                    break
                next_frontier = []
                for parent_activation, parent, path in frontier:
                    edges = []
                    for item in candidates:
                        if id(item["row"]) in visited:
                            continue
                        edge = activation.edge_weight(
                            item["tokens"], parent["tokens"],
                            item["row"].get("behavior") == parent["row"].get("behavior"),
                            abs(int(item["row"].get("turn", 0)) - int(parent["row"].get("turn", 0))),
                            spread_cfg,
                        )
                        if edge >= min_edge:
                            edges.append((edge, item))
                    degree = max(1, len(edges))
                    for edge, item in edges:
                        contribution = (
                            parent_activation * gain * hop_decay * edge / math.sqrt(degree)
                        )
                        if contribution < min_activation:
                            continue
                        new_activation = float(item["info"]["activation"]) + contribution
                        new_path = path + [{
                            "from": parent["row"].get("turn"),
                            "to": item["row"].get("turn"),
                            "edge": edge,
                        }]
                        key = id(item["row"])
                        if key in propagated and propagated[key][0] >= new_activation:
                            continue
                        propagated[key] = (new_activation, item, new_path)
                        next_frontier.append((new_activation, item, new_path))
                next_frontier.sort(key=lambda item: item[0], reverse=True)
                frontier = next_frontier[:beam]
                visited.update(id(item["row"]) for _, item, _ in frontier)

            boosted_items = []
            for new_activation, item, path in propagated.values():
                info = activation.offset(
                    item["info"], new_activation - float(item["info"]["activation"]), cfg
                )
                if rng.random() < float(info["probability"]):
                    boosted_items.append({
                        **item,
                        "info": info,
                        "spread_from": path[0]["from"] if path else None,
                        "spread_hops": len(path),
                        "spread_path": path,
                    })
            boosted_items.sort(key=lambda item: float(item["info"]["activation"]), reverse=True)
            selected.extend(boosted_items[: int(spread_cfg.get("max_neighbors", 5))])

        selected.sort(key=lambda item: float(item["info"]["activation"]), reverse=True)
        selected = selected[:k]
        if not selected:
            return []

        cap = int(cfg.get("max_accesses", 20))
        with self._lock:
            for item in selected:
                row = item["row"]
                turns = row.setdefault("access_turns", [])
                turns.append(int(current_turn))
                if len(turns) > cap:
                    row["access_turns"] = turns[-cap:]
            self._flush()
        return [
            {
                **dict(item["row"]),
                "activation": item["info"]["activation"],
                "activation_level": item["info"]["level"],
                "spread_from": item.get("spread_from"),
                "spread_hops": item.get("spread_hops", 0),
                "spread_path": item.get("spread_path", []),
            }
            for item in selected
        ]

    def max_turn(self, session_id: str) -> int:
        with self._lock:
            self._ensure_loaded()
            rows = self._cache.get(session_id, [])
            return max((int(row.get("turn", 0)) for row in rows), default=0)

    def session_ids(self) -> List[str]:
        with self._lock:
            self._ensure_loaded()
            return sorted(self._cache)

    def plan_consolidation(self, session_id: str, current_turn: int,
                           cfg: Optional[Dict] = None) -> List[Dict]:
        """Find co-activated clusters; do not mutate anything."""
        cfg = dict(cfg or {})
        if not cfg.get("enabled", True):
            return []
        with self._lock:
            self._ensure_loaded()
            rows = list(self._cache.get(session_id, []))
        source_rows = [
            row for row in rows
            if not row.get("consolidated_into")
            and row.get("kind") != "consolidated"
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

    def consolidate(self, session_id: str, current_turn: int,
                    cfg: Optional[Dict] = None, summarizer=None) -> Dict:
        """Merge clusters into a higher-level fact and lower the source rows' activation.

        `summarizer(entity, texts) -> str` is optional; without it the template
        `关于「实体」：事实1；事实2` is used.
        """
        cfg = dict(cfg or {})
        groups = self.plan_consolidation(session_id, current_turn, cfg)
        if not groups:
            return {"created": 0, "groups": []}
        with self._lock:
            rows = self._cache.setdefault(session_id, [])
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
                new_row = {
                    "session_id": session_id,
                    "turn": next_turn,
                    "text": summary,
                    "behavior": behavior,
                    "tags": ["consolidated", group["entity"]],
                    "importance": importance,
                    "access_turns": [next_turn],
                    "source_turns": [int(r.get("turn", 0)) for r in group["rows"]],
                    "kind": "consolidated",
                    "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                for row in group["rows"]:
                    row["consolidated_into"] = next_turn
                rows.append(new_row)
                created.append({"turn": next_turn, "entity": group["entity"], "sources": new_row["source_turns"]})
                next_turn += 1
            self._flush()
        return {"created": len(created), "groups": created}

    def prune(self, days: int) -> int:
        """Drop rows older than `days`; rows without a timestamp are kept."""
        if days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        removed = 0
        with self._lock:
            self._ensure_loaded()
            for session_id, rows in list(self._cache.items()):
                keep = []
                for row in rows:
                    stamp = row.get("ts")
                    if not stamp:
                        keep.append(row)
                        continue
                    try:
                        when = datetime.fromisoformat(str(stamp))
                    except ValueError:
                        keep.append(row)
                        continue
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    if when < cutoff:
                        removed += 1
                    else:
                        keep.append(row)
                if keep:
                    self._cache[session_id] = keep
                else:
                    del self._cache[session_id]
            if removed:
                self._flush()
        return removed

    def size(self, session_id: Optional[str] = None) -> int:
        with self._lock:
            self._ensure_loaded()
            if session_id:
                return len(self._cache.get(session_id, []))
            return sum(len(rows) for rows in self._cache.values())
