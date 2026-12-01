"""Persistent intentions and prospective memory (M2).

An intention is not a sampled behaviour.  It survives the turn in which it was
formed, has a status and optionally a due time, and can be completed or
cancelled later.  The engine reads due intentions into the prompt; it does not
silently pretend a reminder happened.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

STATUSES = ("open", "done", "cancelled")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _parse(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


def normalize_due(value: Any) -> Optional[str]:
    parsed = _parse(value)
    if parsed is None:
        return None
    return parsed.isoformat(timespec="seconds")


def new(
    personality: str,
    text: str,
    *,
    due_at: Any = None,
    source: str = "user",
    confidence: float = 0.8,
    priority: int = 3,
) -> Dict[str, Any]:
    now = _now()
    return {
        "id": uuid.uuid4().hex,
        "personality": personality,
        "text": _text(text)[:300],
        "status": "open",
        "priority": max(1, min(5, int(priority))),
        "source": str(source)[:80],
        "confidence": round(max(0.0, min(1.0, float(confidence))), 4),
        "created_at": now,
        "updated_at": now,
        "due_at": normalize_due(due_at),
        "completed_at": None,
        "last_notified_at": None,
        "notify_count": 0,
    }


def normalize(raw: Optional[Dict[str, Any]], personality: str) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict) or not _text(raw.get("text")):
        return None
    row = dict(raw)
    row["personality"] = personality
    row["id"] = str(row.get("id") or uuid.uuid4().hex)
    row["text"] = _text(row.get("text"))[:300]
    row["status"] = row.get("status") if row.get("status") in STATUSES else "open"
    row["priority"] = max(1, min(5, int(row.get("priority", 3))))
    row["confidence"] = round(max(0.0, min(1.0, float(row.get("confidence", 0.8)))), 4)
    row["due_at"] = normalize_due(row.get("due_at"))
    row["notify_count"] = int(row.get("notify_count", 0))
    row.setdefault("created_at", _now())
    row["updated_at"] = row.get("updated_at") or _now()
    return row


def is_due(row: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    if row.get("status") != "open" or not row.get("due_at"):
        return False
    target = _parse(row.get("due_at"))
    if target is None:
        return False
    current = now or datetime.now(timezone.utc).astimezone()
    if current.tzinfo is None:
        current = current.astimezone()
    return target <= current


def due(rows: Iterable[Dict[str, Any]], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    return [row for row in rows if is_due(row, now)]


def mark_notified(rows: Iterable[Dict[str, Any]], now: Optional[datetime] = None) -> None:
    stamp = (now or datetime.now(timezone.utc).astimezone()).isoformat(timespec="seconds")
    for row in rows:
        row["last_notified_at"] = stamp
        row["notify_count"] = int(row.get("notify_count", 0)) + 1


def complete(row: Dict[str, Any], *, status: str = "done") -> Dict[str, Any]:
    if status not in ("done", "cancelled"):
        status = "done"
    now = _now()
    updated = dict(row)
    updated["status"] = status
    updated["completed_at"] = now
    updated["updated_at"] = now
    return updated


def summary(rows: Iterable[Dict[str, Any]], limit: int = 5) -> str:
    lines = []
    for row in list(rows)[:limit]:
        due_at = row.get("due_at")
        prefix = f"[{due_at}] " if due_at else ""
        lines.append(prefix + str(row.get("text", "")))
    return "\n".join(lines)
