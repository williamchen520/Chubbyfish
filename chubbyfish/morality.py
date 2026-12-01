"""Values and moral self-evaluation (M8).

Values come from the persistent self-model.  This module only evaluates the
sampled behaviour against those values; it does not invent a universal moral
code and does not claim that the character feels guilt or pride like a human.

Moral emotions are low-confidence, auditable expression signals:

* pride  - behaviour was consistent with a stated value
* guilt  - a care value was relevant but the behaviour neglected it
* shame  - a boundary value was relevant but the behaviour undercut it

If the self-model has no values, there is no moral evaluation.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

CARE = ("照顾", "共情", "温柔", "不伤害", "关心", "陪伴", "倾听")
HONESTY = ("诚实", "不假装", "不骗", "坦诚", "真实")
BOUNDARY = ("边界", "尊重", "不接受", "不羞辱", "拒绝")
AUTONOMY = ("自由", "自主", "选择")
COMPETENCE = ("可靠", "认真", "做好", "负责")
PLAY = ("轻松", "玩笑", "幽默", "玩")

BEHAVIOUR_VALUES = {
    "soothe": {"care"},
    "probe": {"care", "honesty"},
    "set_boundary": {"boundary"},
    "handoff": {"honesty", "competence"},
    "tool_report": {"competence", "honesty"},
    "deliberate": {"competence"},
    "banter": {"play"},
    "terse": {"honesty"},
}


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _classify(text: str) -> Optional[str]:
    if any(word in text for word in CARE):
        return "care"
    if any(word in text for word in HONESTY):
        return "honesty"
    if any(word in text for word in BOUNDARY):
        return "boundary"
    if any(word in text for word in AUTONOMY):
        return "autonomy"
    if any(word in text for word in COMPETENCE):
        return "competence"
    if any(word in text for word in PLAY):
        return "play"
    return None


def _values(self_model: Optional[Dict[str, Any]]) -> List[Tuple[str, str, float]]:
    out = []
    for section in ("values", "boundaries"):
        for row in (self_model or {}).get(section) or []:
            text = _text(row.get("text") if isinstance(row, dict) else row)
            if not text:
                continue
            issue = _classify(text)
            if issue:
                confidence = float(row.get("confidence", 0.8)) if isinstance(row, dict) else 0.8
                out.append((issue, text, confidence))
    return out


def evaluate(behaviour: str, scenario: str, self_model: Optional[Dict[str, Any]],
             events: Iterable[Any] = ()) -> Dict[str, Any]:
    values = _values(self_model)
    if not values:
        return {"norm_conflict": False, "emotions": [], "source": "no_values"}

    aligned = BEHAVIOUR_VALUES.get(behaviour, set())
    emotions = []
    norm_conflict = False
    types = {str(getattr(e, "type", "")) for e in events}
    distress = scenario == "user_distress" or "user_hostility" in types
    hostility = scenario == "user_hostility" or "user_hostility" in types

    for issue, value, confidence in values:
        if issue in aligned:
            emotions.append({
                "name": "pride",
                "intensity": round(min(0.65, 0.18 + 0.25 * confidence), 4),
                "value": value,
                "behaviour": behaviour,
                "reason": f"行为 {behaviour} 与价值「{value}」一致",
                "confidence": round(0.55 + 0.35 * confidence, 4),
                "source": "self_evaluation",
            })
        elif issue == "care" and distress and behaviour in ("terse", "handoff"):
            norm_conflict = True
            emotions.append({
                "name": "guilt",
                "intensity": round(min(0.6, 0.22 + 0.25 * confidence), 4),
                "value": value,
                "behaviour": behaviour,
                "reason": f"对方需要照顾，但行为 {behaviour} 偏离了「{value}」",
                "confidence": round(0.45 + 0.3 * confidence, 4),
                "source": "self_evaluation",
            })
        elif issue == "boundary" and hostility and behaviour == "banter":
            norm_conflict = True
            emotions.append({
                "name": "shame",
                "intensity": round(min(0.5, 0.18 + 0.2 * confidence), 4),
                "value": value,
                "behaviour": behaviour,
                "reason": f"边界「{value}」被冒犯，行为却转向玩笑",
                "confidence": round(0.4 + 0.3 * confidence, 4),
                "source": "self_evaluation",
            })
    emotions.sort(key=lambda row: row["intensity"], reverse=True)
    return {
        "norm_conflict": norm_conflict,
        "emotions": emotions,
        "values": [value for _, value, _ in values],
        "source": "self_evaluation",
    }


def affect_bias(moral: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Pride/guilt/shame as a bounded affect impulse."""
    if not moral:
        return {"dv": 0.0, "da": 0.0}
    dv = 0.0
    da = 0.0
    for row in moral.get("emotions") or []:
        intensity = float(row.get("intensity", 0.0))
        name = row.get("name")
        if name == "pride":
            dv += 0.12 * intensity
        elif name in ("guilt", "shame"):
            dv -= 0.14 * intensity
            da += 0.05 * intensity
    return {"dv": round(max(-0.2, min(0.2, dv)), 6),
            "da": round(max(-0.2, min(0.2, da)), 6)}


def summary(moral: Optional[Dict[str, Any]], limit: int = 3) -> str:
    if not moral:
        return ""
    emotions = moral.get("emotions") or []
    if not emotions:
        return ""
    lines = [f"规范冲突：{'是' if moral.get('norm_conflict') else '否'}"]
    for row in emotions[:limit]:
        lines.append(
            f"{row.get('name')} {float(row.get('intensity', 0)):.2f}：{row.get('reason')}"
        )
    return "\n".join(lines)
