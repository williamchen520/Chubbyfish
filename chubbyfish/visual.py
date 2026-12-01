"""Deterministic posture -> Live2D intent mapping.

This is a projection, not a second affect model: the engine decides the
posture, this module turns it into a small, allowlisted visual intent. It never
writes raw Live2D parameters and never sees raw user text.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

BASE = {
    "deliberate": {"expression": "focus", "motion": "think", "gaze": "down"},
    "terse": {"expression": "neutral", "motion": "nod", "gaze": "user"},
    "probe": {"expression": "curious", "motion": "tilt", "gaze": "user"},
    "soothe": {"expression": "gentle", "motion": "pat", "gaze": "user"},
    "banter": {"expression": "smile", "motion": "bounce", "gaze": "user"},
    "tool_report": {"expression": "working", "motion": "type", "gaze": "down"},
    "set_boundary": {"expression": "serious", "motion": "cross", "gaze": "user"},
    "handoff": {"expression": "apologetic", "motion": "wave", "gaze": "away"},
}

PRIORITY = {
    "set_boundary": 4,
    "handoff": 3,
    "tool_report": 3,
    "soothe": 2,
    "probe": 1,
    "deliberate": 1,
    "banter": 1,
    "terse": 1,
}

EMOTION_EXPRESSION = {
    "joy": "smile",
    "sadness": "gentle",
    "anger": "serious",
    "anxiety": "worried",
    "fatigue": "tired",
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def build(
    behavior: str,
    sequence: Optional[List[str]] = None,
    affect: Optional[Dict[str, float]] = None,
    states: Optional[Dict[str, float]] = None,
    mode: str = "normal",
    appraisal: Optional[Dict[str, Any]] = None,
    cfg: Optional[Dict[str, Any]] = None,
    *,
    regulation: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True):
        return None
    affect = affect or {}
    states = states or {}
    emotions = (appraisal or {}).get("emotions") or {}
    regulation = regulation or {}
    regulated_episodes = regulation.get("episodes") or []
    if regulated_episodes:
        # The visual channel should see the expressed, not the felt, intensity.
        emotions = {
            str(row.get("name")): float(row.get("expressed_intensity", 0.0))
            for row in regulated_episodes
            if row.get("name")
        }
    acts = [name for name in (sequence or []) if name in BASE] or ([behavior] if behavior in BASE else [])
    if not acts:
        return None

    valence = _clamp(float(affect.get("valence", 0.0)), -1.0, 1.0)
    arousal = _clamp(float(affect.get("arousal", 0.0)), -1.0, 1.0)
    fatigue = _clamp(float(states.get("fatigue", 0.2)), 0.0, 1.0)
    safety = _clamp(float(states.get("safety", 0.7)), 0.0, 1.0)
    rapport = _clamp(float(states.get("rapport", 0.0)), 0.0, 1.0)

    base = BASE[acts[0]]
    expression = base["expression"]
    if base["expression"] not in ("serious", "apologetic"):
        top_emotion = max(emotions, key=emotions.get) if emotions else ""
        if top_emotion and float(emotions.get(top_emotion, 0.0)) >= 0.4:
            expression = EMOTION_EXPRESSION.get(top_emotion, expression)
        if mode == "defensive" or safety < 0.3:
            expression = "serious"
        elif mode == "withdrawn" or fatigue > 0.65:
            expression = "tired"
        elif mode == "warm" and expression in ("neutral", "focus"):
            expression = "gentle"

    intensity = _clamp(
        0.45 + 0.25 * arousal + 0.15 * abs(valence) + 0.10 * rapport - 0.10 * fatigue,
        0.25,
        0.90,
    )
    regulation_ratio = 1.0
    if regulated_episodes:
        felt = sum(float(row.get("felt_intensity", 0.0)) for row in regulated_episodes)
        expressed = sum(float(row.get("expressed_intensity", 0.0)) for row in regulated_episodes)
        regulation_ratio = expressed / felt if felt > 0 else 1.0
        intensity = _clamp(intensity * (0.55 + 0.45 * regulation_ratio), 0.20, 0.90)
    duration = int(_clamp(1000 + intensity * 900, 900, 2200) * float(cfg.get("duration_scale", 1.0)))
    max_queue = max(1, min(4, int(cfg.get("max_queue", 3))))

    queue = []
    at_ms = 0
    for index, name in enumerate(acts[:max_queue]):
        item = BASE[name]
        queue.append({
            "behavior": name,
            "expression": expression if index == 0 else item["expression"],
            "motion": item["motion"],
            "gaze": item["gaze"],
            "at_ms": at_ms,
            "duration_ms": duration,
        })
        at_ms += int(duration * 0.85)

    top_emotion = max(emotions, key=emotions.get) if emotions else None
    return {
        "expression": queue[0]["expression"],
        "motion": queue[0]["motion"],
        "gaze": queue[0]["gaze"],
        "intensity": round(intensity, 4),
        "duration_ms": duration,
        "priority": PRIORITY.get(acts[0], 1),
        "queue": queue,
        "source": {
            "behavior": behavior,
            "emotion": top_emotion,
            "mode": mode,
            "sequence": list(sequence or []),
            "regulation": regulation.get("strategy", "none"),
            "regulation_ratio": round(regulation_ratio, 4),
        },
    }
