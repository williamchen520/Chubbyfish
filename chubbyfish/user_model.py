"""Per-person user model and a minimal theory-of-mind layer (M3).

This is not mind reading.  It records what the character was told, what it
observed, and what it merely infers, keeping source and confidence separate.
The distinction is the point: a stated preference and a guess must never be
rendered with the same certainty.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

SECTIONS = ("facts", "preferences", "boundaries", "beliefs", "user_beliefs")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def empty(personality: str, user_id: str = "default", display_name: str = "") -> Dict[str, Any]:
    now = _now()
    return {
        "version": 1,
        "personality": personality,
        "user_id": user_id,
        "display_name": display_name or user_id,
        "identity": {
            "name": "",
            "aliases": [],
            "source": "",
            "confidence": 0.0,
            "updated_at": now,
        },
        "facts": [],
        "preferences": [],
        "boundaries": [],
        "beliefs": [],
        "user_beliefs": [],
        "emotional_stance": {
            "tone": "neutral",
            "valence": 0.0,
            "unresolved": [],
            "updated_at": now,
        },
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


def _item(raw: Any, source: str, confidence: float, now: str) -> Optional[Dict[str, Any]]:
    if isinstance(raw, str):
        text, extra = _text(raw), {}
    elif isinstance(raw, dict):
        text = _text(raw.get("text") or raw.get("value") or "")
        extra = dict(raw)
    else:
        return None
    if not text:
        return None
    return {
        "id": str(extra.get("id") or uuid.uuid4().hex),
        "text": text[:260],
        "source": str(extra.get("source") or source)[:40],
        "confidence": round(max(0.0, min(1.0, float(extra.get("confidence", confidence)))), 4),
        "created_at": str(extra.get("created_at") or now),
        "updated_at": now,
    }


def normalize(raw: Optional[Dict[str, Any]], personality: str, user_id: str) -> Dict[str, Any]:
    base = empty(personality, user_id)
    if not isinstance(raw, dict):
        return base
    for key in ("display_name",):
        if raw.get(key):
            base[key] = str(raw[key])
    identity = raw.get("identity")
    if isinstance(identity, dict):
        base["identity"] = {
            "name": str(identity.get("name") or "")[:80],
            "aliases": [str(x)[:80] for x in (identity.get("aliases") or [])][:8],
            "source": str(identity.get("source") or "stated")[:40],
            "confidence": round(max(0.0, min(1.0, float(identity.get("confidence", 0.8)))), 4),
            "updated_at": identity.get("updated_at") or base["updated_at"],
        }
        identity_name = base["identity"]["name"]
        if identity_name and (not raw.get("display_name") or raw.get("display_name") == "default"):
            base["display_name"] = identity_name
    for section in SECTIONS:
        rows = []
        for item in raw.get(section) or []:
            normalized = _item(item, "stated", 0.8, _now())
            if normalized:
                rows.append(normalized)
        base[section] = rows
    stance = raw.get("emotional_stance")
    if isinstance(stance, dict):
        base["emotional_stance"] = {
            "tone": str(stance.get("tone") or "neutral")[:20],
            "valence": round(max(-1.0, min(1.0, float(stance.get("valence", 0.0)))), 4),
            "unresolved": list(stance.get("unresolved") or [])[-8:],
            "updated_at": stance.get("updated_at") or base["updated_at"],
        }
    base["updated_at"] = raw.get("updated_at") or base["updated_at"]
    return base


def apply_patch(model: Dict[str, Any], patch: Dict[str, Any], *, source: str = "stated",
                confidence: float = 0.8, now: Optional[str] = None) -> Dict[str, Any]:
    updated = normalize(model, str(model.get("personality", "")), str(model.get("user_id", "default")))
    now = now or _now()
    if patch.get("display_name"):
        updated["display_name"] = _text(patch["display_name"])[:80]
    identity_patch = patch.get("identity") if isinstance(patch.get("identity"), dict) else {}
    if patch.get("name") or identity_patch.get("name"):
        name = _text(patch.get("name") or identity_patch.get("name"))[:80]
        if name:
            updated["identity"] = {
                "name": name,
                "aliases": list(identity_patch.get("aliases") or updated.get("identity", {}).get("aliases") or [])[:8],
                "source": str(identity_patch.get("source") or source)[:40],
                "confidence": round(max(0.0, min(1.0, float(identity_patch.get("confidence", confidence)))), 4),
                "updated_at": now,
            }
    for section in SECTIONS:
        if section not in patch:
            continue
        rows = updated.setdefault(section, [])
        index = {_text(row.get("text", "")).casefold(): row for row in rows if isinstance(row, dict)}
        for raw in _items(patch[section]):
            item = _item(raw, source, confidence, now)
            if item is None:
                continue
            key = item["text"].casefold()
            old = index.get(key)
            if old is not None:
                old["confidence"] = max(float(old.get("confidence", 0.0)), item["confidence"])
                old["source"] = item["source"]
                old["updated_at"] = now
                continue
            rows.append(item)
            index[key] = item
    updated["updated_at"] = now
    return updated


STANCE_WEIGHTS = {
    "anger": -0.9,
    "sadness": -0.8,
    "anxiety": -0.7,
    "loneliness": -0.6,
    "fatigue": -0.3,
    "joy": 0.9,
    "tenderness": 0.8,
}


def apply_emotional_stance(
    model: Dict[str, Any],
    episodes: Optional[List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Summarize persistent emotions into the user model.

    The full episode ledger stays in emotion_objects; this is only the
    relationship-facing digest: current tone plus unresolved knots.
    """
    updated = normalize(model, str(model.get("personality", "")), str(model.get("user_id", "default")))
    total = 0.0
    count = 0.0
    unresolved = []
    for row in episodes or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name", ""))
        weight = STANCE_WEIGHTS.get(name)
        if weight is None:
            continue
        felt = float(row.get("felt_intensity", 0.0))
        total += weight * felt
        count += felt
        if weight < 0 and felt >= 0.15:
            unresolved.append({
                "name": name,
                "label": row.get("label", name),
                "object": row.get("object"),
                "cause": row.get("cause"),
                "felt": round(felt, 4),
                "memory_id": row.get("memory_id"),
                "text": row.get("memory_text"),
            })
    valence = max(-1.0, min(1.0, total / max(0.1, count))) if count else 0.0
    if valence < -0.15:
        tone = "guarded"
    elif valence > 0.15:
        tone = "warm"
    elif unresolved:
        tone = "mixed"
    else:
        tone = "neutral"
    updated["emotional_stance"] = {
        "tone": tone,
        "valence": round(valence, 4),
        "unresolved": unresolved[:5],
        "updated_at": _now(),
    }
    updated["updated_at"] = _now()
    return updated


