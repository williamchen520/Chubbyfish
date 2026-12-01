"""Discrete emotion episodes and regulation (M5).

The affect layer is a two-dimensional fast variable.  This module adds an
expression-facing episode view: a named emotion, its object, its cause, and an
action tendency.  Regulation changes *expression* without pretending the
underlying feeling disappeared.

This is a rule-based functional model, not a clinical emotion assessment.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

LABELS = {
    "joy": "开心",
    "anger": "生气",
    "sadness": "难过",
    "anxiety": "不安",
    "fatigue": "疲惫",
    "tenderness": "心软",
    "loneliness": "想念",
}

TENDENCIES = {
    "joy": "share",
    "anger": "set_boundary",
    "sadness": "seek_support",
    "anxiety": "probe",
    "fatigue": "rest",
    "tenderness": "soothe",
    "loneliness": "approach",
}

STRATEGIES = ("none", "reappraisal", "suppression", "distance", "savoring")


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _object_for(scenario: str, events: Iterable[Any]) -> str:
    types = {str(getattr(e, "type", "")) for e in events}
    if types & {"user_hostility", "user_praise"}:
        return "user"
    if scenario in ("task_request", "tool_result", "tool_failure"):
        return "task"
    if scenario == "user_distress":
        return "user"
    return "situation"


def derive(
    appraisal_emotions: Dict[str, float],
    *,
    scenario: str = "",
    events: Iterable[Any] = (),
    body_state: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Convert appraisal scores into named episodes with object and tendency."""
    object_name = _object_for(scenario, events)
    body = body_state or {}
    episodes = []
    for name, raw in appraisal_emotions.items():
        intensity = _clamp(raw)
        if intensity < 0.05:
            continue
        if name == "fatigue" and float(body.get("sleep_debt", 0.0)) > 0.65:
            intensity = _clamp(intensity + 0.1)
        episodes.append({
            "name": name,
            "label": LABELS.get(name, name),
            "felt_intensity": round(intensity, 4),
            "expressed_intensity": round(intensity, 4),
            "object": object_name,
            "cause": scenario or "event",
            "action_tendency": TENDENCIES.get(name, "none"),
            "source": "appraisal",
            "confidence": 0.85,
            "regulation": "none",
        })
    # Tenderness is a relational blend, not a sixth appraisal variable.
    if float(appraisal_emotions.get("joy", 0.0)) > 0.25 and object_name == "user":
        episodes.append({
            "name": "tenderness", "label": LABELS["tenderness"],
            "felt_intensity": round(min(0.8, float(appraisal_emotions["joy"]) * 0.7), 4),
            "expressed_intensity": round(min(0.8, float(appraisal_emotions["joy"]) * 0.7), 4),
            "object": "user", "cause": scenario or "user", "action_tendency": "soothe",
            "source": "blend", "confidence": 0.6, "regulation": "none",
        })
    episodes.sort(key=lambda row: row["felt_intensity"], reverse=True)
    return episodes


def choose_strategy(episodes: List[Dict[str, Any]], requested: str = "auto",
                    body_state: Optional[Dict[str, Any]] = None) -> str:
    if requested in STRATEGIES:
        return requested
    body = body_state or {}
    top = episodes[0] if episodes else None
    if top is None:
        return "none"
    if top["name"] == "anger" and top["felt_intensity"] >= 0.45:
        return "reappraisal"
    if top["name"] == "fatigue" and float(body.get("sleep_debt", 0.0)) >= 0.6:
        return "suppression"
    if top["name"] == "joy" and top["felt_intensity"] >= 0.4:
        return "savoring"
    return "none"


