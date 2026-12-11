"""Versioned alliance / attachment memory.

Alliance is a relationship hypothesis: bond, goals, tasks, ruptures and
repairs.  Attachment style is descriptive metadata, not a diagnosis.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

FIELDS = ("bond", "goals", "tasks", "attachment_style", "notes")
_LIST_FIELDS = {"goals", "tasks"}
_STYLES = {"secure", "anxious", "avoidant", "mixed", "unknown"}
_RUPTURE_ID = "ru_"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _validate(patch: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("alliance patch must be a non-empty object")
    clean: Dict[str, Any] = {}
    for key, value in patch.items():
        if key not in FIELDS:
            raise ValueError(f"unknown alliance field: {key}")
        if key in _LIST_FIELDS:
            if not isinstance(value, list):
                raise ValueError(f"{key} must be a list")
            clean[key] = value
        elif key == "bond":
            clean[key] = round(max(0.0, min(1.0, float(value))), 4)
        elif key == "attachment_style":
            style = str(value)
            if style not in _STYLES:
                raise ValueError(f"unknown attachment style: {style}")
            clean[key] = style
        else:
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
            clean[key] = value.strip()
    return clean


class AllianceStore:
    def __init__(self, path: str | Path = "out/alliances.jsonl") -> None:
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

    def _new_row(self, personality: str, session_id: str,
                 previous: Optional[Dict[str, Any]], patch: Dict[str, Any],
                 source: str) -> Dict[str, Any]:
        row = {
            "alliance_id": "al_" + uuid.uuid4().hex[:16],
            "personality": str(personality),
            "session_id": str(session_id),
            "version": (int(previous.get("version", 0)) if previous else 0) + 1,
            "created_at": _now(),
            "source": str(source),
            "not_a_diagnosis": True,
            "ruptures": list((previous or {}).get("ruptures") or []),
            "repairs": list((previous or {}).get("repairs") or []),
        }
        if previous:
            for key in FIELDS:
                if key not in patch and previous.get(key) is not None:
                    row[key] = previous[key]
        row.update(patch)
        return row

    def update(self, personality: str, session_id: str, patch: Dict[str, Any],
               source: str = "user") -> Dict[str, Any]:
        clean = _validate(patch)
        with self._lock:
            previous = self.latest(personality, session_id)
            row = self._new_row(personality, session_id, previous, clean, source)
            self._append(row)
            return row

    def event(self, personality: str, session_id: str, action: str,
              note: str = "", rupture_id: str = "", source: str = "inferred") -> Dict[str, Any]:
        action = str(action)
        if action not in {"rupture", "repair"}:
            raise ValueError("alliance action must be rupture or repair")
        note = str(note or "").strip()
        with self._lock:
            previous = self.latest(personality, session_id)
            row = self._new_row(personality, session_id, previous, {}, source)
            if action == "rupture":
                entry = {
                    "id": _RUPTURE_ID + uuid.uuid4().hex[:12],
                    "at": _now(),
                    "note": note,
                    "repaired": False,
                }
                row["ruptures"] = list(row.get("ruptures") or []) + [entry]
            else:
                target = str(rupture_id or "")
                ruptures = list(row.get("ruptures") or [])
                if not target:
                    for entry in reversed(ruptures):
                        if not entry.get("repaired"):
                            target = str(entry.get("id") or "")
                            break
                matched = False
                for entry in ruptures:
                    if str(entry.get("id")) == target:
                        entry["repaired"] = True
                        entry["repaired_at"] = _now()
                        entry["repair_note"] = note
                        matched = True
                        break
                if not matched:
                    raise ValueError("repair target not found")
                row["ruptures"] = ruptures
                row["repairs"] = list(row.get("repairs") or []) + [{
                    "rupture_id": target, "at": _now(), "note": note,
                }]
            self._append(row)
            return row
