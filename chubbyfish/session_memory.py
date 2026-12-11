"""Versioned session frame: agenda, homework, capsule and next steps.

This is deliberately separate from episodic memory.  A session capsule is a
short, source-linked hypothesis about the session, not a diagnosis.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

FIELDS = ("agenda", "homework", "capsule", "next_steps", "topics", "notes", "status")
_LIST_FIELDS = {"agenda", "next_steps", "topics"}
_HOMEWORK_STATUS = {"open", "done", "dropped"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _homework(items: Any) -> List[Dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("homework must be a list")
    out: List[Dict[str, Any]] = []
    for item in items:
        if isinstance(item, str):
            text, status, due = item.strip(), "open", ""
        elif isinstance(item, dict):
            text = str(item.get("text") or "").strip()
            status = str(item.get("status") or "open")
            due = str(item.get("due_at") or "")
        else:
            raise ValueError("homework items must be strings or objects")
        if not text:
            raise ValueError("homework text is required")
        if status not in _HOMEWORK_STATUS:
            raise ValueError(f"unknown homework status: {status}")
        out.append({"text": text, "status": status, "due_at": due})
    return out


def _validate(patch: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("session patch must be a non-empty object")
    clean: Dict[str, Any] = {}
    for key, value in patch.items():
        if key not in FIELDS:
            raise ValueError(f"unknown session field: {key}")
        if key == "homework":
            clean[key] = _homework(value)
        elif key in _LIST_FIELDS:
            if not isinstance(value, list):
                raise ValueError(f"{key} must be a list")
            clean[key] = [str(item).strip() for item in value if str(item).strip()]
        elif key == "status":
            if str(value) not in {"open", "closed"}:
                raise ValueError("status must be open or closed")
            clean[key] = str(value)
        else:
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
            clean[key] = value.strip()
    return clean


class SessionMemoryStore:
    def __init__(self, path: str | Path = "out/session_memory.jsonl") -> None:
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
               source: str = "user", extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        clean = _validate(patch)
        with self._lock:
            previous = self.latest(personality, session_id)
            row = {
                "session_memory_id": "sm_" + uuid.uuid4().hex[:16],
                "personality": str(personality),
                "session_id": str(session_id),
                "version": (int(previous.get("version", 0)) if previous else 0) + 1,
                "created_at": _now(),
                "source": str(source),
                "status": "open",
                "not_a_diagnosis": True,
            }
            if previous:
                for key in FIELDS:
                    if key not in clean and previous.get(key) is not None:
                        row[key] = previous[key]
            row.update(clean)
            if extra:
                row.update(extra)
            self._append(row)
            return row

    def close(self, personality: str, session_id: str, capsule: str,
              next_steps: Optional[List[str]] = None,
              source: str = "user") -> Dict[str, Any]:
        capsule = str(capsule or "").strip()
        if not capsule:
            raise ValueError("capsule is required to close a session")
        patch: Dict[str, Any] = {"capsule": capsule, "status": "closed"}
        if next_steps is not None:
            patch["next_steps"] = next_steps
        return self.update(
            personality, session_id, patch, source=source,
            extra={"closed_at": _now()},
        )
