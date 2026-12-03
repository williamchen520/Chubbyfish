"""Recall efficacy ledger (E-05).

Append-only events for recall issuance and downstream usage signals. It stores
query hashes and token hashes, never raw query or memory text.

This is deliberately a weak signal: a recalled memory whose tokens reappear in
the next user input is counted as "adopted"; absence is "silent". It does not
claim the memory caused the behavior.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ZERO_HASH = "0" * 64


def _hash(value: str) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _tokens(text: str) -> List[str]:
    value = str(text or "")
    if len(value) < 2:
        return [value] if value else []
    return [value[i:i + 2] for i in range(len(value) - 1)]


def _token_hashes(text: str, limit: int = 64) -> List[str]:
    return [_hash(token)[:16] for token in _tokens(text)[:limit]]


class MemoryEfficacyLedger:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _rows(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(row)
            except json.JSONDecodeError:
                continue
        return rows

    def _append(self, event: Dict[str, Any]) -> Dict[str, Any]:
        event = {"ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                 **event}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
            handle.flush()
        return event

    def record_recall(self, session_id: str, turn: int, query: str,
                      hits: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        recall_id = uuid.uuid4().hex
        rows = []
        for hit in hits or []:
            rows.append({
                "memory_id": str(hit.get("memory_id", "")),
                "activation": round(float(hit.get("activation", 0.0)), 4),
                "probability": round(float(hit.get("recall_probability",
                                                     hit.get("probability", 0.0))), 4),
                "level": str(hit.get("activation_level", hit.get("level", ""))),
                "token_hashes": _token_hashes(str(hit.get("text", ""))),
            })
        event = {
            "event": "RECALL_ISSUED",
            "recall_id": recall_id,
            "session_id": str(session_id),
            "turn": int(turn),
            "query_hash": _hash(query),
            "hits": rows,
        }
        return self._append(event)

    def record_usage(self, session_id: str, turn: int, text: str,
                     window: int = 4, threshold: float = 0.15) -> List[Dict[str, Any]]:
        query = set(_token_hashes(text))
        if not query:
            return []
        current = int(turn)
        start = current - max(1, int(window))
        with self._lock:
            rows = self._rows()
            issued = [
                row for row in rows
                if row.get("event") == "RECALL_ISSUED"
                and row.get("session_id") == session_id
                and start <= int(row.get("turn", 0)) <= current
            ]
            used = {
                (str(row.get("recall_id")), str(row.get("memory_id")))
                for row in rows if row.get("event") == "USAGE_SIGNAL"
            }
            events = []
            for issue in issued:
                for hit in issue.get("hits") or []:
                    key = (str(issue.get("recall_id")), str(hit.get("memory_id")))
                    if key in used:
                        continue
                    memory_tokens = set(hit.get("token_hashes") or [])
                    union = len(query | memory_tokens) or 1
                    jaccard = len(query & memory_tokens) / union
                    signal = "adopted" if jaccard >= float(threshold) else "silent"
                    events.append(self._append({
                        "event": "USAGE_SIGNAL",
                        "recall_id": key[0],
                        "memory_id": key[1],
                        "session_id": session_id,
                        "turn": current,
                        "signal": signal,
                        "jaccard": round(jaccard, 4),
                        "turn_gap": current - int(issue.get("turn", current)),
                    }))
            return events

    def report(self) -> Dict[str, Any]:
        rows = self._rows()
        delivered = 0
        issued = 0
        adopted = 0
        silent = 0
        correction = 0
        buckets: Dict[str, Dict[str, int]] = {}
        probabilities: Dict[str, float] = {}
        for row in rows:
            if row.get("event") == "RECALL_ISSUED":
                issued += 1
                for hit in row.get("hits") or []:
                    delivered += 1
                    memory_id = str(hit.get("memory_id", ""))
                    probabilities[memory_id] = float(hit.get("probability", 0.0))
                    bucket = f"{min(4, int(float(hit.get('probability', 0.0)) * 5)) * 20}-" \
                             f"{min(5, int(float(hit.get('probability', 0.0)) * 5) + 1) * 20}%"
                    buckets.setdefault(bucket, {"delivered": 0, "adopted": 0})
                    buckets[bucket]["delivered"] += 1
            elif row.get("event") == "USAGE_SIGNAL":
                if row.get("signal") == "adopted":
                    adopted += 1
                    memory_id = str(row.get("memory_id", ""))
                    prob = probabilities.get(memory_id, 0.0)
                    bucket = f"{min(4, int(prob * 5)) * 20}-{min(5, int(prob * 5) + 1) * 20}%"
                    buckets.setdefault(bucket, {"delivered": 0, "adopted": 0})
                    buckets[bucket]["adopted"] += 1
                else:
                    silent += 1
            elif row.get("event") == "CORRECTION":
                correction += 1
        return {
            "issued": issued,
            "delivered": delivered,
            "adopted": adopted,
            "silent": silent,
            "correction": correction,
            "adoption_rate": round(adopted / delivered, 4) if delivered else 0.0,
            "silence_rate": round(silent / delivered, 4) if delivered else 0.0,
            "buckets": buckets,
        }
