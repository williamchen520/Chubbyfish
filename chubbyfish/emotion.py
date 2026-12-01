"""Discrete emotion episodes and regulation (M5).

The affect layer is a two-dimensional fast variable.  This module adds an
expression-facing episode view: a named emotion, its object, its cause, and an
action tendency.  Regulation changes *expression* without pretending the
underlying feeling disappeared.

This is a rule-based functional model, not a clinical emotion assessment.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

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
