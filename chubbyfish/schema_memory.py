"""Versioned schema and narrative memory.

A schema is a testable hypothesis about a repeating pattern:

    trigger -> belief -> emotion -> coping -> consequence

A chapter is a life-period narrative.  Neither is a diagnosis.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

FIELDS = ("schemas", "chapters", "narrative")
_NAME_LIMIT = 80


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _schema(item: Any, index: int) -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("schema items must be objects")
    trigger = str(item.get("trigger") or "").strip()
    belief = str(item.get("belief") or "").strip()
    if not trigger or not belief:
        raise ValueError("schema requires trigger and belief")
    return {
        "id": str(item.get("id") or f"sc_{uuid.uuid4().hex[:10]}"),
        "name": str(item.get("name") or f"schema-{index + 1}")[:_NAME_LIMIT],
        "trigger": trigger,
        "belief": belief,
        "emotion": str(item.get("emotion") or "").strip(),
        "coping": str(item.get("coping") or "").strip(),
        "consequence": str(item.get("consequence") or "").strip(),
        "confidence": round(max(0.0, min(1.0, float(item.get("confidence", 0.5)))), 4),
        "active": bool(item.get("active", True)),
    }


def _chapter(item: Any, index: int) -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("chapter items must be objects")
    title = str(item.get("title") or "").strip()
    if not title:
        raise ValueError("chapter requires title")
    events = item.get("key_events") or []
    if not isinstance(events, list):
        raise ValueError("chapter key_events must be a list")
    return {
        "id": str(item.get("id") or f"ch_{uuid.uuid4().hex[:10]}"),
        "title": title[:_NAME_LIMIT],
        "period": str(item.get("period") or "").strip(),
        "theme": str(item.get("theme") or "").strip(),
        "key_events": [str(event).strip() for event in events if str(event).strip()],
        "meaning": str(item.get("meaning") or "").strip(),
    }


def _validate(patch: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("schema patch must be a non-empty object")
    clean: Dict[str, Any] = {}
    for key, value in patch.items():
        if key not in FIELDS:
            raise ValueError(f"unknown schema field: {key}")
        if key == "schemas":
            if not isinstance(value, list):
                raise ValueError("schemas must be a list")
            clean[key] = [_schema(item, index) for index, item in enumerate(value)]
        elif key == "chapters":
            if not isinstance(value, list):
                raise ValueError("chapters must be a list")
            clean[key] = [_chapter(item, index) for index, item in enumerate(value)]
        else:
            if not isinstance(value, str):
                raise ValueError("narrative must be a string")
            clean[key] = value.strip()
    return clean


class SchemaMemoryStore:
    def __init__(self, path: str | Path = "out/schemas.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cache: Optional[List[Dict[str, Any]]] = None

    def _load(self) -> List[Dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        rows: List[Dict[str, Any]] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        self._cache = rows
        return rows

    def _append(self, row: Dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._load().append(row)

    def latest(self, personality: str, session_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            return max(rows, key=lambda row: int(row.get("version", 0))) if rows else None

    def history(self, personality: str, session_id: str = "") -> List[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            return sorted(rows, key=lambda row: int(row.get("version", 0)))

    def update(self, personality: str, session_id: str, patch: Dict[str, Any],
               source: str = "user") -> Dict[str, Any]:
        clean = _validate(patch)
        with self._lock:
            previous = self.latest(personality, session_id)
            row = {
                "schema_memory_id": "sm_" + uuid.uuid4().hex[:16],
                "personality": str(personality),
                "session_id": str(session_id),
                "version": (int(previous.get("version", 0)) if previous else 0) + 1,
                "created_at": _now(),
                "source": str(source),
                "not_a_diagnosis": True,
            }
            if previous:
                for key in FIELDS:
                    if key not in clean and previous.get(key) is not None:
                        row[key] = previous[key]
            row.update(clean)
            self._append(row)
            return row
