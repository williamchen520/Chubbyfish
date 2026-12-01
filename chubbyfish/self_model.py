"""Minimal persistent self-model for Chubbyfish (M1).

This is a *functional* self-model, not a claim of consciousness.  It keeps the
parts of identity that must survive a conversation boundary:

* identity: who I am, and a short recent story
* values: what I care about
* boundaries: what I do not accept
* commitments: what I promised, including an optional due time

Every entry carries source, confidence and timestamps.  The model is read into
the decision prompt and updated only through an explicit, auditable API.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def empty(personality: str, display_name: str = "") -> Dict[str, Any]:
    now = _now()
    return {
        "version": 1,
        "personality": personality,
        "identity": {
            "name": display_name or personality,
            "kind": "desktop companion",
            "story": [],
        },
        "values": [],
        "boundaries": [],
        "commitments": [],
        "recent_story": [],
        "updated_at": now,
    }


def _items(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _normalize_item(raw: Any, source: str, confidence: float, now: str,
                    *, commitment: bool = False) -> Optional[Dict[str, Any]]:
    if isinstance(raw, str):
        text = _text(raw)
        extra: Dict[str, Any] = {}
    elif isinstance(raw, dict):
        text = _text(raw.get("text") or raw.get("value") or "")
        extra = dict(raw)
    else:
        return None
    if not text:
        return None
    item = {
        "id": str(extra.get("id") or uuid.uuid4().hex),
        "text": text[:240],
        "source": str(extra.get("source") or source)[:80],
        "confidence": round(max(0.0, min(1.0, float(extra.get("confidence", confidence)))), 4),
        "created_at": str(extra.get("created_at") or now),
        "updated_at": now,
    }
    if commitment:
        item["status"] = str(extra.get("status") or "open")
        item["due_at"] = extra.get("due_at")
    return item


def _add_items(model: Dict[str, Any], field: str, raw: Any, source: str,
               confidence: float, now: str, *, commitment: bool = False) -> int:
    rows = model.setdefault(field, [])
    existing = {_text(row.get("text", "")).casefold(): row for row in rows if isinstance(row, dict)}
    added = 0
    for value in _items(raw):
        item = _normalize_item(value, source, confidence, now, commitment=commitment)
        if item is None:
            continue
        key = item["text"].casefold()
        old = existing.get(key)
        if old is not None:
            # Same fact with new evidence: reinforce, never duplicate.
            old["confidence"] = max(float(old.get("confidence", 0)), item["confidence"])
            old["source"] = item["source"]
            old["updated_at"] = now
            if commitment and item.get("due_at"):
                old["due_at"] = item["due_at"]
            continue
        rows.append(item)
        existing[key] = item
        added += 1
    return added


def apply_patch(model: Dict[str, Any], patch: Dict[str, Any], *, source: str = "user",
                confidence: float = 0.8, now: Optional[str] = None) -> Dict[str, Any]:
    """Apply an explicit self-model patch and return the updated model."""
    updated = dict(model or {})
    now = now or _now()
    current = empty(str(updated.get("personality", "")), str(updated.get("identity", {}).get("name", "")))
    for key, value in current.items():
        updated.setdefault(key, value)
    identity = dict(updated.get("identity") or {})
    if isinstance(patch.get("identity"), dict):
        for key in ("name", "kind", "story"):
            if key in patch["identity"]:
                identity[key] = patch["identity"][key]
    if "name" in patch:
        identity["name"] = patch["name"]
    updated["identity"] = identity
    for field, commitment in (
        ("values", False),
        ("boundaries", False),
        ("commitments", True),
        ("recent_story", False),
    ):
        if field in patch:
            _add_items(updated, field, patch[field], source, confidence, now, commitment=commitment)
    if isinstance(patch.get("complete_commitments"), list):
        done = {_text(x).casefold() for x in patch["complete_commitments"] if _text(x)}
        for row in updated.get("commitments", []):
            if _text(row.get("text", "")).casefold() in done:
                row["status"] = "completed"
                row["updated_at"] = now
    updated["version"] = 1
    updated["updated_at"] = now
    return updated


def summary(model: Optional[Dict[str, Any]], limit: int = 4) -> str:
    """Compact, prompt-safe self summary.  Never include raw user transcripts."""
    if not model:
        return ""
    identity = dict(model.get("identity") or {})
    lines = []
    name = _text(identity.get("name"))
    kind = _text(identity.get("kind"))
    if name or kind:
        lines.append("身份：" + "，".join(x for x in (name, kind) if x))

    def take(field: str) -> List[str]:
        rows = model.get(field) or []
        out = []
        for row in rows:
            if isinstance(row, dict) and _text(row.get("text")):
                out.append(_text(row["text"]))
            elif isinstance(row, str) and _text(row):
                out.append(_text(row))
            if len(out) >= limit:
                break
        return out

    values = take("values")
    boundaries = take("boundaries")
    commitments = [
        _text(row.get("text"))
        for row in (model.get("commitments") or [])
        if isinstance(row, dict) and row.get("status", "open") == "open" and _text(row.get("text"))
    ]
    story = take("recent_story")
    for label, rows in (
        ("价值", values),
        ("边界", boundaries),
        ("承诺", commitments[:limit]),
        ("最近", story[:2]),
    ):
        if rows:
            lines.append(label + "：" + "；".join(rows))
    return "\n".join(lines)


def digest(model: Optional[Dict[str, Any]]) -> str:
    raw = repr(sorted((model or {}).items())).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def normalize(model: Optional[Dict[str, Any]], personality: str,
              display_name: str = "") -> Dict[str, Any]:
    base = empty(personality, display_name)
    if not isinstance(model, dict):
        return base
    for key in ("identity", "values", "boundaries", "commitments", "recent_story"):
        if key in model:
            base[key] = model[key]
    base["version"] = 1
    base["personality"] = personality
    base["updated_at"] = model.get("updated_at") or base["updated_at"]
    return base
