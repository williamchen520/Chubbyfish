"""Context-dependent memory (T-06).

Stores a small, interpretable context descriptor on each memory:

    {"hour_bucket": 0..5, "channel": "...", "topic": ["...", ...]}

Recall adds a bounded context similarity to activation. This is a modulation
term; it does not change the base-level ACT-R equation.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .tokens import _tokens

HOUR_BUCKETS = 6


def hour_bucket(local_hour: Optional[float]) -> Optional[int]:
    if local_hour is None:
        return None
    try:
        value = float(local_hour) % 24.0
    except (TypeError, ValueError):
        return None
    return int(value // 4.0) % HOUR_BUCKETS


def make_context(local_hour: Optional[float] = None,
                 channel: str = "",
                 text: str = "") -> Dict[str, Any]:
    tokens = []
    for token in _tokens(text):
        if len(token) >= 2 and token not in tokens:
            tokens.append(token)
    return {
        "hour_bucket": hour_bucket(local_hour),
        "channel": str(channel or "")[:32],
        "topic": tokens[:8],
    }


def _hour_similarity(a: Optional[int], b: Optional[int]) -> float:
    if a is None or b is None:
        return 0.5
    distance = abs(int(a) - int(b)) % HOUR_BUCKETS
    distance = min(distance, HOUR_BUCKETS - distance)
    return 1.0 - distance / (HOUR_BUCKETS / 2.0)


def similarity(a: Optional[Dict[str, Any]],
               b: Optional[Dict[str, Any]]) -> float:
    if not isinstance(a, dict) or not isinstance(b, dict):
        return 0.0
    hour = _hour_similarity(a.get("hour_bucket"), b.get("hour_bucket"))
    channel = 1.0 if (a.get("channel") and a.get("channel") == b.get("channel")) else 0.0
    left = set(a.get("topic") or [])
    right = set(b.get("topic") or [])
    topic = len(left & right) / len(left | right) if (left or right) else 0.0
    return round(max(0.0, min(1.0, 0.4 * hour + 0.2 * channel + 0.4 * topic)), 6)


def boost(context: Optional[Dict[str, Any]], stored: Optional[Dict[str, Any]],
          weight: float = 0.2) -> float:
    if not context or not stored:
        return 0.0
    return round(float(weight) * similarity(context, stored), 6)
