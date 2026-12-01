"""Emotional echo from recalled memories (M10-A).

A memory can carry the affect deviation that was present when it was encoded.
When it is recalled, a bounded fraction of that deviation returns to the
current affect state.  The current implementation is opt-in and deliberately
small: echo is an impulse into the existing AffectModel, never a trait update.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, Iterable, Optional


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _age_days(row: Dict[str, Any], now: Optional[float] = None) -> float:
    current = float(now) if now is not None else datetime.now().timestamp()
    created = row.get("created_at")
    try:
        stamp = float(created)
    except (TypeError, ValueError):
        stamp = current
    return max(0.0, (current - stamp) / 86400.0)


def estimate(
    recalled: Iterable[Dict[str, Any]],
    now: Optional[float] = None,
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = dict(cfg or {})
    if not cfg.get("enabled", False):
        return {
            "enabled": False, "strength": 0.0, "dv": 0.0, "da": 0.0,
            "sources": [], "reason": "disabled",
        }
    gain = max(0.0, float(cfg.get("gain", 0.3)))
    max_echo = max(0.0, float(cfg.get("max_echo", 0.25)))
    min_tag = max(0.0, float(cfg.get("min_tag_intensity", 0.05)))
    fades = cfg.get("fade_half_life_days", {})
    negative_half = max(1.0, float(fades.get("negative", 30.0)))
    positive_half = max(1.0, float(fades.get("positive", 120.0)))

    weighted_v = 0.0
    weighted_a = 0.0
    total = 0.0
    sources = []
    for row in recalled or []:
        tag = row.get("affect_tag")
        if not isinstance(tag, dict):
            continue
        tv = float(tag.get("v", 0.0))
        ta = float(tag.get("a", 0.0))
        if abs(tv) + abs(ta) < min_tag:
            continue
        r = float(row.get("recall_probability", row.get("activation", 0.0)))
        r = _clamp(r, 0.0, 1.0)
        half = negative_half if tv < 0 else positive_half
        f = 0.5 ** (_age_days(row, now) / half)
        weight = r * f
        total += weight
        weighted_v += weight * tv
        weighted_a += weight * ta
        sources.append({
            "memory_id": row.get("memory_id"),
            "weight": round(weight, 6),
            "fade": round(f, 6),
            "tag": {"v": round(tv, 4), "a": round(ta, 4)},
        })
    if total <= 0:
        return {
            "enabled": True, "strength": 0.0, "dv": 0.0, "da": 0.0,
            "sources": [], "reason": "no_tagged_memory",
        }
    strength = _clamp(total, 0.0, 1.0)
    dv = _clamp(gain * strength * (weighted_v / total), -max_echo, max_echo)
    da = _clamp(gain * strength * (weighted_a / total), -max_echo, max_echo)
    return {
        "enabled": True,
        "strength": round(strength, 6),
        "dv": round(dv, 6),
        "da": round(da, 6),
        "sources": sources[:8],
        "reason": "recalled_tagged_memory",
    }
