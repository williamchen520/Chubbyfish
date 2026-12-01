"""Anticipation, episodic future, and action cost (M9).

Future episodes are explicit, not invented by the model:

* a text (what is expected)
* an optional ``at`` time
* valence (good/bad)
* likelihood
* source and confidence

The derived prospect is an expression-layer signal: hope for positive events,
fear/dread for negative ones, increasing as the event gets closer.  It does not
rewrite intentions or traits.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _parse(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.astimezone()


def new(personality: str, text: str, *, at: Any = None,
        valence: float = 0.0, likelihood: float = 0.6,
        source: str = "user", confidence: float = 0.7) -> Dict[str, Any]:
    now = _now()
    return {
        "id": uuid.uuid4().hex,
        "personality": personality,
        "text": _text(text)[:260],
        "at": (_parse(at).isoformat(timespec="seconds") if _parse(at) else None),
        "valence": round(_clamp(valence, -1.0, 1.0), 4),
        "likelihood": round(_clamp(likelihood, 0.0, 1.0), 4),
        "status": "open",
        "source": str(source)[:80],
        "confidence": round(_clamp(confidence, 0.0, 1.0), 4),
        "created_at": now,
        "updated_at": now,
    }


def normalize(raw: Optional[Dict[str, Any]], personality: str) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict) or not _text(raw.get("text")):
        return None
    row = dict(raw)
    row["personality"] = personality
    row["id"] = str(row.get("id") or uuid.uuid4().hex)
    row["text"] = _text(row["text"])[:260]
    row["status"] = row.get("status") if row.get("status") in ("open", "done", "cancelled") else "open"
    row["valence"] = round(_clamp(row.get("valence", 0.0), -1.0, 1.0), 4)
    row["likelihood"] = round(_clamp(row.get("likelihood", 0.6), 0.0, 1.0), 4)
    row["confidence"] = round(_clamp(row.get("confidence", 0.7), 0.0, 1.0), 4)
    row["at"] = row.get("at") if _parse(row.get("at")) else None
    row["updated_at"] = row.get("updated_at") or _now()
    return row


def _proximity(at: Any, now: Optional[datetime] = None) -> float:
    target = _parse(at)
    if target is None:
        return 0.5
    current = now or datetime.now(timezone.utc).astimezone()
    days = (target - current).total_seconds() / 86400.0
    if days < 0:
        return 1.0
    return _clamp(0.2 + 0.8 * (1.0 / (1.0 + days / 3.0)), 0.2, 1.0)


def prospect(rows: Iterable[Dict[str, Any]], now: Optional[datetime] = None) -> Dict[str, Any]:
    upcoming = []
    hope = 0.0
    fear = 0.0
    for row in rows or []:
        if row.get("status", "open") != "open":
            continue
        proximity = _proximity(row.get("at"), now)
        strength = abs(float(row.get("valence", 0.0))) * float(row.get("likelihood", 0.6)) * proximity
        label = "hope" if float(row.get("valence", 0.0)) >= 0 else "fear"
        if label == "hope":
            hope = max(hope, strength)
        else:
            fear = max(fear, strength)
        upcoming.append({
            "id": row.get("id"),
            "text": row.get("text"),
            "at": row.get("at"),
            "valence": row.get("valence"),
            "likelihood": row.get("likelihood"),
            "proximity": round(proximity, 4),
            "label": label,
            "strength": round(strength, 4),
        })
    upcoming.sort(key=lambda item: item["strength"], reverse=True)
    return {
        "hope": round(hope, 4),
        "fear": round(fear, 4),
        "dread": round(fear, 4),
        "upcoming": upcoming[:5],
    }


def affect_bias(prospect_data: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Hope/fear as a bounded affect impulse."""
    if not prospect_data:
        return {"dv": 0.0, "da": 0.0}
    hope = float(prospect_data.get("hope", 0.0))
    fear = float(prospect_data.get("fear", prospect_data.get("dread", 0.0)))
    return {
        "dv": round(max(-0.2, min(0.2, 0.18 * hope - 0.18 * fear)), 6),
        "da": round(max(0.0, min(0.2, 0.12 * fear)), 6),
    }


def summary(prospect_data: Optional[Dict[str, Any]]) -> str:
    if not prospect_data:
        return ""
    upcoming = prospect_data.get("upcoming") or []
    if not upcoming:
        return ""
    lines = []
    for row in upcoming[:3]:
        when = f"（{row.get('at')}）" if row.get("at") else ""
        lines.append(
            f"{row.get('label')} {float(row.get('strength', 0)):.2f}："
            f"{row.get('text')}{when}"
        )
    return "\n".join(lines)
