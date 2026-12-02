"""Thresholds and flattening for the local telemetry monitor."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# (low_warning, high_warning); None means no bound.
THRESHOLDS: Dict[str, Tuple[Optional[float], Optional[float]]] = {
    "affect.valence": (-0.8, 0.8),
    "affect.arousal": (None, 0.85),
    "body.energy": (0.2, None),
    "body.sleep_debt": (None, 0.8),
    "body.tension": (None, 0.8),
    "relationship.trust": (0.2, None),
    "relationship.affection": (0.1, None),
    "relationship.patience": (0.2, None),
    "relationship.fatigue": (None, 0.8),
}

LABELS = {
    "affect.valence": "愉悦 / valence",
    "affect.arousal": "唤醒 / arousal",
    "body.energy": "精力",
    "body.sleep_debt": "睡眠债",
    "body.tension": "紧张",
    "relationship.trust": "信任",
    "relationship.affection": "好感",
    "relationship.patience": "耐心",
    "relationship.fatigue": "关系疲劳",
}


def flatten(snapshot: Dict[str, Any]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for group in ("affect", "body", "relationship"):
        block = snapshot.get(group) or {}
        if not isinstance(block, dict):
            continue
        for key, value in block.items():
            if isinstance(value, (int, float)):
                out[f"{group}.{key}"] = float(value)
    return out


def alerts(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    values = flatten(snapshot)
    for key, (low, high) in THRESHOLDS.items():
        if key not in values:
            continue
        value = values[key]
        reason = ""
        if low is not None and value < low:
            reason = "low"
        elif high is not None and value > high:
            reason = "high"
        if reason:
            rows.append({
                "key": key,
                "label": LABELS.get(key, key),
                "value": round(value, 4),
                "reason": reason,
            })
    return rows