def summary(model: Optional[Dict[str, Any]], limit: int = 4) -> str:
    """Render stated and inferred content with visibly different certainty."""
    if not model:
        return ""
    lines = []
    identity = model.get("identity") or {}
    identity_name = _text(identity.get("name"))
    if identity_name:
        lines.append(f"身份：{identity_name}")
    name = _text(model.get("display_name"))
    if name:
        lines.append(f"对象：{name}")
    labels = (
        ("facts", "已知事实"),
        ("preferences", "偏好"),
        ("boundaries", "边界"),
        ("beliefs", "我对你的判断"),
        ("user_beliefs", "你认为"),
    )
    for section, label in labels:
        rows = model.get(section) or []
        stated = []
        inferred = []
        for row in rows:
            if not isinstance(row, dict) or not _text(row.get("text")):
                continue
            text = _text(row["text"])
            source = str(row.get("source") or "")
            if source in ("stated", "observed", "memory", "user"):
                stated.append(text)
            else:
                inferred.append(f"{text}（{float(row.get('confidence', 0.0)):.0%}）")
            if len(stated) + len(inferred) >= limit:
                break
        if stated:
            lines.append(f"{label}：" + "；".join(stated))
        if inferred:
            lines.append(f"推测·{label}：" + "；".join(inferred))
    stance = model.get("emotional_stance") or {}
    if stance and stance.get("tone") not in (None, "neutral"):
        lines.append(f"当前态度：{stance.get('tone')}（{float(stance.get('valence', 0.0)):+.2f}）")
    unresolved = stance.get("unresolved") or []
    if unresolved:
        lines.append("心结：" + "；".join(
            f"{row.get('object') or '你'} / {row.get('label', row.get('name'))} {float(row.get('felt', 0.0)):.2f}"
            + (f"（{row.get('text')}）" if row.get("text") else "")
            for row in unresolved[:3]
        ))
    return "\n".join(lines)


def digest(model: Optional[Dict[str, Any]]) -> str:
    raw = repr(sorted((model or {}).items())).encode("utf-8")
    import hashlib
    return hashlib.sha256(raw).hexdigest()[:16]
