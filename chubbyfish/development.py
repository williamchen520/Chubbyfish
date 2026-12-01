"""Bounded learning and development (M7).

This is not an unbounded self-modifying model.  It records deliberate practice,
skill ceilings, and significant life events, with source and timestamps.  The
slow state should change across weeks, not within a single reply.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

MAX_SKILLS = 32
MAX_EVENTS = 40


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def empty(personality: str) -> Dict[str, Any]:
    return {
        "version": 1,
        "personality": personality,
        "skills": [],
        "life_events": [],
        "updated_at": _now(),
    }


def normalize(raw: Optional[Dict[str, Any]], personality: str) -> Dict[str, Any]:
    base = empty(personality)
    if not isinstance(raw, dict):
        return base
    skills = []
    for row in raw.get("skills") or []:
        if not isinstance(row, dict) or not _text(row.get("name")):
            continue
        skills.append({
            "name": _text(row["name"])[:80],
            "level": round(_clamp(row.get("level", 0.1)), 4),
            "attempts": int(row.get("attempts", 0)),
            "successes": int(row.get("successes", 0)),
            "last_practiced_at": row.get("last_practiced_at"),
            "source": str(row.get("source") or "practice")[:60],
        })
    events = []
    for row in raw.get("life_events") or []:
        if not isinstance(row, dict) or not _text(row.get("text")):
            continue
        events.append({
            "id": str(row.get("id") or uuid.uuid4().hex),
            "text": _text(row["text"])[:240],
            "kind": str(row.get("kind") or "event")[:40],
            "impact": round(_clamp(row.get("impact", 0.0), -1.0, 1.0), 4),
            "occurred_at": row.get("occurred_at") or _now(),
            "source": str(row.get("source") or "event")[:60],
        })
    base["skills"] = skills[-MAX_SKILLS:]
    base["life_events"] = events[-MAX_EVENTS:]
    base["updated_at"] = raw.get("updated_at") or base["updated_at"]
    return base


def practice(state: Dict[str, Any], skill: str, success: bool,
             *, source: str = "practice") -> Dict[str, Any]:
    out = normalize(state, str(state.get("personality", "")))
    name = _text(skill)[:80]
    if not name:
        return out
    row = next((item for item in out["skills"] if item["name"].casefold() == name.casefold()), None)
    if row is None:
        row = {
            "name": name, "level": 0.1, "attempts": 0, "successes": 0,
            "last_practiced_at": None, "source": source,
        }
        out["skills"].append(row)
    row["attempts"] += 1
    if success:
        row["successes"] += 1
        # Diminishing returns; no single success can jump the ceiling.
        gain = 0.055 * (1.0 - float(row["level"]))
        row["level"] = round(_clamp(float(row["level"]) + gain, 0.0, 0.95), 4)
    else:
        row["level"] = round(_clamp(float(row["level"]) - 0.005, 0.0, 0.95), 4)
    row["last_practiced_at"] = _now()
    row["source"] = source
    out["skills"] = out["skills"][-MAX_SKILLS:]
    out["updated_at"] = _now()
    return out


def life_event(state: Dict[str, Any], text: str, *, kind: str = "event",
               impact: float = 0.0, source: str = "event") -> Dict[str, Any]:
    out = normalize(state, str(state.get("personality", "")))
    body = _text(text)
    if not body:
        return out
    out["life_events"].append({
        "id": uuid.uuid4().hex,
        "text": body[:240],
        "kind": str(kind)[:40],
        "impact": round(_clamp(impact, -1.0, 1.0), 4),
        "occurred_at": _now(),
        "source": str(source)[:60],
    })
    out["life_events"] = out["life_events"][-MAX_EVENTS:]
    out["updated_at"] = _now()
    return out


def summary(state: Optional[Dict[str, Any]], limit: int = 4) -> str:
    if not state:
        return ""
    lines = []
    skills = sorted(state.get("skills") or [], key=lambda row: float(row.get("level", 0.0)), reverse=True)
    if skills:
        lines.append("技能：" + "；".join(
            f"{row.get('name')} {float(row.get('level', 0)):.2f}" for row in skills[:limit]
        ))
    events = list(state.get("life_events") or [])[-limit:]
    if events:
        lines.append("经历：" + "；".join(str(row.get("text", "")) for row in events))
    return "\n".join(lines)


def digest(state: Optional[Dict[str, Any]]) -> str:
    import hashlib
    raw = repr(sorted((state or {}).items())).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]
