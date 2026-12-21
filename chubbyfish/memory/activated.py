"""ACT-R activation recall and multi-hop spreading (storage-agnostic)."""

from __future__ import annotations

import math
import random
import re
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from .. import activation
from .. import embedding as embedding_module
from .tokens import _tokens, is_synthetic_prompt
from . import context as context_module
from .anchors import anchor_hits, extract_anchors, hash_anchors, row_anchor_hashes as stored_anchor_hashes

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _cjk_chars(text: str) -> set[str]:
    return {char for char in str(text or "") if _CJK_RE.match(char)}


def _access_times(row: Dict, now: float) -> List[float]:
    values = row.get("access_times")
    if isinstance(values, list):
        times = []
        for value in values:
            try:
                times.append(float(value))
            except (TypeError, ValueError):
                continue
        if times:
            return times
    stamp = row.get("ts")
    if isinstance(stamp, str):
        try:
            return [datetime.fromisoformat(stamp).timestamp()]
        except ValueError:
            pass
    return [now]


def recall(memory, session_id: str, query: str, current_turn: int,
           k: int = 3, activation_cfg: Optional[Dict] = None,
           rng: Optional[random.Random] = None,
           now: Optional[float] = None,
           mood_dev: Optional[Sequence[float]] = None,
           embedding_cfg: Optional[Dict] = None,
           person_id: Optional[str] = None,
           context: Optional[Dict] = None) -> List[Dict]:
    """Probabilistic ACT-R recall; low emission is a latent memory, not a delete."""
    if not query:
        return []
    cfg = dict(activation_cfg or {})
    now = time.time() if now is None else float(now)
    if not cfg.get("enabled", True):
        return memory.recall(session_id, query, k=k, current_turn=current_turn,
                             person_id=person_id, context=context)
    with memory._lock:
        memory._ensure_loaded()
        rows = memory._ftt_view(
            list(memory._cache.get(session_id, [])), current_turn,
        )
    if not rows:
        return []
    fts_cfg = dict(cfg.get("fts") or {})
    if fts_cfg.get("prefilter") and not embedding_module.enabled(embedding_cfg or {}):
        try:
            fts_ids = set(memory.search(session_id, query, k=max(16, int(k) * 8)))
            if fts_ids:
                rows = [row for row in rows if str(row.get("memory_id")) in fts_ids]
        except Exception:
            # A search-index failure must never disable recall.
            pass
    q = set(_tokens(query))
    query_anchors = hash_anchors(extract_anchors(query))
    rng = rng or random.Random()
    query_embedding = None
    if embedding_module.enabled(embedding_cfg or {}):
        vectors = embedding_module.embed_texts(embedding_cfg or {}, [query])
        query_embedding = vectors[0] if vectors else None
    tier_cfg = dict(cfg.get("tiers") or {})
    tier_boosts = dict(tier_cfg.get("boosts") or {})
    candidates = []
    for row in rows:
        if str(row.get("status", "active")) != "active":
            continue
        row_tier = str(row.get("tier") or "legacy")
        if row_tier in ("stm", "working"):
            expires = str(row.get("expires_at") or "")
            if expires:
                try:
                    when = datetime.fromisoformat(expires)
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    if when.timestamp() <= now:
                        continue
                except ValueError:
                    pass
        if row_tier == "archive":
            continue
        if is_synthetic_prompt(row.get("text", "")):
            continue
        if person_id and row.get("person_id") and str(row.get("person_id")) != str(person_id):
            continue
        tokens = _tokens(row.get("text", ""))
        t = set(tokens)
        overlap = len(q & t)
        union = len(q | t) or 1
        relevance = overlap / union
        # Chinese bigrams miss short cue words such as "茶" or "猫".
        # Fall back to CJK character overlap only when the bigram signal is
        # absent; this is a recall aid, not a replacement for semantics.
        if relevance <= 0:
            q_chars = _cjk_chars(query)
            if q_chars:
                char_overlap = len(q_chars & _cjk_chars(row.get("text", "")))
                if char_overlap:
                    char_relevance = char_overlap / len(q_chars)
                    if char_relevance >= 0.34:
                        relevance = round(char_relevance * 0.6, 4)
        embedding_similarity = 0.0
        if query_embedding and row.get("embedding"):
            embedding_similarity = embedding_module.cosine(query_embedding, row.get("embedding"))
            if embedding_similarity >= float((embedding_cfg or {}).get("min_similarity", 0.35)):
                relevance = max(relevance, embedding_similarity)
        row_anchor_hashes = stored_anchor_hashes(row)
        anchor_match = anchor_hits(query, row_anchor_hashes)
        if anchor_match:
            # Exact technical anchors are stronger than lexical overlap alone.
            relevance = max(relevance, min(0.95, 0.55 + 0.10 * anchor_match))
        access_turns = row.get("access_turns") or [row.get("turn", 0)]
        access_times = _access_times(row, now)
        row["access_times"] = access_times
        info = activation.activation_score(
            access_turns, current_turn, relevance,
            float(row.get("importance", 5.0)), cfg, rng,
            access_times=access_times, current_time=now,
            mood_dev=mood_dev, affect_tag=row.get("affect_tag"),
            sleep_offset=float(row.get("sleep_offset", 0.0) or 0.0),
            context_boost=(context_module.boost(context, row.get("context"))
                            if context else 0.0),
            suppression=(float(row.get("rif_penalty", 0.0) or 0.0)
                         if (current_turn is not None
                             and int(row.get("rif_until", -1) or -1) >= int(current_turn))
                         else 0.0),
            loop_boost=(float(row.get("loop_boost", 0.0) or 0.0)
                        if row.get("loop_status") == "open" else 0.0),
        )
        tier_boost = float(tier_boosts.get(row_tier, 0.0))
        if tier_boost:
            info = activation.offset(info, tier_boost, cfg)
        if anchor_match:
            info = activation.offset(info, float(cfg.get("anchor_boost", 0.25)), cfg)
        if row.get("consolidated_into"):
            info = activation.offset(
                info,
                -float(cfg.get("consolidation", {}).get("penalty", 0.75)),
                cfg,
            )
        info["tier"] = row_tier
        info["tier_boost"] = round(tier_boost, 4)
        candidates.append({
            "row": row, "tokens": tokens, "info": info,
            "relevance": relevance, "embedding_similarity": embedding_similarity,
            "anchor_hits": anchor_match,
            "safety_guard": bool(row.get("safety_guard")),
        })

    selected = []
    for item in candidates:
        if item["relevance"] <= 0:
            continue
        # Safety constraints are never silently suppressed by activation noise.
        if item.get("safety_guard") or rng.random() < float(item["info"]["probability"]):
            selected.append({**item, "spread_from": None})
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
                    semantic = 0.0
                    if embedding_module.enabled(embedding_cfg or {}):
                        semantic = embedding_module.cosine(
                            parent["row"].get("embedding"),
                            item["row"].get("embedding"),
                        )
                        if semantic < float((embedding_cfg or {}).get("min_similarity", 0.35)):
                            semantic = 0.0
                    edge = activation.edge_weight(
                        item["tokens"], parent["tokens"],
                        item["row"].get("behavior") == parent["row"].get("behavior"),
                        abs(int(item["row"].get("turn", 0)) - int(parent["row"].get("turn", 0))),
                        spread_cfg,
                        semantic_similarity=semantic,
                        use_semantic=bool(semantic),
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

    selected.sort(
        key=lambda item: (bool(item.get("safety_guard")), float(item["info"]["activation"])),
        reverse=True,
    )
    selected = selected[:k]
    if not selected:
        return []

    cap = int(cfg.get("max_accesses", 20))
    with memory._lock:
        for item in selected:
            row = item["row"]
            turns = row.setdefault("access_turns", [])
            turns.append(int(current_turn))
            if len(turns) > cap:
                row["access_turns"] = turns[-cap:]
            times = row.setdefault("access_times", [])
            times.append(round(now, 6))
            if len(times) > cap:
                row["access_times"] = times[-cap:]
        memory._flush()
    return [
        {
            **dict(item["row"]),
            "activation": item["info"]["activation"],
            "recall_probability": item["info"]["probability"],
            "embedding_similarity": item.get("embedding_similarity", 0.0),
            "activation_level": item["info"]["level"],
            "spread_from": item.get("spread_from"),
            "spread_hops": item.get("spread_hops", 0),
            "spread_path": item.get("spread_path", []),
            "anchor_hits": item.get("anchor_hits", 0),
            "safety_guard": bool(item.get("safety_guard")),
        }
        for item in selected
    ]
