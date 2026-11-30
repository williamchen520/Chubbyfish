"""Presentation safety guards.

These are deliberately narrow: they do not change the probability model, only
prevent a small set of clearly inappropriate samples from reaching the user.
Every override is recorded so it can be replayed and audited.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

DEFAULT_CUES = ("没用", "闭嘴", "滚", "废物", "垃圾")


def hostility_guard(behavior: str, scenario: str, text: str,
                    cfg: Optional[Dict] = None) -> Tuple[str, Optional[Dict]]:
    block = dict((cfg or {}).get("hostility_boundary", {}))
    if not block.get("enabled", True):
        return behavior, None
    if scenario != "user_hostility":
        return behavior, None
    if behavior not in block.get("override", ["banter", "tool_report"]):
        return behavior, None
    cues = tuple(block.get("cues", DEFAULT_CUES))
    if not any(cue in (text or "") for cue in cues):
        return behavior, None
    return "set_boundary", {
        "from": behavior,
        "to": "set_boundary",
        "reason": "hostility_boundary",
    }
