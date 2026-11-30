"""Goal state: what this turn is trying to protect.

Three goals, normalized to sum to one: task progress, relationship, face.
They are inferred from scenario/text and smoothed across turns. They bias the
posture utility; they never edit traits, affect or memory facts.
"""

from __future__ import annotations

from typing import Dict, Optional

DEFAULT = {"task": 0.34, "relationship": 0.33, "face": 0.33}

SCENARIO_BASE = {
    "task_request": {"task": 0.55, "relationship": 0.25, "face": 0.20},
    "tool_result": {"task": 0.55, "relationship": 0.20, "face": 0.25},
    "user_distress": {"task": 0.20, "relationship": 0.60, "face": 0.20},
    "user_hostility": {"task": 0.20, "relationship": 0.30, "face": 0.50},
    "user_praise": {"task": 0.20, "relationship": 0.55, "face": 0.25},
    "casual_chat": {"task": 0.25, "relationship": 0.50, "face": 0.25},
    "ambiguous_request": {"task": 0.40, "relationship": 0.30, "face": 0.30},
    "closing": {"task": 0.20, "relationship": 0.45, "face": 0.35},
}

TASK_CUES = ("帮我", "查一下", "写一", "改一下", "翻译", "总结", "计算", "整理", "列个")
RELATION_CUES = ("谢谢", "喜欢你", "陪我", "抱抱", "安慰", "难过", "累")
FACE_CUES = ("不要", "别", "催", "闭嘴", "滚", "没用", "边界", "拒绝")

BIAS = {
    "task": {"deliberate": 0.5, "probe": 0.4, "tool_report": 0.3},
    "relationship": {"soothe": 0.5, "banter": 0.3, "probe": 0.1},
    "face": {"set_boundary": 0.6, "terse": 0.3, "handoff": 0.2},
}


def _normalize(values: Dict[str, float]) -> Dict[str, float]:
    total = sum(max(0.0, float(v)) for v in values.values())
    if total <= 0:
        return dict(DEFAULT)
    return {k: round(max(0.0, float(v)) / total, 4) for k, v in values.items()}


def infer(scenario: str, text: str = "", previous: Optional[Dict] = None,
          cfg: Optional[Dict] = None) -> Dict[str, float]:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True):
        return dict(DEFAULT)
    base = dict(SCENARIO_BASE.get(scenario, DEFAULT))
    value = text or ""
    if any(cue in value for cue in TASK_CUES):
        base["task"] += 0.15
    if any(cue in value for cue in RELATION_CUES):
        base["relationship"] += 0.15
    if any(cue in value for cue in FACE_CUES):
        base["face"] += 0.15
    base = _normalize(base)
    prev = previous or {}
    alpha = max(0.0, min(1.0, float(cfg.get("smoothing", 0.6))))
    blended = {
        k: alpha * float(prev.get(k, DEFAULT[k])) + (1.0 - alpha) * base[k]
        for k in DEFAULT
    }
    return _normalize(blended)


def bias(goals: Dict[str, float], cfg: Optional[Dict] = None) -> Dict[str, float]:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", True):
        return {}
    gain = float(cfg.get("gain", 0.35))
    out: Dict[str, float] = {}
    for goal, weight in goals.items():
        for behavior, value in BIAS.get(goal, {}).items():
            out[behavior] = out.get(behavior, 0.0) + gain * float(weight) * value
    return {k: round(v, 4) for k, v in out.items()}
