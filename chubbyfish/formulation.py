"""Versioned case formulation: a hypothesis, never a diagnosis.

The store is append-only.  Each update writes a new version; readers get the
latest.  This keeps clinical reasoning auditable and makes rollback explicit.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

FORMULATION_FIELDS = (
    "presenting",
    "predisposing",
    "precipitating",
    "perpetuating",
    "protective",
    "core_beliefs",
    "maintaining_cycles",
    "strengths",
    "risk",
    "source_memory_ids",
)

_LIST_FIELDS = {"core_beliefs", "maintaining_cycles", "strengths", "source_memory_ids"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalise(patch: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("formulation patch must be a non-empty object")
    clean: Dict[str, Any] = {}
    for key, value in patch.items():
        if key not in FORMULATION_FIELDS:
            raise ValueError(f"unknown formulation field: {key}")
        if key in _LIST_FIELDS:
            if not isinstance(value, list):
                raise ValueError(f"{key} must be a list")
            clean[key] = value
        elif key == "risk":
            if not isinstance(value, (str, dict)):
                raise ValueError("risk must be a string or object")
            clean[key] = value
        else:
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
            clean[key] = value.strip()
    return clean


class FormulationStore:
    def __init__(self, path: str | Path = "out/formulations.jsonl") -> None:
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
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    rows.append(value)
        self._cache = rows
        return rows

    def _append(self, row: Dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def latest(self, personality: str, session_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            if not rows:
                return None
            return max(rows, key=lambda row: int(row.get("version", 0)))

    def history(self, personality: str, session_id: str = "") -> List[Dict[str, Any]]:
        with self._lock:
            rows = [
                row for row in self._load()
                if str(row.get("personality")) == str(personality)
                and (not session_id or str(row.get("session_id") or "") == str(session_id))
            ]
            return sorted(rows, key=lambda row: int(row.get("version", 0)))

    def update(self, personality: str, session_id: str, patch: Dict[str, Any],
               source: str = "user", confidence: float = 0.8) -> Dict[str, Any]:
        clean = _normalise(patch)
        with self._lock:
            previous = self.latest(personality, session_id)
            version = (int(previous.get("version", 0)) if previous else 0) + 1
            row = {
                "formulation_id": "fm_" + uuid.uuid4().hex[:16],
                "personality": str(personality),
                "session_id": str(session_id),
                "version": version,
                "created_at": _now(),
                "source": str(source),
                "confidence": round(max(0.0, min(1.0, float(confidence))), 4),
                "not_a_diagnosis": True,
            }
            if previous:
                row.update({
                    key: previous.get(key)
                    for key in FORMULATION_FIELDS
                    if key not in clean and previous.get(key) is not None
                })
            row.update(clean)
            self._append(row)
            self._load().append(row)
            return row