def regulate(
    episodes: List[Dict[str, Any]],
    strategy: str = "auto",
    body_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    chosen = choose_strategy(episodes, strategy, body_state)
    regulated = [dict(row) for row in episodes]
    cost = {"tension": 0.0, "fatigue": 0.0}
    if chosen == "reappraisal":
        for row in regulated:
            row["felt_intensity"] = round(row["felt_intensity"] * 0.78, 4)
            row["expressed_intensity"] = round(row["expressed_intensity"] * 0.72, 4)
            row["regulation"] = chosen
            if row["action_tendency"] == "set_boundary":
                row["action_tendency"] = "probe"
        cost["tension"] = 0.04
    elif chosen == "suppression":
        for row in regulated:
            row["expressed_intensity"] = round(row["expressed_intensity"] * 0.55, 4)
            row["regulation"] = chosen
        cost = {"tension": 0.12, "fatigue": 0.04}
    elif chosen == "distance":
        for row in regulated:
            row["felt_intensity"] = round(row["felt_intensity"] * 0.68, 4)
            row["expressed_intensity"] = round(row["expressed_intensity"] * 0.55, 4)
            row["regulation"] = chosen
        cost["tension"] = 0.02
    elif chosen == "savoring":
        for row in regulated:
            if row["name"] in ("joy", "tenderness"):
                row["felt_intensity"] = round(min(1.0, row["felt_intensity"] * 1.12), 4)
                row["expressed_intensity"] = round(min(1.0, row["expressed_intensity"] * 1.18), 4)
            row["regulation"] = chosen
    else:
        for row in regulated:
            row["regulation"] = "none"
    return {
        "strategy": chosen,
        "episodes": regulated,
        "cost": cost,
        "note": "regulation changes expression, not the existence of the feeling",
    }


EPISODE_AFFECT_WEIGHTS = {
    "joy": (0.14, 0.02),
    "tenderness": (0.10, 0.01),
    "anger": (-0.18, 0.06),
    "sadness": (-0.13, 0.02),
    "anxiety": (-0.14, 0.06),
    "fatigue": (-0.08, 0.0),
    "loneliness": (-0.12, 0.02),
}


def affect_bias(
    episodes: Optional[List[Dict[str, Any]]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Persistent emotion episodes bias the next affect state.

    This is deliberately a bounded carry-over.  Repeated episodes can keep a
    mood tilted (positive feedback), but each step is capped.
    """
    if not episodes:
        return {"dv": 0.0, "da": 0.0, "sources": []}
    cfg = dict(cfg or {})
    gain = max(0.0, float(cfg.get("episode_carryover_gain", 0.15)))
    max_bias = max(0.0, float(cfg.get("max_episode_bias", 0.12)))
    total_v = 0.0
    total_a = 0.0
    sources = []
    for row in episodes:
        name = str(row.get("name", ""))
        weight = EPISODE_AFFECT_WEIGHTS.get(name)
        if weight is None:
            continue
        felt = float(row.get("felt_intensity", 0.0))
        if felt <= 0.02:
            continue
        dv = gain * felt * weight[0]
        da = gain * felt * weight[1]
        total_v += dv
        total_a += da
        sources.append({
            "name": name,
            "object": row.get("object"),
            "felt": round(felt, 4),
            "dv": round(dv, 6),
            "da": round(da, 6),
        })
    return {
        "dv": round(max(-max_bias, min(max_bias, total_v)), 6),
        "da": round(max(-max_bias, min(max_bias, total_a)), 6),
        "sources": sources[:8],
    }


def rumination(
    episodes: Optional[List[Dict[str, Any]]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """A bounded intrusive re-activation of the strongest negative episode."""
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True) or not episodes:
        return {"active": False, "dv": 0.0, "da": 0.0, "reason": "disabled"}
    threshold = float(cfg.get("threshold", 0.2))
    gain = max(0.0, float(cfg.get("gain", 0.08)))
    max_bias = max(0.0, float(cfg.get("max_bias", 0.06)))
    candidates = []
    for row in episodes:
        name = str(row.get("name", ""))
        weight = EPISODE_AFFECT_WEIGHTS.get(name)
        if weight is None or weight[0] >= 0:
            continue
        felt = float(row.get("felt_intensity", 0.0))
        if felt >= threshold:
            candidates.append((felt, row, weight))
    if not candidates:
        return {"active": False, "dv": 0.0, "da": 0.0, "reason": "below_threshold"}
    felt, row, weight = max(candidates, key=lambda item: item[0])
    dv = max(-max_bias, min(max_bias, gain * felt * weight[0]))
    da = max(-max_bias, min(max_bias, gain * felt * weight[1]))
    return {
        "active": True,
        "name": row.get("name"),
        "label": row.get("label", row.get("name")),
        "object": row.get("object"),
        "cause": row.get("cause"),
        "felt": round(felt, 4),
        "dv": round(dv, 6),
        "da": round(da, 6),
        "thought": f"又想起{row.get('object') or '那件事'}的那一幕。",
        "source": "rumination",
    }


def relieve(
    episodes: Optional[List[Dict[str, Any]]],
    recalled: Optional[List[Dict[str, Any]]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Recalling an emotion knot makes it a little less sharp.

    This is not closure.  It only reduces the felt/expressed intensity of the
    exact episode whose narrative memory was recalled.
    """
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True) or not episodes:
        return {"episodes": list(episodes or []), "relieved": []}
    rate = max(0.0, min(0.5, float(cfg.get("rate", 0.08))))
    recalled_ids = {
        str(row.get("memory_id")) for row in (recalled or [])
        if row.get("memory_id") and row.get("kind") == "emotion_knot"
    }
    if not recalled_ids:
        return {"episodes": list(episodes or []), "relieved": []}
    out = []
    relieved = []
    for row in episodes or []:
        item = dict(row)
        if str(item.get("memory_id") or "") in recalled_ids:
            before = float(item.get("felt_intensity", 0.0))
            item["felt_intensity"] = round(_clamp(before * (1.0 - rate)), 6)
            item["expressed_intensity"] = round(
                _clamp(float(item.get("expressed_intensity", 0.0)) * (1.0 - rate)), 6
            )
            relieved.append({
                "memory_id": item.get("memory_id"),
                "name": item.get("name"),
                "before": round(before, 6),
                "after": item["felt_intensity"],
            })
        out.append(item)
    return {"episodes": out, "relieved": relieved}


def repair(
    episodes: Optional[List[Dict[str, Any]]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """A repair gesture lowers negative episodes; it does not erase history."""
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True) or not episodes:
        return {"episodes": list(episodes or []), "repaired": [], "closed": []}
    rate = max(0.0, min(0.8, float(cfg.get("rate", 0.35))))
    out = []
    repaired = []
    closed = []
    for row in episodes:
        item = dict(row)
        name = str(item.get("name", ""))
        if name in ("anger", "sadness", "anxiety", "loneliness"):
            before = float(item.get("felt_intensity", 0.0))
            item["felt_intensity"] = round(_clamp(before * (1.0 - rate)), 6)
            item["expressed_intensity"] = round(
                _clamp(float(item.get("expressed_intensity", 0.0)) * (1.0 - rate)), 6
            )
            close_threshold = float(cfg.get("close_threshold", 0.15))
            if before >= close_threshold and item["felt_intensity"] >= close_threshold:
                # An explicit repair closes the knot, but the memory text and
                # a residual feeling remain.
                item["felt_intensity"] = round(close_threshold * 0.99, 6)
                item["expressed_intensity"] = round(
                    min(float(item.get("expressed_intensity", 0.0)), item["felt_intensity"]), 6
                )
            item["repaired_at"] = _now()
            repaired.append({
                "name": name, "object": item.get("object"),
                "before": round(before, 6), "after": item["felt_intensity"],
            })
            if before >= close_threshold and item["felt_intensity"] < close_threshold:
                closed.append({"name": name, "object": item.get("object")})
        if item.get("felt_intensity", 0.0) >= 0.04:
            out.append(item)
    return {"episodes": out, "repaired": repaired, "closed": closed}


def relationship_tie(
    episodes: Optional[List[Dict[str, Any]]],
    states: Optional[Dict[str, float]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """Unresolved knots hold relationship states under a soft ceiling.

    This is not a per-turn punishment.  It only prevents trust/safety/rapport
    from rising above a knot-dependent cap; normal feedback can still lower
    them freely, and repair removes the cap.
    """
    cfg = dict(cfg or {})
    out = dict(states or {})
    if not cfg.get("enabled", True) or not out:
        return out
    severity = 0.0
    for row in episodes or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("name")) not in ("anger", "sadness", "anxiety", "loneliness"):
            continue
        felt = float(row.get("felt_intensity", 0.0))
        if felt >= float(cfg.get("unresolved_threshold", 0.15)):
            severity += felt
    if severity <= 0:
        return out
    rate = max(0.0, min(1.0, float(cfg.get("rate", 0.25))))
    caps = cfg.get("caps", {})
    defaults = {"trust": 0.82, "safety": 0.78, "rapport": 0.65, "patience": 0.65}
    for name, base in defaults.items():
        if name not in out:
            continue
        cap = float(caps.get(name, base)) - 0.20 * min(1.0, severity)
        if out[name] > cap:
            out[name] = round(out[name] - rate * (out[name] - cap), 6)
    return out


def merge(
    prior: Optional[List[Dict[str, Any]]],
    incoming: Optional[List[Dict[str, Any]]],
    *,
    dt: float = 1.0,
    half_life_turns: float = 6.0,
    max_episodes: int = 8,
) -> List[Dict[str, Any]]:
    """Decay prior episodes, merge recurring ones, keep distinct emotions.

    Anger and sadness can coexist; they are not collapsed into one label.
    """
    decay = 0.5 ** (max(0.0, float(dt)) / max(0.1, float(half_life_turns)))
    merged: Dict[tuple, Dict[str, Any]] = {}
    for row in prior or []:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        item = dict(row)
        item["felt_intensity"] = round(_clamp(float(item.get("felt_intensity", 0.0)) * decay), 6)
        item["expressed_intensity"] = round(_clamp(float(item.get("expressed_intensity", 0.0)) * decay), 6)
        if item["felt_intensity"] < 0.04:
            continue
        key = (str(item.get("name")), str(item.get("object")), str(item.get("cause")))
        merged[key] = item
    for row in incoming or []:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        item = dict(row)
        key = (str(item.get("name")), str(item.get("object")), str(item.get("cause")))
        old = merged.get(key)
        if old is None:
            merged[key] = item
        else:
            # Recurrence strengthens; it does not simply replace.
            old["felt_intensity"] = round(_clamp(float(old.get("felt_intensity", 0)) + 0.7 * float(item.get("felt_intensity", 0))), 6)
            old["expressed_intensity"] = round(_clamp(float(old.get("expressed_intensity", 0)) + 0.7 * float(item.get("expressed_intensity", 0))), 6)
            old.update({
                "action_tendency": item.get("action_tendency", old.get("action_tendency")),
                "regulation": item.get("regulation", old.get("regulation")),
                "updated_at": item.get("updated_at"),
            })
    values = sorted(merged.values(), key=lambda item: float(item.get("felt_intensity", 0)), reverse=True)
    return values[:max(1, int(max_episodes))]


def decay_episodes(
    episodes: Optional[List[Dict[str, Any]]],
    *,
    now: Optional[float] = None,
    half_life_hours: float = 48.0,
) -> List[Dict[str, Any]]:
    """Decay long-term episodes by wall-clock time since they were last seen."""
    if not episodes:
        return []
    current = float(now) if now is not None else datetime.now(timezone.utc).timestamp()
    half = max(0.1, float(half_life_hours))
    out = []
    for row in episodes:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        item = dict(row)
        stamp = item.get("last_seen_at") or item.get("updated_at")
        try:
            then = datetime.fromisoformat(str(stamp)).timestamp()
        except (TypeError, ValueError):
            then = current
        hours = max(0.0, (current - then) / 3600.0)
        factor = 0.5 ** (hours / half)
        item["felt_intensity"] = round(_clamp(float(item.get("felt_intensity", 0.0)) * factor), 6)
        item["expressed_intensity"] = round(_clamp(float(item.get("expressed_intensity", 0.0)) * factor), 6)
        if item["felt_intensity"] < 0.04:
            continue
        out.append(item)
    return out


def persistent_summary(episodes: Optional[List[Dict[str, Any]]], limit: int = 5) -> str:
    if not episodes:
        return ""
    lines = []
    for row in episodes[:limit]:
        lines.append(
            f"{row.get('label', row.get('name'))}（{row.get('object')}，"
            f"感受 {float(row.get('felt_intensity', 0)):.2f} / "
            f"表达 {float(row.get('expressed_intensity', 0)):.2f}，"
            f"{row.get('action_tendency', 'none')}）"
        )
    return "\n".join(lines)


def summary(regulation: Optional[Dict[str, Any]], limit: int = 3) -> str:
    if not regulation:
        return ""
    strategy = regulation.get("strategy", "none")
    episodes = regulation.get("episodes") or []
    lines = [f"调节方式：{strategy}"]
    for row in episodes[:limit]:
        lines.append(
            f"{row.get('label')}（对象：{row.get('object')}，"
            f"感受 {float(row.get('felt_intensity', 0)):.2f} / "
            f"表达 {float(row.get('expressed_intensity', 0)):.2f}，"
            f"倾向：{row.get('action_tendency')}）"
        )
    cost = regulation.get("cost") or {}
    if cost.get("tension") or cost.get("fatigue"):
        lines.append(f"调节成本：紧张 +{cost.get('tension', 0):.2f}，疲劳 +{cost.get('fatigue', 0):.2f}")
    return "\n".join(lines)
